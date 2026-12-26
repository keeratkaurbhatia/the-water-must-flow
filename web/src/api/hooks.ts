import { useEffect, useState } from "react";
import { getJson, type IntegrityStatus, type Meta, type Placement, type RiskGrid, type Route, type Villages } from "./client";

export interface RequestState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

function useRequest<T>(key: string, path: string): RequestState<T> {
  const [state, setState] = useState<RequestState<T>>({ data: null, loading: true, error: null });
  useEffect(() => {
    const controller = new AbortController();
    setState((previous) => ({ ...previous, loading: true, error: null }));
    void getJson<T>(path, controller.signal).then(
      (data) => setState({ data, loading: false, error: null }),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        setState({ data: null, loading: false, error: error instanceof Error ? error.message : "Request failed" });
      },
    );
    return () => controller.abort();
  }, [key, path]);
  return state;
}

export function useMeta(): RequestState<Meta> {
  return useRequest("meta", "/meta");
}

export function useRiskGrid(date: string): RequestState<RiskGrid> {
  return useRequest(date, `/risk-grid?date=${encodeURIComponent(date)}`);
}

export function useVillages(): RequestState<Villages> {
  return useRequest("villages", "/villages");
}

export function useRoute(): RequestState<Route> {
  return useRequest("route", "/route");
}

export function usePlacement(): RequestState<Placement> {
  return useRequest("placement", "/placement");
}

export function useIntegrityStatus(): RequestState<IntegrityStatus> {
  return useRequest("integrity", "/integrity/status");
}
