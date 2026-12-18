import { apiClient } from "./api";
import type {
  APIResponse,
  AskQuestionResponse,
  PodcastConversation,
  PodcastConversationDetail,
} from "../types/api";

export async function createConversation(
  episodeId: string,
  title?: string
): Promise<PodcastConversation | null> {
  const response = await apiClient.post<APIResponse<PodcastConversation>>(
    `/api/v1/episodes/${encodeURIComponent(episodeId)}/chat/conversations`,
    title ? { title } : {}
  );
  return response.data.data;
}

export async function listEpisodeConversations(
  episodeId: string
): Promise<PodcastConversation[]> {
  const response = await apiClient.get<APIResponse<PodcastConversation[]>>(
    `/api/v1/episodes/${encodeURIComponent(episodeId)}/chat/conversations`
  );
  return response.data.data ?? [];
}

export async function getConversationDetail(
  conversationId: string
): Promise<PodcastConversationDetail | null> {
  const response = await apiClient.get<APIResponse<PodcastConversationDetail>>(
    `/api/v1/chat/conversations/${encodeURIComponent(conversationId)}`
  );
  return response.data.data;
}

export async function deleteConversation(conversationId: string): Promise<void> {
  await apiClient.delete(`/api/v1/chat/conversations/${encodeURIComponent(conversationId)}`);
}

export async function sendChatMessage(
  conversationId: string,
  question: string
): Promise<AskQuestionResponse | null> {
  const response = await apiClient.post<APIResponse<AskQuestionResponse>>(
    `/api/v1/chat/conversations/${encodeURIComponent(conversationId)}/messages`,
    { question },
    { timeout: 90000 }
  );
  return response.data.data;
}
