import { apiClient } from "./api";
import type {
  APIResponse,
  PersonalizedClipsData,
  Recommendation,
  RecommendationGenerateSummary,
  RecommendationsData,
} from "../types/api";

export async function fetchRecommendations(params: {
  page?: number;
  pageSize?: number;
  interest?: string;
  sortBy?: "relevance" | "newest" | "score";
}): Promise<RecommendationsData> {
  const response = await apiClient.get<APIResponse<RecommendationsData>>(
    "/api/v1/recommendations",
    {
      params: {
        page: params.page ?? 1,
        page_size: params.pageSize ?? 20,
        ...(params.interest ? { interest: params.interest } : {}),
        sort_by: params.sortBy ?? "relevance",
      },
    }
  );
  return (
    response.data.data ?? {
      items: [],
      total: 0,
      page: 1,
      page_size: 20,
      has_interests: false,
    }
  );
}

export async function fetchPersonalizedClips(limit = 6): Promise<PersonalizedClipsData> {
  const response = await apiClient.get<APIResponse<PersonalizedClipsData>>(
    "/api/v1/recommendations/clips",
    { params: { limit } }
  );
  return response.data.data ?? { items: [], total: 0, has_interests: false, has_recommendations: false };
}

export async function fetchSavedRecommendations(
  page = 1,
  pageSize = 20
): Promise<RecommendationsData> {
  const response = await apiClient.get<APIResponse<RecommendationsData>>(
    "/api/v1/recommendations/saved",
    { params: { page, page_size: pageSize } }
  );
  return (
    response.data.data ?? {
      items: [],
      total: 0,
      page,
      page_size: pageSize,
      has_interests: true,
    }
  );
}

export async function generateRecommendations(): Promise<RecommendationGenerateSummary | null> {
  const response = await apiClient.post<APIResponse<RecommendationGenerateSummary>>(
    "/api/v1/recommendations/generate"
  );
  return response.data.data;
}

export async function saveRecommendation(id: string): Promise<Recommendation | null> {
  const response = await apiClient.post<APIResponse<Recommendation>>(
    `/api/v1/recommendations/${encodeURIComponent(id)}/save`
  );
  return response.data.data;
}

export async function dismissRecommendation(id: string): Promise<Recommendation | null> {
  const response = await apiClient.post<APIResponse<Recommendation>>(
    `/api/v1/recommendations/${encodeURIComponent(id)}/dismiss`
  );
  return response.data.data;
}

export async function markRecommendationViewed(id: string): Promise<Recommendation | null> {
  const response = await apiClient.post<APIResponse<Recommendation>>(
    `/api/v1/recommendations/${encodeURIComponent(id)}/view`
  );
  return response.data.data;
}

export async function recordClipWatchProgress(payload: {
  episode_id: string;
  start_seconds: number;
  end_seconds: number;
  played_seconds: number;
}): Promise<{ is_watched: boolean; progress_ratio: number } | null> {
  try {
    const response = await apiClient.post<
      APIResponse<{ is_watched: boolean; progress_ratio: number }>
    >("/api/v1/recommendations/clips/progress", payload);
    return response.data.data ?? null;
  } catch {
    return null;
  }
}
