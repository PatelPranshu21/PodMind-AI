import { apiClient } from "./api";
import type {
  APIResponse,
  EpisodeAnalysis,
  EpisodeHighlight,
  EpisodeProcessingStatus,
  EpisodeTranscript,
} from "../types/api";

export async function fetchEpisodeProcessingStatus(
  episodeId: string
): Promise<EpisodeProcessingStatus | null> {
  const response = await apiClient.get<APIResponse<EpisodeProcessingStatus>>(
    `/api/v1/episodes/${encodeURIComponent(episodeId)}/processing`
  );
  return response.data.data;
}

export async function triggerEpisodeProcessing(
  episodeId: string
): Promise<EpisodeProcessingStatus | null> {
  const response = await apiClient.post<APIResponse<EpisodeProcessingStatus>>(
    `/api/v1/episodes/${encodeURIComponent(episodeId)}/process`
  );
  return response.data.data;
}

export async function uploadEpisodeTranscript(
  episodeId: string,
  file: File
): Promise<EpisodeTranscript | null> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await apiClient.post<APIResponse<EpisodeTranscript>>(
    `/api/v1/episodes/${encodeURIComponent(episodeId)}/transcript/upload`,
    formData,
    { headers: { "Content-Type": "multipart/form-data" } }
  );
  return response.data.data;
}

export async function fetchEpisodeTranscript(
  episodeId: string
): Promise<EpisodeTranscript | null> {
  const response = await apiClient.get<APIResponse<EpisodeTranscript>>(
    `/api/v1/episodes/${encodeURIComponent(episodeId)}/transcript`
  );
  return response.data.data;
}

export async function fetchEpisodeAnalysis(
  episodeId: string
): Promise<EpisodeAnalysis | null> {
  const response = await apiClient.get<APIResponse<EpisodeAnalysis>>(
    `/api/v1/episodes/${encodeURIComponent(episodeId)}/analysis`
  );
  return response.data.data;
}

export async function fetchEpisodeHighlights(
  episodeId: string
): Promise<EpisodeHighlight[]> {
  const response = await apiClient.get<APIResponse<EpisodeHighlight[]>>(
    `/api/v1/episodes/${encodeURIComponent(episodeId)}/highlights`
  );
  return response.data.data ?? [];
}
