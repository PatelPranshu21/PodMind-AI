import { useCallback, useEffect, useState } from "react";
import { fetchHealthStatus } from "../services/healthService";
import type { HealthData } from "../types/api";

interface UseHealthCheckResult {
  data: HealthData | null;
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
}

export function useHealthCheck(): UseHealthCheckResult {
  const [data, setData] = useState<HealthData | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetchHealthStatus();
      setData(response.data);
    } catch {
      setError("Unable to reach the backend API. Make sure FastAPI is running on port 8000.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return { data, loading, error, refresh };
}
