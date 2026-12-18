import { apiClient } from "./api";
import type {
  APIResponse,
  DigestPreview,
  EmailDigestHistoryItem,
  EmailDigestPreference,
  EmailHistoryData,
} from "../types/api";

export async function fetchEmailPreferences(): Promise<EmailDigestPreference | null> {
  const response = await apiClient.get<APIResponse<EmailDigestPreference>>(
    "/api/v1/email/preferences"
  );
  return response.data.data;
}

export async function updateEmailPreferences(payload: {
  enabled: boolean;
  frequency: "daily" | "weekly";
  delivery_time: string;
  timezone: string;
  weekly_day: string;
  max_recommendations: number;
  minimum_relevance_score: number;
}): Promise<EmailDigestPreference | null> {
  const response = await apiClient.put<APIResponse<EmailDigestPreference>>(
    "/api/v1/email/preferences",
    payload
  );
  return response.data.data;
}

export async function fetchEmailHistory(page = 1, pageSize = 20): Promise<EmailHistoryData> {
  const response = await apiClient.get<APIResponse<EmailHistoryData>>("/api/v1/email/history", {
    params: { page, page_size: pageSize },
  });
  return response.data.data ?? { items: [], total: 0, page, page_size: pageSize };
}

export async function previewEmailDigest(): Promise<DigestPreview | null> {
  const response = await apiClient.post<APIResponse<DigestPreview>>(
    "/api/v1/email/digest/preview"
  );
  return response.data.data;
}

export async function sendTestEmailDigest(): Promise<EmailDigestHistoryItem | null> {
  const response = await apiClient.post<APIResponse<EmailDigestHistoryItem>>(
    "/api/v1/email/digest/send-test"
  );
  return response.data.data;
}

export async function unsubscribeByToken(token: string): Promise<string> {
  const response = await apiClient.post<APIResponse<null>>("/api/v1/email/unsubscribe", {
    token,
  });
  return response.data.message;
}
