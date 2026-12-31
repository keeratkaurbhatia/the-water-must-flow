import { useEffect, useMemo, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import { MapboxOverlay, type MapboxOverlayProps } from "@deck.gl/mapbox";
import { GeoJsonLayer, ScatterplotLayer, TextLayer } from "@deck.gl/layers";
import { PathStyleExtension } from "@deck.gl/extensions";
import type { Feature, FeatureCollection, Geometry, LineString, Polygon } from "geojson";
import type { Dispatch, Forecast, Placement, Route, RiskGrid, Villages } from "../api/client";
import { forecastDetails } from "../dashboard";
import { heatColor, opacityFromInterval } from "./heat";

interface GridFeatureProperties {
  heat: number;
  interval: number;
  lat: number;
  lon: number;
  value: string;
}

type GridFeature = Feature<Polygon, GridFeatureProperties>;
type RouteFeature = Feature<LineString, { label: string; selected: boolean }>;

function gridFeatures(grid: RiskGrid | null): FeatureCollection<Polygon, GridFeatureProperties> {
  const cells = grid?.cells ?? [];
  const longitudes = [...new Set(cells.map((cell) => cell.lon))].sort((a, b) => a - b);
  const step = longitudes.length > 1 ? longitudes[1]! - longitudes[0]! : 0;
  const half = step / 2;
  const features: GridFeature[] = cells.map((cell) => {
    return {
      type: "Feature",
      properties: {
        heat: cell.p_heatwave,
        interval: cell.interval_width,
        lat: cell.lat,
        lon: cell.lon,
        value: `${Math.round(cell.p_heatwave * 100)}%`,
      },
      geometry: {
        type: "Polygon",
        coordinates: [[
          [cell.lon - half, cell.lat - half], [cell.lon + half, cell.lat - half],
          [cell.lon + half, cell.lat + half], [cell.lon - half, cell.lat + half],
          [cell.lon - half, cell.lat - half],
        ]],
      },
    };
  });
  return { type: "FeatureCollection", features };
}

function villagesWithRisk(villages: Villages | null, grid: RiskGrid | null) {
  const cells = grid?.cells ?? [];
  const source = villages?.villages ?? [];
  if (!cells.length) return { points: source.map((village) => ({ ...village, risk: village.need_score })), excluded: 0 };
  const latitudes = [...new Set(cells.map((cell) => cell.lat))].sort((a, b) => b - a);
  const longitudes = [...new Set(cells.map((cell) => cell.lon))].sort((a, b) => a - b);
  if (latitudes.length < 2 || longitudes.length < 2) {
    return { points: source.map((village) => ({ ...village, risk: village.need_score })), excluded: 0 };
  }
  const latStep = Math.abs(latitudes[0]! - latitudes[1]!);
  const lonStep = Math.abs(longitudes[1]! - longitudes[0]!);
  const riskById = new Map(cells.map((cell, index) => [index, cell.p_heatwave]));
  const points: Array<(typeof source)[number] & { risk: number }> = [];
  let excluded = 0;
  for (const village of source) {
    if (village.lat > latitudes[0]! + latStep / 2 || village.lat < latitudes.at(-1)! - latStep / 2 ||
        village.lon < longitudes[0]! - lonStep / 2 || village.lon > longitudes.at(-1)! + lonStep / 2) {
      excluded += 1;
      continue;
    }
    const row = Math.max(0, Math.min(latitudes.length - 1, Math.round((latitudes[0]! - village.lat) / latStep)));
    const column = Math.max(0, Math.min(longitudes.length - 1, Math.round((village.lon - longitudes[0]!) / lonStep)));
    points.push({ ...village, risk: riskById.get(row * longitudes.length + column) ?? village.need_score });
  }
  return { points, excluded };
}

function routeFeatures(route: Route | null): FeatureCollection<LineString, { label: string; selected: boolean }> {
  const variants = route?.variants ?? {};
  const features: RouteFeature[] = Object.entries(variants).flatMap(([name, variant]) => {
    const path = variant.path as unknown as { type?: string; coordinates?: number[][] };
    if (path.type !== "LineString" || !path.coordinates) return [];
    return [{
      type: "Feature",
      properties: { label: name, selected: name === "survivable" },
      geometry: { type: "LineString", coordinates: path.coordinates },
    }];
  });
  return { type: "FeatureCollection", features };
}

interface MapViewProps {
  mode: "Forecast" | "Dispatch";
  grid: RiskGrid | null;
  villages: Villages | null;
  route: Route | null;
  placement: Placement | null;
  dispatch: Dispatch | null;
  loading: boolean;
  error: string | null;
  onCellClick?: (lat: number, lon: number) => void;
  onVillageClick?: (id: string) => void;
  forecast?: Forecast | null;
  forecastPlace?: string;
  forecastError?: string;
  onCloseForecast?: () => void;
  revealTruth?: boolean;
}

export function MapView({ mode, grid, villages, route, placement, dispatch, loading, error, onCellClick, onVillageClick, forecast, forecastPlace, forecastError, onCloseForecast, revealTruth = false }: MapViewProps) {
  const mapElement = useRef<HTMLDivElement>(null);
  const overlay = useRef<MapboxOverlay | null>(null);
  const latestLayers = useRef<NonNullable<MapboxOverlayProps["layers"]>>([]);
  const [shimmer, setShimmer] = useState(0.94);
  const [zoom, setZoom] = useState(6);
  const [hoverCell, setHoverCell] = useState<GridFeatureProperties | null>(null);
  const heatData = useMemo(() => gridFeatures(grid), [grid]);
  const labelCells = useMemo(() => {
    const cells = grid?.cells ?? [];
    const latitudes = [...new Set(cells.map((cell) => cell.lat))].sort((a, b) => b - a);
    const longitudes = [...new Set(cells.map((cell) => cell.lon))].sort((a, b) => a - b);
    const labelLatitudes = new Set(latitudes.filter((_, index) => index % 5 === 2 && index >= 7 && index <= 42));
    const labelLongitudes = new Set(longitudes.filter((_, index) => index % 5 === 2 && index >= 7 && index <= 42));
    return cells.filter((cell) => labelLatitudes.has(cell.lat) && labelLongitudes.has(cell.lon));
  }, [grid]);
  const routeData = useMemo(() => routeFeatures(route), [route]);
  const villageResult = useMemo(() => villagesWithRisk(villages, grid), [villages, grid]);
  const villageData = villageResult.points;
  const assignedIds = useMemo(() => new Set(dispatch?.assignments.map((item) => item.village) ?? []), [dispatch]);
  const overviewVillages = useMemo(() => {
    const ranked = [...villageData].sort((a, b) => b.need_score - a.need_score || a.id.localeCompare(b.id));
    const selected = ranked.slice(0, 80);
    const selectedIds = new Set(selected.map((item) => item.id));
    return selected.concat(villageData.filter((item) => assignedIds.has(item.id) && !selectedIds.has(item.id)));
  }, [villageData, assignedIds]);
  const displayVillages = grid?.mock || zoom >= 8 ? villageData : overviewVillages;
  const depotData = useMemo(() => (placement?.candidates ?? []).flatMap((candidate) => {
    const point = candidate as unknown as { lat?: number; lon?: number };
    return Number.isFinite(point.lat) && Number.isFinite(point.lon) ? [{ lat: point.lat!, lon: point.lon! }] : [];
  }), [placement]);

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) return;
    const started = performance.now();
    const timer = window.setInterval(() => {
      const phase = ((performance.now() - started) % 1300) / 1300;
      setShimmer(0.94 + 0.06 * (0.5 - 0.5 * Math.cos(phase * Math.PI * 2)));
    }, 50);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (!mapElement.current) return;
    const map = new maplibregl.Map({
      container: mapElement.current,
      style: {
        version: 8,
        sources: { "rajasthan": { type: "image", url: "/images/rajasthan-underlay.png", coordinates: [[68, 31], [79, 31], [79, 23], [68, 23]] } },
        layers: [{
          id: "void-background",
          type: "background",
          paint: { "background-color": getComputedStyle(document.documentElement).getPropertyValue("--map-sea").trim() },
        }, { id: "rajasthan", type: "raster", source: "rajasthan", paint: { "raster-opacity": 1 } }],
      },
      center: [72, 27],
      zoom: 6,
      pitch: 35,
      attributionControl: false,
      renderWorldCopies: false,
    });
    const deckOverlay = new MapboxOverlay({ interleaved: false, layers: latestLayers.current });
    let attached = false;
    const attachOverlay = () => {
      if (attached || !map.loaded()) return;
      map.resize();
      map.addControl(deckOverlay);
      overlay.current = deckOverlay;
      deckOverlay.setProps({ layers: latestLayers.current });
      attached = true;
    };
    map.on("load", attachOverlay);
    const updateZoom = () => setZoom(map.getZoom());
    map.on("zoom", updateZoom);
    if (map.loaded()) attachOverlay();
    return () => {
      map.off("load", attachOverlay);
      map.off("zoom", updateZoom);
      if (attached) map.removeControl(deckOverlay);
      map.remove();
      overlay.current = null;
    };
  }, []);

  useEffect(() => {
    const layers = [
      new GeoJsonLayer<GridFeatureProperties>({
        id: "risk-grid",
        visible: mode === "Forecast",
        data: heatData,
        filled: true,
        stroked: true,
        pickable: true,
        onHover: ({ object }) => setHoverCell(object?.properties ?? null),
        onClick: ({ object }) => { if (object) onCellClick?.(object.properties.lat, object.properties.lon); },
        getFillColor: (feature) => [...heatColor(feature.properties.heat), Math.round(opacityFromInterval(feature.properties.interval) * 255)],
        getLineColor: [74, 63, 52, 75],
        lineWidthMinPixels: 0.5,
        getLineWidth: 0.5,
      }),
      new GeoJsonLayer<
        { label: string; selected: boolean },
        {
          getDashArray: (feature: Feature<Geometry, { label: string; selected: boolean }>) => [number, number];
          dashJustified: boolean;
        }
      >({
        id: "road-route-geojson",
        visible: mode === "Dispatch",
        data: routeData,
        filled: false,
        stroked: true,
        getLineColor: (feature) => feature.properties.selected ? [255, 176, 103, 255] : [240, 228, 204, 210],
        getLineWidth: (feature) => feature.properties.selected ? 3 : 2,
        lineWidthUnits: "pixels",
        getDashArray: (feature) => feature.properties.selected ? [4 + (shimmer - 0.94) * 16, 3] : [0, 0],
        dashJustified: true,
        extensions: [new PathStyleExtension({ dash: true })],
      }),
      new ScatterplotLayer({
        id: "villages",
        visible: true,
        data: displayVillages,
        getPosition: (item) => [item.lon, item.lat],
        getRadius: (item) => grid?.mock ? 90 + item.need_score * 220 : assignedIds.has(item.id) ? 5 : zoom >= 8 ? 2 : 3,
        radiusMinPixels: grid?.mock ? 5 : 2,
        radiusMaxPixels: grid?.mock ? 14 : 5,
        radiusUnits: grid?.mock ? "meters" : "pixels",
        getFillColor: (item) => grid?.mock ? [255, 253, 248, 245] : assignedIds.has(item.id) ? [255, 222, 125, 255] : [255, 91, 40, 245],
        getLineColor: (item) => grid?.mock ? [...heatColor(item.risk), 255] : [45, 20, 10, 255],
        lineWidthMinPixels: grid?.mock ? 2 : 1,
        stroked: true,
        filled: true,
        pickable: true,
        onClick: ({ object }) => { if (object) onVillageClick?.(object.id); },
      }),
      new ScatterplotLayer({
        id: "sietch-depots",
        visible: mode === "Dispatch",
        data: depotData,
        getPosition: (item: { lon: number; lat: number }) => [item.lon, item.lat],
        getRadius: 350,
        radiusMinPixels: 7,
        radiusUnits: "meters",
        getFillColor: [255, 122, 61, 255],
        stroked: true,
        getLineColor: [255, 253, 248, 255],
        lineWidthMinPixels: 2,
      }),
      new TextLayer({
        id: "risk-values",
        visible: mode === "Forecast",
        data: labelCells,
        parameters: { depthTest: false },
        getPosition: (cell) => [cell.lon, cell.lat],
        getText: (cell) => `${Math.round(cell.p_heatwave * 100)}%`,
        getSize: 12,
        sizeUnits: "pixels",
        getColor: [255, 248, 237, 255],
        fontFamily: "JetBrains Mono",
        fontWeight: 700,
        characterSet: "auto",
        pickable: false,
      }),
    ];
    latestLayers.current = layers;
    overlay.current?.setProps({ layers });
  }, [mode, grid, displayVillages, assignedIds, depotData, routeData, heatData, labelCells, shimmer, zoom, onCellClick, onVillageClick]);

  return (
    <section className="map-frame" aria-label={`${mode} map`}>
      <div className="map-canvas" ref={mapElement} />
      {mode === "Forecast" && hoverCell && <div className="map-hover" data-testid="cell-tooltip">Heat-wave chance: {Math.round(hoverCell.heat * 100)}%</div>}
      {mode === "Forecast" && forecast && <div className="map-forecast corner-panel" data-testid="point-inspector"><button type="button" data-testid="close-inspector" onClick={onCloseForecast}>×</button><strong>{forecastPlace ?? "Grid point"}</strong><p>{forecast.cell.lat.toFixed(2)}° N, {forecast.cell.lon.toFixed(2)}° E</p><p>{forecastDetails(forecast)}</p></div>}
      {mode === "Forecast" && forecastError && <div className="map-hover" role="alert">{forecastError}</div>}
      {revealTruth && <div className="truth-overlay" data-testid="truth-overlay">Realised heat-wave dates are marked in the replay timeline.</div>}
      {mode === "Forecast" && <div className="map-legend" aria-label="Risk map legend">
        <span className="legend-title">Heat risk</span>
        <span><i className="legend-dot heat-low" /> Low</span>
        <span><i className="legend-dot heat-high" /> High</span>
        <span className="legend-number numeric">Cell values · 0.1° grid</span>
      </div>}
      {mode === "Dispatch" && <div className="map-legend" aria-label="Dispatch map legend">
        <span className="legend-title">Village need</span>
        <span>Orange · highest need</span>
        <span>Gold · assigned</span>
      </div>}
      <div className="map-status" aria-live="polite" title={error ?? undefined}>
        {mode === "Dispatch" ?
          `${dispatch?.assignments.length ?? 0} assignments · ${displayVillages.length} villages shown` :
          loading ? "Loading risk surface" : error ? "Risk surface unavailable" :
            `${grid?.cells.length ?? 0} ${grid?.mock ? "mock " : ""}grid cells · ${displayVillages.length} villages shown`}
        {!loading && villageResult.excluded > 0 && ` · ${villageResult.excluded} off-grid ${grid?.mock ? "mock " : ""}${villageResult.excluded === 1 ? "village" : "villages"} omitted`}
      </div>
      <span className="visually-hidden">Grid centres run north to south in descending latitude order.</span>
    </section>
  );
}
