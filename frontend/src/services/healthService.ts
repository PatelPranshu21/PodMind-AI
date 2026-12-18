import { apiClient } from "./api";
import type { APIResponse, HealthData } from "../types/api";

export async function fetchHealthStatus(): Promise<APIResponse<HealthData>> {
  const response = await apiClient.get<APIResponse<HealthData>>("/health");
  return response.data;
}
