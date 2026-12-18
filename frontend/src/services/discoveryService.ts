import { apiClient } from "./api";
import type {
  APIResponse,
  Episode,
  EpisodesData,
  MonitoringCheckSummary,
  MonitoringStatus,
  PodcastFeed,
  PodcastFeedsData,
  ProcessingJobsData,
} from "../types/api";

export async function addPodcastFeed(feedUrl: string): Promise<PodcastFeed> {
  const response = await apiClient.post<APIResponse<PodcastFeed>>("/api/v1/feeds", {
    feed_url: feedUrl,
  });
  if (!response.data.data) {
    throw new Error("Invalid feed response.");
  }
  return response.data.data;
}

export async function fetchMyFeeds(page = 1, pageSize = 20): Promise<PodcastFeedsData> {
  const response = await apiClient.get<APIResponse<PodcastFeedsData>>("/api/v1/feeds", {
    params: { page, page_size: pageSize },
  });
  return response.data.data ?? { items: [], total: 0, page, page_size: pageSize };
}

export async function deletePodcastFeed(feedId: string): Promise<void> {
  await apiClient.delete(`/api/v1/feeds/${encodeURIComponent(feedId)}`);
}

export async function fetchEpisodes(
  page = 1,
  pageSize = 20,
  sourceType?: "youtube" | "rss" | ""
): Promise<EpisodesData> {
  const response = await apiClient.get<APIResponse<EpisodesData>>("/api/v1/episodes", {
    params: {
      page,
      page_size: pageSize,
      ...(sourceType ? { source_type: sourceType } : {}),
    },
  });
  return response.data.data ?? { items: [], total: 0, page, page_size: pageSize };
}

export async function fetchEpisodeById(episodeId: string): Promise<Episode | null> {
  const response = await apiClient.get<APIResponse<Episode>>(
    `/api/v1/episodes/${encodeURIComponent(episodeId)}`
  );
  return response.data.data ?? null;
}

export async function fetchMonitoringStatus(): Promise<MonitoringStatus | null> {
  const response = await apiClient.get<APIResponse<MonitoringStatus>>(
    "/api/v1/monitoring/status"
  );
  return response.data.data;
}

export async function pauseMonitoringAutomation(): Promise<MonitoringStatus | null> {
  const response = await apiClient.post<APIResponse<MonitoringStatus>>(
    "/api/v1/monitoring/pause"
  );
  return response.data.data;
}

export async function resumeMonitoringAutomation(): Promise<MonitoringStatus | null> {
  const response = await apiClient.post<APIResponse<MonitoringStatus>>(
    "/api/v1/monitoring/resume"
  );
  return response.data.data;
}

export async function triggerManualMonitoringCheck(): Promise<MonitoringCheckSummary> {
  const response = await apiClient.post<APIResponse<MonitoringCheckSummary>>(
    "/api/v1/monitoring/check"
  );
  if (!response.data.data) {
    throw new Error("Invalid monitoring check response.");
  }
  return response.data.data;
}

export async function fetchProcessingJobs(
  page = 1,
  pageSize = 20
): Promise<ProcessingJobsData> {
  const response = await apiClient.get<APIResponse<ProcessingJobsData>>("/api/v1/jobs", {
    params: { page, page_size: pageSize },
  });
  return response.data.data ?? { items: [], total: 0, page, page_size: pageSize };
}
