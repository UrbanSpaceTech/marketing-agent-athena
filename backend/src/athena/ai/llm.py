import re
import time
from typing import Protocol, TypeVar

from langchain_core.callbacks import BaseCallbackHandler
from pydantic import BaseModel

from athena.ai import limits
from athena.ai.schemas import (AggregatedRecommendations, ChatInsights, ChatTheme,
                               CommentInsights, CompetitorInsights,
                               CustomerInsights, HomeSummary, ImagePromptSpec, PostCaption,
                               Recommendation, SocialReviewInsights, TitleSuggestion,
                               TitleSuggestions)
from athena.config import Settings
from athena.logging_setup import get_logger

log = get_logger("athena.ai")
M = TypeVar("M", bound=BaseModel)


class LLMClient(Protocol):
    def structured(self, system: str, user: str, schema: type[M]) -> M: ...


# The same request settings as the Sales agent's main model: seconds per attempt, and how many
# times a rate limit or a network blip is retried before giving up.
TIMEOUT_SECONDS = 30.0
MAX_RETRIES = 3
MAX_TOKENS = 4096
_APP_TITLE = "UrbanSpace Marketing Agent"


class LLMError(RuntimeError):
    """A live AI call failed. Carries only the kind of error: a provider's or a parser's own
    message can quote the prompt or the reply, which must not reach the logs."""


def openrouter_model_name(name: str) -> str:
    """Anthropic-style name -> OpenRouter id: claude-sonnet-5 -> anthropic/claude-sonnet-5,
    claude-haiku-4-5-20251001 -> anthropic/claude-haiku-4.5 (no date suffix, dot in the version).
    A name that already has a vendor prefix is taken as given."""
    name = name.strip()
    if "/" in name:
        return name
    match = re.fullmatch(r"claude-(.+?)(?:-\d{8})?", name)
    if not match:
        raise ValueError(f"Cannot map {name!r} to an OpenRouter model; use the full id, "
                         "e.g. anthropic/claude-sonnet-5")
    return "anthropic/claude-" + re.sub(r"-(\d+)-(\d+)$", r"-\1.\2", match.group(1))


def openrouter_routing(settings: Settings) -> dict:
    """OpenRouter's per-request provider preferences. Default: Anthropic only, no fallback, so
    the data goes to the same company as before."""
    order = [p.strip() for p in settings.openrouter_provider_order.split(",") if p.strip()]
    routing: dict = {"order": order or ["anthropic"],
                     "allow_fallbacks": settings.openrouter_allow_fallbacks}
    if settings.openrouter_data_collection:
        routing["data_collection"] = settings.openrouter_data_collection
    return routing


class UsageLogger(BaseCallbackHandler):
    """One content-free log line per model call (feature, route, model, tokens, seconds), and the
    tokens counted against the daily budget. Never logs prompts, replies or the text of an error."""

    def __init__(self, provider: str, model: str):
        self.provider = provider
        self.model = model
        self._started: dict = {}
        self.last: dict = {}  # what the last successful call reported, for the smoke test

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        self._started[run_id] = (time.monotonic(), (metadata or {}).get("feature", ""))

    def _fields(self, run_id) -> dict:
        started, feature = self._started.pop(run_id, (None, ""))
        return {"feature": feature, "provider": self.provider, "model": self.model,
                "seconds": round(time.monotonic() - started, 2) if started is not None else 0.0}

    def on_llm_end(self, response, *, run_id, **kwargs):
        usage: dict = {}
        metadata: dict = {}
        try:
            message = response.generations[0][0].message
            usage = message.usage_metadata or {}
            metadata = message.response_metadata or {}
        except (AttributeError, IndexError):
            pass
        input_tokens = usage.get("input_tokens", 0)
        output_tokens = usage.get("output_tokens", 0)
        limits.record_usage(usage.get("total_tokens") or input_tokens + output_tokens)
        counts = {"input_tokens": input_tokens, "output_tokens": output_tokens,
                  "reasoning_tokens": (usage.get("output_token_details") or {}).get("reasoning", 0)}
        self.last = {**counts, "id": (response.llm_output or {}).get("id"),
                     "host": metadata.get("provider"), "cost_usd": metadata.get("cost")}
        log.info("llm_call", extra={**self._fields(run_id), **counts})

    def on_llm_error(self, error, *, run_id, **kwargs):
        log.warning("llm_error", extra={**self._fields(run_id), "error_type": type(error).__name__})


class _LiveLLM:
    """Shared by the two live routes: they differ only in how the model is built."""

    _model = None

    def structured(self, system: str, user: str, schema: type[M]) -> M:
        from langchain_core.messages import HumanMessage, SystemMessage
        log.info("llm call", extra={"schema": schema.__name__, "mode": "live"})
        try:
            result = self._model.with_structured_output(schema).invoke(
                [SystemMessage(content=system), HumanMessage(content=user)],
                config={"metadata": {"feature": schema.__name__}})
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            kind = f"{type(exc).__name__} {status}" if status else type(exc).__name__
            raise LLMError(f"AI call failed ({kind})") from None
        if result is None:
            raise LLMError("AI call failed (the reply had no structured answer)")
        return result


class AnthropicLLM(_LiveLLM):
    """Live client: Claude straight from Anthropic, via langchain-anthropic."""

    def __init__(self, settings: Settings):
        from langchain_anthropic import ChatAnthropic
        # No temperature: Sonnet 5 rejects non-default sampling params (400).
        # thinking disabled: constrained structured extraction; keeps latency/cost down
        # (Sonnet 5 runs adaptive thinking if `thinking` is omitted).
        self.usage = UsageLogger("anthropic", settings.claude_model)
        self._model = ChatAnthropic(model=settings.claude_model,
                                    api_key=settings.claude_api_key,
                                    thinking={"type": "disabled"},
                                    max_tokens=MAX_TOKENS,
                                    max_retries=MAX_RETRIES,
                                    timeout=TIMEOUT_SECONDS,
                                    callbacks=[self.usage])


class OpenRouterLLM(_LiveLLM):
    """Live client: the same Claude model through OpenRouter."""

    def __init__(self, settings: Settings):
        import httpx
        import openrouter
        from langchain_openrouter import ChatOpenRouter
        from openrouter.utils import BackoffStrategy, RetryConfig

        api_key = settings.openrouter_api_key
        if not api_key:
            raise RuntimeError("OPENROUTER_API_KEY must be set when LLM_PROVIDER=openrouter")
        model_id = openrouter_model_name(settings.claude_model)
        # ChatOpenRouter takes milliseconds, and its own retry budget is 150 s per retry. So build
        # the SDK client here with a budget tied to the timeout, as the Sales agent does.
        timeout_ms = int(TIMEOUT_SECONDS * 1000)
        headers = {"X-Title": _APP_TITLE}
        client = openrouter.OpenRouter(
            api_key=api_key,
            timeout_ms=timeout_ms,
            client=httpx.Client(headers=headers, follow_redirects=True),
            async_client=httpx.AsyncClient(headers=headers, follow_redirects=True),
            retry_config=RetryConfig(
                strategy="backoff",
                backoff=BackoffStrategy(initial_interval=500, max_interval=10_000, exponent=1.5,
                                        max_elapsed_time=MAX_RETRIES * timeout_ms),
                retry_connection_errors=True))
        self.usage = UsageLogger("openrouter", model_id)
        self._model = ChatOpenRouter(model=model_id,
                                     api_key=api_key,
                                     client=client,
                                     timeout=timeout_ms,
                                     max_retries=MAX_RETRIES,
                                     openrouter_provider=openrouter_routing(settings),
                                     # OpenRouter turns thinking ON for this model unless told not to.
                                     reasoning={"effort": "none"},
                                     max_tokens=MAX_TOKENS,
                                     callbacks=[self.usage])


class FakeLLM:
    """Deterministic client for tests / no-key dev. Returns registered instances by schema."""

    def __init__(self, responses: dict[type, BaseModel] | None = None):
        self._responses = responses or {}

    def structured(self, system: str, user: str, schema: type[M]) -> M:
        log.info("llm call", extra={"schema": schema.__name__, "mode": "fake"})
        return self._responses[schema]


def default_fake_llm() -> FakeLLM:
    """App-level fake with UrbanSpace-plausible outputs so keyless demos read coherently."""
    titles = [
        TitleSuggestion(title="Storage from S$60/mo at Bukit Merah", confidence=5,
            confidence_reason="Directly matches current promo pricing and location data."),
        TitleSuggestion(title="Hot desks from S$28/day — skip the lease", confidence=4,
            confidence_reason="Grounded in Workspace pricing, though demand signal is thinner."),
        TitleSuggestion(title="Valet Storage: we pack, we move, you don't lift", confidence=4,
            confidence_reason="Reflects a real differentiator, but limited engagement data to confirm appeal."),
        TitleSuggestion(title="Same-day fulfilment for your online store", confidence=3,
            confidence_reason="Plausible angle, but little direct customer signal behind it yet."),
        TitleSuggestion(title="Month-to-month units, 24/7 access", confidence=5,
            confidence_reason="Core value prop repeated consistently across reviews and chats."),
    ]
    prefill = ("Instagram post about UrbanSpace self storage at Bukit Merah: from S$60/mo, "
               "month-to-month, 24/7 access, book online in three minutes.")
    return FakeLLM({
        CommentInsights: CommentInsights(
            summary="Commenters ask about unit sizes, pricing, and 24/7 access.",
            themes=["pricing", "unit sizes", "access hours"], sentiment="positive",
            recurring_feedback=["publish more real prices", "show unit interiors"]),
        TitleSuggestions: TitleSuggestions(titles=titles, prefill_prompt=prefill),
        HomeSummary: HomeSummary(
            headline="More people saw UrbanSpace's posts than in the 30 days before.",
            points=["Reach went up.", "Commenters asked about prices and unit sizes."],
            next_step="Answer the latest price question."),
        ChatInsights: ChatInsights(
            headline="Most people want to know the price of a small unit.",
            questions=[ChatTheme(text="How much is a small unit a month?", chats=[1, 2, 3]),
                       ChatTheme(text="Is there air conditioning?", chats=[1])],
            looking_for=[ChatTheme(text="A small unit for a few months", chats=[1, 2]),
                         ChatTheme(text="Space for furniture and boxes", chats=[1])]),
        CustomerInsights: CustomerInsights(
            top_services=["Self Storage", "Valet Storage"],
            top_features=["24/7 access", "climate control"],
            top_promotions=["first-month discount"],
            summary="Most enquiries are about storage unit pricing and Valet Storage pickup."),
        SocialReviewInsights: SocialReviewInsights(
            comment_topics=["pricing", "location", "valet pickup"],
            review_summary="Reviews praise the clean Bukit Merah facility and easy booking."),
        CompetitorInsights: CompetitorInsights(
            activity_summary="Competitors post promo-led storage content with vague pricing.",
            recommendations=[
                Recommendation(title="Publish transparent pricing",
                               detail="Their posts and reviews show customers frustrated by hidden prices.",
                               confidence=5,
                               confidence_reason="Directly backed by multiple competitor reviews naming this complaint."),
                Recommendation(title="Lead with all-four-services convenience",
                               detail="No competitor offers storage, workspace, fulfilment and valet under one roof.",
                               confidence=4,
                               confidence_reason="True from tracked data, though customer demand for the combo isn't directly measured.")]),
        PostCaption: PostCaption(
            caption=("From S$60/month at Bukit Merah. Month-to-month, 24/7 access. "
                     "Book online in three minutes."),
            hashtags=["urbanspacesg", "selfstorage"]),
        ImagePromptSpec: ImagePromptSpec(
            prompt=("Documentary photo, 35mm look: a customer shelving a labelled box in a "
                    "clean self storage unit, door ajar, available light, Urban Orange door "
                    "trim visible."),
            visual_style="clean_product"),
        AggregatedRecommendations: AggregatedRecommendations(
            titles=titles, prefill_prompt=prefill,
            rationale="Search trends, chats, and reviews all point at price-led storage content."),
    })


def get_llm(settings: Settings) -> LLMClient:
    if settings.llm_mode != "live":
        return default_fake_llm()
    if settings.llm_provider == "openrouter":
        return OpenRouterLLM(settings)
    return AnthropicLLM(settings)
