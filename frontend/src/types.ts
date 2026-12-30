export interface ListResponse<T> { items: T[]; count: number; }

export interface DailyReachRow { network: string; day: string; reach: number; }
/** One social account's figures for a `days`-long period; `ago` 0 is the latest, 1 the one before. */
export interface ChannelStatRow {
  network: string; days: number; ago: number;
  followers: number | null; new_followers: number | null; reach: number | null; engagements: number | null;
}
export interface TopPost { source_id: string; platform: string; content: string;
  views: number; likes: number; interactions: number; }
export interface CommentInsights { summary: string; themes: string[]; sentiment: string;
  recurring_feedback: string[]; }
export interface EngagementSummary { has_data?: boolean; top_post: TopPost | null; insights: CommentInsights; }

export interface TitleSuggestion { title: string; confidence: number; confidence_reason: string; }
export interface Keyword { keyword: string; weekly_search_volume: number; }
export interface Trends { has_data?: boolean; keywords: Keyword[]; titles: TitleSuggestion[]; prefill_prompt: string; }
export interface Questions { questions: string[]; }
export interface CustomerInsights { top_services: string[]; top_features: string[];
  top_promotions: string[]; summary: string; }
export interface CustomerInsightsResponse { has_data?: boolean; insights: CustomerInsights; titles: TitleSuggestion[];
  prefill_prompt: string; }
export interface SocialReview { comment_topics: string[]; review_summary: string; }
export interface SocialResponse { has_data?: boolean; views: number; insights: SocialReview; titles: TitleSuggestion[];
  prefill_prompt: string; }
export interface Recommendation { title: string; detail: string; confidence: number; confidence_reason: string; }
export interface Competitor { activity_summary: string; recommendations: Recommendation[]; }
export interface CompetitorResponse { has_data?: boolean; insights: Competitor; titles: TitleSuggestion[]; prefill_prompt: string; }

export interface PostOption { caption: string; hashtags: string[]; image_b64: string;
  mime_type: string; canva_edit_url: string; canva_design_id: string; visual_style: string;
  caption_failed: boolean; image_failed: boolean; }
export interface GeneratePostOut { options: PostOption[]; }
export interface GeneratePostIn {
  platform: string; tone: string; length: string; prefill_prompt: string; visual_style: string;
  include_hashtags: boolean; include_cta: boolean; include_emoji: boolean;
  include_pricing: boolean; options: number;
}
export interface Draft { id: number; platform: string; caption: string; image_b64: string;
  canva_edit_url: string; created_at: string; canva_design_id: string;}
export interface Recommendations { has_data?: boolean; titles: TitleSuggestion[]; prefill_prompt: string; rationale: string; }

export interface CompetitorRow { id: number; platform: "facebook" | "instagram" | "google"; name: string;
  external_id: string; enabled: boolean; created_at: string; updated_at: string; }
export interface TrackedKeyword { id: number; keyword: string; enabled: boolean; created_at: string; }
export interface AgentDef { id: number; key: string; name: string; system_prompt: string;
  skill_keys: string[]; updated_at: string; }
export interface SkillDef { id: number; key: string; name: string; content: string; updated_at: string; }
export interface EffectivePrompt { key: string; effective_prompt: string; }

export interface OwnPostRow { id: number; source_id: string; platform: string; title: string;
  content: string; views: number; likes: number; interactions: number; image_b64: string;
  permalink: string; is_video: boolean; window_date: string; has_image?: boolean; }
export interface PostCommentRow { id: number; source_id: string; post_source_id: string;
  text: string; window_date: string; }
export interface CompetitorPostRow { id: number; source_id: string; competitor: string;
  platform: string; text: string; like_count: number; comment_count: number; window_date: string; image_b64: string; permalink: string; is_video: boolean;}
export interface CompetitorReviewRow { id: number; source_id: string; competitor: string;
  star_rating: number; comment: string; reviewer: string;
  place_rating: number; place_review_count: number; window_date: string; }
export interface GoogleReviewRow { id: number; source_id: string; star_rating: number;
  comment: string; reviewer: string; window_date: string; }
/** Google's own figures over all reviews; null until Zoho Social has been pulled. */
export interface ReviewTotals { average_rating: number | null; total_count: number | null; }
export interface HomeSummary { headline: string; points: string[]; next_step: string; }
export type SummaryKey = "home" | "competitors" | "chats";
/** A summary someone made with the button. `content` is null until then. */
export interface Summary<T> { content: T | null; created_at: string | null; has_data?: boolean; }
export interface KeywordVolumeRow { id: number; source_id: string; keyword: string;
  weekly_search_volume: number; window_date: string; }
export interface ZohoChatRow { id: number; source_id: string; transcript: string; window_date: string; }

export type IngestSource =
  "meta" | "competitor" | "google_reviews" | "google_ads" | "zoho" | "competitor_reviews"
  | "zoho_social";
export interface IngestResponse {
  source: string; inserted: number; updated: number; total: number; failed: string[];
  /** True when the job did not run: the source is not the selected social provider, or
   *  it is fixture-pinned in live mode with no fixture DB configured. */
  skipped: boolean;
}

/** Research → Generate handoff payload. */
export interface GenRequest { title: string; context: string; }

export interface Modes {
  sources: { meta: string; google_reviews: string; google_ads: string; zoho: string; google_places: string;
    zoho_social?: string; seo?: string };
  /** Who supplies own posts, comments and Google reviews. */
  social_provider?: "meta" | "zoho_social";
  ai: { llm: string; image: string; canva: string };
}

/** SEO tab. Dates are plain days, such as "2026-12-24". */
export interface SeoPeriod {
  start: string; end: string; prev_start: string; prev_end: string;
  /** False when the period before is older than Google keeps. */
  compare: boolean;
  /** First and last day that can be chosen. */
  earliest: string; latest: string;
}
export interface SeoFigures { clicks: number; impressions: number; ctr: number; position: number }
export interface SeoRow extends SeoFigures { key: string; prev_position: number | null }
export interface SeoKeywordRow {
  key: string; clicks: number; impressions: number; position: number | null; prev_position: number | null;
}
export interface SeoDay { date: string; value: number }
export interface SeoSearch {
  totals: SeoFigures; prev: SeoFigures; daily: SeoDay[]; queries: SeoRow[]; pages: SeoRow[];
  near_page_one: SeoRow[]; devices: SeoRow[]; keywords: SeoKeywordRow[];
}
export interface SeoVisitTotals { visitors: number; contact_clicks: number }
export interface SeoVisits {
  totals: SeoVisitTotals; prev: SeoVisitTotals; daily: SeoDay[];
  channels: Array<SeoVisitTotals & { name: string }>;
  contacts: Array<{ name: string; clicks: number; prev_clicks: number }>;
}
export interface SeoSource<T> { status: "live" | "fixture" | "off" | "error"; data: T | null; message: string }
export interface SeoReport { period: SeoPeriod; search: SeoSource<SeoSearch>; visits: SeoSource<SeoVisits> }

export interface StreamProgress { step: number; total: number; label: string }

export interface ChatRow {
  id: string; name: string; last_at: string; last_from: "customer" | "team" | "bot" | ""; last_text: string;
}
export interface ChatList {
  status: "off" | "live" | "error"; message: string; items: ChatRow[]; total: number; partial: boolean;
}
export type ChatChannel = "whatsapp" | "facebook" | "instagram";
export interface ChatTheme { text: string; chats: number; }
export interface ChatInsights {
  headline: string; questions: ChatTheme[]; looking_for: ChatTheme[];
  /** The period it covers: `days`, or `start` and `end`. */
  days?: number; start?: string; end?: string;
  chats: number; channels: Record<string, number>; left_out: string[];
}
/** The period chats are looked at: the last so many days, or two dates. */
export type ChatPeriod = { days: number } | { start: string; end: string };
export interface ChatThread {
  items: Array<{ sender: "customer" | "team" | "bot" | ""; name: string; text: string; at: string }>;
}
