import { apiClient } from "./api";
import type {
  APIResponse,
  CrossPodcastAskResponse,
  CrossPodcastConversation,
  CrossPodcastConversationDetail,
} from "../types/api";

export async function createCrossConversation(
  title?: string
): Promise<CrossPodcastConversation | null> {
  const response = await apiClient.post<APIResponse<CrossPodcastConversation>>(
    "/api/v1/cross-podcast/conversations",
    title ? { title } : {}
  );
  return response.data.data;
}

export async function listCrossConversations(): Promise<CrossPodcastConversation[]> {
  const response = await apiClient.get<APIResponse<CrossPodcastConversation[]>>(
    "/api/v1/cross-podcast/conversations"
  );
  return response.data.data ?? [];
}

export async function getCrossConversationDetail(
  conversationId: string
): Promise<CrossPodcastConversationDetail | null> {
  const response = await apiClient.get<APIResponse<CrossPodcastConversationDetail>>(
    `/api/v1/cross-podcast/conversations/${encodeURIComponent(conversationId)}`
  );
  return response.data.data;
}

export async function deleteCrossConversation(conversationId: string): Promise<void> {
  await apiClient.delete(
    `/api/v1/cross-podcast/conversations/${encodeURIComponent(conversationId)}`
  );
}

export async function askCrossPodcastQuestion(
  conversationId: string,
  payload: {
    query: string;
    source_type?: "youtube" | "rss";
    max_episodes?: number;
  }
): Promise<CrossPodcastAskResponse | null> {
  const response = await apiClient.post<APIResponse<CrossPodcastAskResponse>>(
    `/api/v1/cross-podcast/conversations/${encodeURIComponent(conversationId)}/messages`,
    payload,
    { timeout: 90000 }
  );
  return response.data.data;
}
