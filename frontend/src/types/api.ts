export interface APIResponse<T> {
  success: boolean;
  message: string;
  data: T | null;
}

export interface HealthData {
  status: string;
  service: string;
  version: string;
  environment: string;
  database: string;
}

export interface UserInterest {
  id: string;
  topic: string;
  priority: string;
  created_at: string;
}

export interface UserPreference {
  id: string;
  digest_frequency: string;
  email_notifications_enabled: boolean;
  timezone: string;
  updated_at: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string | null;
  is_active: boolean;
  created_at: string;
  preference: UserPreference | null;
  interests: UserInterest[];
}

export interface AuthTokenData {
  access_token: string;
  token_type: string;
  user: User;
}

export interface YouTubeChannelSearchItem {
  youtube_channel_id: string;
  title: string;
  description: string | null;
  thumbnail_url: string | null;
  subscriber_count: number | null;
  is_followed: boolean;
}

export interface ChannelSearchData {
  items: YouTubeChannelSearchItem[];
  next_page_token: string | null;
  prev_page_token: string | null;
  total_results: number;
}

export interface FollowedChannel {
  id: string;
  youtube_channel_id: string;
  title: string;
  description: string | null;
  thumbnail_url: string | null;
  subscriber_count: number | null;
  followed_at: string;
}

export interface FollowedChannelsData {
  items: FollowedChannel[];
  total: number;
  page: number;
  page_size: number;
}

export interface PodcastFeed {
  id: string;
  feed_url: string;
  title: string;
  description: string | null;
  image_url: string | null;
  last_checked_at: string | null;
  status: string;
  followed_at: string;
}

export interface PodcastFeedsData {
  items: PodcastFeed[];
  total: number;
  page: number;
  page_size: number;
}

export interface Episode {
  id: string;
  source_type: "youtube" | "rss";
  external_id: string;
  source_name: string;
  channel_id: string | null;
  feed_id: string | null;
  title: string;
  description: string | null;
  thumbnail_url: string | null;
  published_at: string | null;
  media_url: string | null;
  duration_seconds: number | null;
  processing_status: string | null;
  created_at: string;
}

export interface EpisodesData {
  items: Episode[];
  total: number;
  page: number;
  page_size: number;
}

export interface ProcessingJob {
  id: string;
  episode_id: string;
  episode_title: string;
  source_type: string;
  status: string;
  retry_count: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProcessingJobsData {
  items: ProcessingJob[];
  total: number;
  page: number;
  page_size: number;
}

export interface MonitoringStatus {
  monitoring_enabled: boolean;
  monitoring_interval_hours: number;
  scheduler_running: boolean;
  automation_paused?: boolean;
  auto_process_on_discovery?: boolean;
  ai_analysis_enabled?: boolean;
  ai_analysis_status?: "enabled" | "not_enabled" | string;
  ai_analysis_error?: string | null;
  monitoring_status?: "enabled" | "not_enabled" | string;
  monitoring_error?: string | null;
  youtube_api_configured: boolean;
  last_checked_at: string | null;
  next_scheduled_check_at?: string | null;
  followed_channels_count: number;
  followed_feeds_count: number;
  pending_jobs_count: number;
  discovered_jobs_count?: number;
  queued_jobs_count?: number;
  processing_jobs_count?: number;
  currently_processing_episode_title?: string | null;
  completed_transcripts_count?: number;
  completed_jobs_count?: number;
  failed_jobs_count?: number;
  transcript_unavailable_count?: number;
  ai_analysis_pending_count?: number;
}

export interface MonitoringCheckSummary {
  checked_channels: number;
  checked_feeds: number;
  new_episodes: number;
  new_jobs: number;
  skipped_sources: string[];
  errors: string[];
  checked_at: string;
}

export interface TranscriptSegment {
  id: string;
  segment_index: number;
  start_seconds: number | null;
  end_seconds: number | null;
  text: string;
}

export interface EpisodeTranscript {
  id: string;
  episode_id: string;
  source: string;
  language: string | null;
  raw_text: string;
  has_timestamps: boolean;
  transcript_duration_seconds?: number | null;
  coverage_percentage?: number | null;
  is_partial?: boolean;
  segments: TranscriptSegment[];
  created_at: string;
  updated_at: string;
}

export interface EpisodeHighlight {
  id: string;
  episode_id: string;
  title: string;
  explanation: string;
  start_seconds: number | null;
  end_seconds: number | null;
  key_takeaway: string;
  topic: string;
  supporting_text: string;
  created_at: string;
}

export interface EpisodeAnalysis {
  id: string;
  episode_id: string;
  provider: string;
  model_name: string;
  summary: string;
  main_topics: string[];
  key_takeaways: string[];
  useful_facts: string[];
  entities: string[];
  topic_tags: string[];
  highlights: EpisodeHighlight[];
  created_at: string;
  updated_at: string;
}

export interface EpisodeProcessingStatus {
  episode_id: string;
  job_id: string | null;
  status: string;
  retry_count: number;
  error_message: string | null;
  has_transcript: boolean;
  transcript_source: string | null;
  transcript_duration_seconds?: number | null;
  coverage_percentage?: number | null;
  is_partial?: boolean;
  has_analysis: boolean;
  highlights_count: number;
  updated_at: string | null;
}

export interface Recommendation {
  id: string;
  episode_id: string;
  episode_title: string;
  source_type: string;
  source_name: string;
  thumbnail_url: string | null;
  published_at: string | null;
  media_url: string | null;
  episode_summary: string;
  relevance_score: number;
  matched_interests: string[];
  matched_topics: string[];
  recommendation_reason: string;
  status: string;
  highlights: EpisodeHighlight[];
  created_at: string;
  updated_at: string;
}

export interface RecommendationsData {
  items: Recommendation[];
  total: number;
  page: number;
  page_size: number;
  has_interests: boolean;
}

export interface RecommendationGenerateSummary {
  evaluated_episodes: number;
  recommendations_created: number;
  recommendations_updated: number;
  recommendations_removed: number;
  has_interests: boolean;
}

export interface PersonalizedClip {
  episode_id: string;
  episode_title: string;
  source_name: string;
  source_type: string;
  clip_title: string;
  what_you_will_learn: string;
  matched_interest: string;
  relevance_score: number;
  start_seconds: number;
  end_seconds: number;
  media_url?: string | null;
  watch_url: string | null;
}

export interface PersonalizedClipsData {
  items: PersonalizedClip[];
  total: number;
  has_interests: boolean;
  has_recommendations?: boolean;
}

export interface EmailDigestPreference {
  id: string;
  enabled: boolean;
  frequency: "daily" | "weekly";
  delivery_time: string;
  timezone: string;
  weekly_day: string;
  max_recommendations: number;
  minimum_relevance_score: number;
  email_delivery_configured: boolean;
  email_enabled_globally: boolean;
  updated_at: string;
}

export interface EmailDigestHistoryItem {
  id: string;
  period_key: string;
  scheduled_at: string;
  sent_at: string | null;
  frequency: string;
  status: string;
  recipient_email: string;
  recommendation_count: number;
  provider_message_id: string | null;
  error_message: string | null;
  created_at: string;
}

export interface EmailHistoryData {
  items: EmailDigestHistoryItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface DigestPreview {
  subject: string;
  recommendation_count: number;
  html_body: string;
  text_body: string;
}

export interface ChatCitation {
  id: string;
  transcript_segment_id: string;
  start_time: number | null;
  end_time: number | null;
  relevance_score: number;
  excerpt: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  citations: ChatCitation[];
  created_at: string;
}

export interface PodcastConversation {
  id: string;
  episode_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface PodcastConversationDetail extends PodcastConversation {
  messages: ChatMessage[];
}

export interface AskQuestionResponse {
  user_message: ChatMessage;
  assistant_message: ChatMessage;
}

export interface CrossPodcastCitation {
  id?: string | null;
  episode_id: string;
  episode_title: string;
  source_name: string;
  source_type: string;
  media_url: string | null;
  transcript_segment_id: string;
  start_time: number | null;
  end_time: number | null;
  relevance_score: number;
  excerpt: string;
}

export interface CrossPodcastMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  common_ideas: string[];
  different_perspectives: string[];
  practical_takeaways: string[];
  single_episode_only: boolean;
  citations: CrossPodcastCitation[];
  created_at: string;
}

export interface CrossPodcastConversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface CrossPodcastConversationDetail extends CrossPodcastConversation {
  messages: CrossPodcastMessage[];
}

export interface CrossPodcastAskResponse {
  user_message: CrossPodcastMessage;
  assistant_message: CrossPodcastMessage;
}
