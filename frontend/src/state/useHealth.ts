import { useCallback, useEffect, useState } from "react";
import { fetchHealth, isAbort, toApiError } from "../lib/api";
import type { Health } from "../types/api";

const RETRY_MS = 10_000;

export function useHealth() {
  const [health, setHealth] = useState<Health | null>(null);
  const [offline, setOffline] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const check = useCallback(() => setAttempt((count) => count + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((result) => {
        setHealth(result);
        setOffline(false);
      })
      .catch((error: unknown) => {
        // Any other failure means something answered, so the API is not offline.
        if (!isAbort(error)) setOffline(toApiError(error).kind === "offline");
      });
    return () => controller.abort();
  }, [attempt]);

  useEffect(() => {
    if (!offline) return;
    const timer = window.setInterval(check, RETRY_MS);
    return () => window.clearInterval(timer);
  }, [offline, check]);

  const reportConnectivity = useCallback((reachable: boolean) => setOffline(!reachable), []);
  return { health, offline, check, reportConnectivity };
}
