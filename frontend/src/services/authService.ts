import { apiClient } from "./api";
import type { APIResponse, AuthTokenData, User } from "../types/api";

export async function registerUser(payload: {
  email: string;
  full_name: string;
  password: string;
}): Promise<AuthTokenData> {
  const response = await apiClient.post<APIResponse<AuthTokenData>>(
    "/api/v1/auth/register",
    payload
  );
  if (!response.data.data) {
    throw new Error("Invalid registration response.");
  }
  return response.data.data;
}

export async function loginUser(payload: {
  email: string;
  password: string;
}): Promise<AuthTokenData> {
  const response = await apiClient.post<APIResponse<AuthTokenData>>(
    "/api/v1/auth/login",
    payload
  );
  if (!response.data.data) {
    throw new Error("Invalid login response.");
  }
  return response.data.data;
}

export async function fetchCurrentUser(): Promise<User> {
  const response = await apiClient.get<APIResponse<User>>("/api/v1/auth/me");
  if (!response.data.data) {
    throw new Error("Invalid user response.");
  }
  return response.data.data;
}

export async function logoutUser(): Promise<void> {
  try {
    await apiClient.post("/api/v1/auth/logout");
  } catch {
    // Always clear local session even if server logout fails
  }
}
