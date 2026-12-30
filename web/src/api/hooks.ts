import { useEffect, useState } from "react";
import { getJson, postJson, type Dispatch, type IntegrityStatus, type Meta, type Placement, type RiskGrid, type Route, type Villages } from "./client";

export interface RequestState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

function useRequest<T>(key: string, path: string | null): RequestState<T> {
  const [state, setState] = useState<RequestState<T>>({ data: null, loading: true, error: null });
  useEffect(() => {
    if (path === null) {
      setState({ data: null, loading: false, error: null });
      return;
    }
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

export function useVillages(date: string): RequestState<Villages> {
  return useRequest(date, `/villages?date=${encodeURIComponent(date)}`);
}

export function useRoute(mock: boolean): RequestState<Route> {
  return useRequest("route", mock ? "/route" : null);
}

export function usePlacement(mock: boolean): RequestState<Placement> {
  return useRequest("placement", mock ? "/placement" : null);
}

export function useDispatch(date: string, enabled: boolean): RequestState<Dispatch> {
  const [state, setState] = useState<RequestState<Dispatch>>({ data: null, loading: false, error: null });
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    setState({ data: null, loading: true, error: null });
    void postJson<Dispatch>("/dispatch", { date }, controller.signal).then(
      (data) => setState({ data, loading: false, error: null }),
      (error: unknown) => {
        if (!controller.signal.aborted) setState({ data: null, loading: false, error: error instanceof Error ? error.message : "Dispatch unavailable" });
      },
    );
    return () => controller.abort();
  }, [date, enabled]);
  return state;
}

export function useIntegrityStatus(): RequestState<IntegrityStatus> {
  return useRequest("integrity", "/integrity/status");
}
