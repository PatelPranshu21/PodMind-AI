import { apiClient } from "./api";
import type {
  APIResponse,
  ChannelSearchData,
  FollowedChannel,
  FollowedChannelsData,
} from "../types/api";

export async function searchYouTubeChannels(
  query: string,
  pageToken?: string | null,
  maxResults = 10
): Promise<ChannelSearchData> {
  const response = await apiClient.get<APIResponse<ChannelSearchData>>(
    "/api/v1/channels/search",
    {
      params: {
        q: query,
        max_results: maxResults,
        ...(pageToken ? { page_token: pageToken } : {}),
      },
    }
  );
  return (
    response.data.data ?? {
      items: [],
      next_page_token: null,
      prev_page_token: null,
      total_results: 0,
    }
  );
}

export async function followChannel(youtubeChannelId: string): Promise<FollowedChannel> {
  const response = await apiClient.post<APIResponse<FollowedChannel>>(
    `/api/v1/channels/${encodeURIComponent(youtubeChannelId)}/follow`
  );
  if (!response.data.data) {
    throw new Error("Invalid follow response.");
  }
  return response.data.data;
}

export async function unfollowChannel(youtubeChannelId: string): Promise<void> {
  await apiClient.delete(`/api/v1/channels/${encodeURIComponent(youtubeChannelId)}/follow`);
}

export async function fetchMyChannels(page = 1, pageSize = 20): Promise<FollowedChannelsData> {
  const response = await apiClient.get<APIResponse<FollowedChannelsData>>(
    "/api/v1/users/me/channels",
    { params: { page, page_size: pageSize } }
  );
  return (
    response.data.data ?? {
      items: [],
      total: 0,
      page,
      page_size: pageSize,
    }
  );
}
