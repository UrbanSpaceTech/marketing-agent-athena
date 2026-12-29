"""With nothing to analyse, Claude is never asked. FakeLLM({}) raises on any AI call."""
from athena.ai.llm import FakeLLM
from athena.features import research
from athena.features.aggregate import aggregated_recommendations


def test_research_sections_with_no_data_skip_ai(session):
    llm = FakeLLM({})
    results = [research.research_internet_trends(session, llm),
               research.customer_insights_summary(session, llm),
               research.research_social_reviews(session, llm),
               research.research_competitor(session, llm),
               research.research_competitor(session, llm, competitor="StorHub")]
    for out in results:
        assert out["has_data"] is False
        assert out["titles"] == [] and out["prefill_prompt"] == ""
    assert results[-1]["insights"].activity_summary == "No posts or reviews ingested for StorHub yet."
    assert results[-1]["insights"].recommendations == []


def test_recommendations_with_no_data_skip_ai(session):
    out = aggregated_recommendations(session, FakeLLM({}))
    assert out["titles"] == [] and out["has_data"] is False
