import { apiClient } from "./api";
import type { APIResponse, UserInterest } from "../types/api";

export async function fetchInterestCategories(): Promise<string[]> {
  const response = await apiClient.get<APIResponse<{ categories: string[] }>>(
    "/api/v1/interests"
  );
  return response.data.data?.categories ?? [];
}

export async function fetchMyInterests(): Promise<UserInterest[]> {
  const response = await apiClient.get<APIResponse<{ interests: UserInterest[] }>>(
    "/api/v1/users/me/interests"
  );
  return response.data.data?.interests ?? [];
}

export async function updateMyInterests(interests: string[]): Promise<UserInterest[]> {
  const response = await apiClient.put<APIResponse<{ interests: UserInterest[] }>>(
    "/api/v1/users/me/interests",
    { interests }
  );
  return response.data.data?.interests ?? [];
}
