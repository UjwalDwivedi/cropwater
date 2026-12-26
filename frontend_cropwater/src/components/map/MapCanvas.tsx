// The MapLibre canvas. Geometry is loaded once; per-window values are pushed into
// feature-state so scrubbing the timeline only repaints, never re-tiles.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import MapGL, { Layer, Source, type MapLayerMouseEvent, type MapRef } from "react-map-gl/maplibre";
import type { ExpressionSpecification, FilterSpecification, StyleSpecification } from "maplibre-gl";
import buffer from "@turf/buffer";
import { Compass, Maximize, Minus, Plus } from "lucide-react";
import { Tip } from "@/components/common/InfoTip";
import {
  CROP_CLASSES,
  NO_DATA_COLOR,
  STAGES,
  STATUS_CLASSES,
  STATUS_NONE,
  STRESS_CLASSES,
  ZONES,
  statusDef,
  type LayerId,
} from "@/lib/constants";
import { cropLabel, passesFilters } from "@/lib/derive";
import { useUi, type Filters } from "@/lib/store";
import type { CanalCollection, ClassDef, FieldCollection, FieldProperties, WindowState } from "@/lib/types";

const OPENFREEMAP = (style: string) => `https://tiles.openfreemap.org/styles/${style}`;
const SATELLITE: StyleSpecification = {
  version: 8,
  sources: {
    esri: {
      type: "raster",
      tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
      tileSize: 256,
      maxzoom: 19,
      attribution: "Imagery © Esri, Maxar, Earthstar Geographics",
    },
  },
  layers: [{ id: "esri-imagery", type: "raster", source: "esri" }],
};

const expr = (e: unknown[]) => e as unknown as ExpressionSpecification;
const matchColors = (input: unknown[], classes: ClassDef[], fallback: string) =>
  expr(["match", input, ...classes.flatMap((c) => [c.id, c.color]), fallback]);

function fillColor(layer: LayerId, classes: ClassDef[], stages: ClassDef[]) {
  if (layer === "crop") return matchColors(["get", "crop_id"], classes, NO_DATA_COLOR);
  if (layer === "stage") return matchColors(["coalesce", ["feature-state", "stage"], -9], stages, NO_DATA_COLOR);
  if (layer === "stress")
    return matchColors(["coalesce", ["feature-state", "stress_class"], -9], STRESS_CLASSES, NO_DATA_COLOR);
  return matchColors(
    ["coalesce", ["feature-state", "status"], -9],
    [...STATUS_CLASSES, STATUS_NONE],
    NO_DATA_COLOR,
  );
}

function layerFilter(f: Filters): FilterSpecification {
  const conds: unknown[] = [];
  if (f.crops.length) conds.push(["in", ["get", "crop_id"], ["literal", f.crops]]);
  if (f.regions.length) conds.push(["in", ["get", "region"], ["literal", f.regions]]);
  if (f.zones.length) conds.push(["in", ["get", "zone"], ["literal", f.zones]]);
  if (f.minConfidence > 0) conds.push([">=", ["get", "confidence"], f.minConfidence]);
  if (!f.showUncertain) conds.push(["!", ["get", "uncertain"]]);
  return ["all", ...conds] as unknown as FilterSpecification;
}

const NICE = [1, 2, 5];
function niceDistance(maxMetres: number) {
  const pow = 10 ** Math.floor(Math.log10(maxMetres));
  const n = [...NICE].reverse().find((v) => v * pow <= maxMetres) ?? 1;
  return n * pow;
}

export interface MapCanvasProps {
  fields: FieldCollection;
  state: WindowState | undefined;
  canals: CanalCollection | undefined;
  classes: ClassDef[];
  stages: ClassDef[];
  bounds: [number, number, number, number];
  dark: boolean;
  /** extra right padding in px when the field drawer is open */
  rightInset: number;
  onInView: (ids: Set<number>) => void;
}

export default function MapCanvas({ fields, state, canals, classes, stages, bounds, dark, rightInset, onInView }: MapCanvasProps) {
  const mapRef = useRef<MapRef>(null);
  const layer = useUi((s) => s.layer);
  const basemap = useUi((s) => s.basemap);
  const showBoundaries = useUi((s) => s.showBoundaries);
  const showCanal = useUi((s) => s.showCanal);
  const filters = useUi((s) => s.filters);
  const selected = useUi((s) => s.selectedField);
  const setUi = useUi((s) => s.set);

  const [hoverId, setHoverId] = useState<number | undefined>();
  const [ready, setReady] = useState(false);
  const tooltipRef = useRef<HTMLDivElement>(null);
  const coordRef = useRef<HTMLSpanElement>(null);
  const scaleBarRef = useRef<HTMLSpanElement>(null);
  const scaleLabelRef = useRef<HTMLSpanElement>(null);
  const compassRef = useRef<SVGSVGElement>(null);
  const hoverRef = useRef<number | undefined>(undefined);
  const selectedRef = useRef<number | undefined>(undefined);
  const stateRef = useRef<WindowState | undefined>(undefined);
  const clickedRef = useRef(false);

  const onDark = dark || basemap === "satellite";
  const mapStyle = basemap === "satellite" ? SATELLITE : OPENFREEMAP(dark ? "dark" : "positron");

  const lookup = useMemo(() => {
    const props = new Map<number, FieldProperties>();
    const boxes = new Map<number, [number, number, number, number]>();
    for (const f of fields.features) {
      props.set(f.properties.field_id, f.properties);
      let w = Infinity;
      let s = Infinity;
      let e = -Infinity;
      let n = -Infinity;
      for (const c of f.geometry.coordinates[0] ?? []) {
        const x = c[0] ?? 0;
        const y = c[1] ?? 0;
        w = Math.min(w, x);
        e = Math.max(e, x);
        s = Math.min(s, y);
        n = Math.max(n, y);
      }
      boxes.set(f.properties.field_id, [w, s, e, n]);
    }
    return { props, boxes };
  }, [fields]);

  const statusById = useMemo(() => {
    const m = new Map<number, number>();
    state?.field_ids.forEach((id, i) => m.set(id, state.status[i] ?? -1));
    return m;
  }, [state]);

  const bands = useMemo(() => {
    if (!canals) return undefined;
    return [5, 3, 1].flatMap((km, i) => {
      const data = buffer(canals, km, { units: "kilometers", steps: 16 });
      return data ? [{ id: ["far", "mid", "near"][i] ?? "near", zone: ZONES[2 - i], data }] : [];
    });
  }, [canals]);

  // ----- feature-state -----
  const applyState = useCallback(() => {
    const map = mapRef.current?.getMap();
    const st = stateRef.current;
    if (!map || !map.getSource("fields")) return;
    if (st) {
      for (let i = 0; i < st.field_ids.length; i++) {
        const id = st.field_ids[i];
        if (id == null) continue;
        map.setFeatureState(
          { source: "fields", id },
          { stage: st.stage[i] ?? -9, stress_class: st.stress_class[i] ?? -9, status: st.status[i] ?? -9, loaded: true },
        );
      }
    }
    if (selectedRef.current != null) map.setFeatureState({ source: "fields", id: selectedRef.current }, { selected: true });
  }, []);

  useEffect(() => {
    stateRef.current = state;
    applyState();
  }, [state, applyState, ready]);

  // A basemap switch reloads the style and wipes feature-state: put it back once the source returns.
  const heal = useCallback(() => {
    const map = mapRef.current?.getMap();
    const first = stateRef.current?.field_ids[0];
    if (!map || first == null || !map.getSource("fields")) return;
    if (map.getFeatureState({ source: "fields", id: first })["loaded"] !== true) applyState();
  }, [applyState]);

  useEffect(() => {
    const map = mapRef.current?.getMap();
    if (!map) return;
    const prev = selectedRef.current;
    selectedRef.current = selected;
    if (!map.getSource("fields")) return;
    if (prev != null) map.setFeatureState({ source: "fields", id: prev }, { selected: false });
    if (selected != null) {
      map.setFeatureState({ source: "fields", id: selected }, { selected: true });
      const box = lookup.boxes.get(selected);
      // Selections that did not come from a click (shared link, search) bring the field into view.
      if (box && !clickedRef.current) {
        map.fitBounds(box, {
          padding: { top: 140, bottom: 220, left: 60, right: 60 + rightInset },
          maxZoom: 14.2,
          duration: 900,
        });
      }
    }
    clickedRef.current = false;
    // rightInset is read at selection time only
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, lookup, ready]);

  // ----- fields in view -----
  const reportInView = useCallback(() => {
    const map = mapRef.current?.getMap();
    if (!map) return;
    const b = map.getBounds();
    const ids = new Set<number>();
    const f = useUi.getState().filters;
    for (const [id, box] of lookup.boxes) {
      const cx = (box[0] + box[2]) / 2;
      const cy = (box[1] + box[3]) / 2;
      if (cx < b.getWest() || cx > b.getEast() || cy < b.getSouth() || cy > b.getNorth()) continue;
      const p = lookup.props.get(id);
      if (p && passesFilters(p, f)) ids.add(id);
    }
    onInView(ids);
  }, [lookup, onInView]);

  useEffect(() => {
    reportInView();
  }, [filters, reportInView, ready]);

  // ----- chrome: scale bar, compass -----
  const updateChrome = useCallback(() => {
    const map = mapRef.current?.getMap();
    if (!map) return;
    const lat = map.getCenter().lat;
    const mPerPx = (40_075_016.686 * Math.cos((lat * Math.PI) / 180)) / (512 * 2 ** map.getZoom());
    const dist = niceDistance(mPerPx * 96);
    if (scaleBarRef.current) scaleBarRef.current.style.width = `${dist / mPerPx}px`;
    if (scaleLabelRef.current) scaleLabelRef.current.textContent = dist >= 1000 ? `${dist / 1000} km` : `${dist} m`;
    if (compassRef.current) compassRef.current.style.transform = `rotate(${-map.getBearing() - 45}deg)`;
  }, []);

  const setHover = useCallback((id: number | undefined) => {
    const map = mapRef.current?.getMap();
    if (!map || hoverRef.current === id) return;
    if (hoverRef.current != null && map.getSource("fields"))
      map.setFeatureState({ source: "fields", id: hoverRef.current }, { hover: false });
    if (id != null) map.setFeatureState({ source: "fields", id }, { hover: true });
    hoverRef.current = id;
    setHoverId(id);
  }, []);

  const onMouseMove = useCallback(
    (e: MapLayerMouseEvent) => {
      if (coordRef.current)
        coordRef.current.textContent = `${e.lngLat.lat.toFixed(4)}°N  ${e.lngLat.lng.toFixed(4)}°E`;
      const id = e.features?.[0]?.id;
      setHover(typeof id === "number" ? id : undefined);
      if (tooltipRef.current) tooltipRef.current.style.transform = `translate(${e.point.x + 14}px, ${e.point.y + 14}px)`;
    },
    [setHover],
  );

  const onClick = useCallback(
    (e: MapLayerMouseEvent) => {
      const id = e.features?.[0]?.id;
      clickedRef.current = true;
      setUi({ selectedField: typeof id === "number" ? id : undefined });
    },
    [setUi],
  );

  const filter = useMemo(() => layerFilter(filters), [filters]);
  const color = useMemo(() => fillColor(layer, classes, stages), [layer, classes, stages]);
  const outline = onDark ? "#f8fafc" : "#1e293b";
  const hovered = hoverId != null ? lookup.props.get(hoverId) : undefined;

  const fitAll = () =>
    mapRef.current?.fitBounds(bounds, { padding: { top: 110, bottom: 190, left: 40, right: 40 + rightInset }, duration: 700 });

  return (
    <div className="absolute inset-0">
      <MapGL
        ref={mapRef}
        mapStyle={mapStyle}
        initialViewState={{ bounds, fitBoundsOptions: { padding: { top: 110, bottom: 190, left: 40, right: 40 } } }}
        minZoom={8}
        maxZoom={17}
        maxBounds={[bounds[0] - 0.6, bounds[1] - 0.5, bounds[2] + 0.6, bounds[3] + 0.5]}
        interactiveLayerIds={["fields-fill"]}
        cursor={hoverId != null ? "pointer" : "grab"}
        dragRotate
        attributionControl={{ compact: false }}
        onLoad={() => {
          setReady(true);
          updateChrome();
        }}
        onMove={updateChrome}
        onMoveEnd={reportInView}
        onMouseMove={onMouseMove}
        onMouseLeave={() => setHover(undefined)}
        onClick={onClick}
        onSourceData={(e) => {
          if (e.sourceId === "fields") heal();
        }}
        onIdle={heal}
        style={{ width: "100%", height: "100%" }}
      >
        {bands && showCanal
          ? bands.map((b) => (
              <Source key={b.id} id={`band-${b.id}`} type="geojson" data={b.data}>
                <Layer
                  id={`band-${b.id}-fill`}
                  type="fill"
                  paint={{ "fill-color": b.zone?.color ?? "#0f766e", "fill-opacity": onDark ? 0.13 : 0.09 }}
                />
                <Layer
                  id={`band-${b.id}-line`}
                  type="line"
                  paint={{
                    "line-color": b.zone?.color ?? "#0f766e",
                    "line-width": 1,
                    "line-dasharray": [3, 3],
                    "line-opacity": 0.7,
                  }}
                />
              </Source>
            ))
          : null}

        <Source id="fields" type="geojson" data={fields} promoteId="field_id">
          <Layer
            id="fields-fill"
            type="fill"
            filter={filter}
            paint={{
              "fill-color": color,
              "fill-opacity": expr([
                "case",
                ["all", layer === "crop", ["boolean", ["get", "uncertain"], false]],
                0.42,
                0.88,
              ]),
            }}
          />
          <Layer
            id="fields-outline"
            type="line"
            filter={filter}
            paint={{
              "line-color": outline,
              "line-opacity": expr(["case", ["boolean", ["feature-state", "hover"], false], 1, showBoundaries ? 0.45 : 0]),
              "line-width": expr(["case", ["boolean", ["feature-state", "hover"], false], 1.6, 0.6]),
            }}
          />
          <Layer
            id="fields-uncertain"
            type="line"
            filter={["all", filter, ["==", ["get", "uncertain"], true]] as unknown as FilterSpecification}
            layout={{ visibility: layer === "crop" ? "visible" : "none" }}
            paint={{ "line-color": outline, "line-width": 1.2, "line-dasharray": [2, 2], "line-opacity": 0.85 }}
          />
          <Layer
            id="fields-glow"
            type="line"
            paint={{
              "line-color": "#34d399",
              "line-width": 12,
              "line-blur": 8,
              "line-opacity": expr(["case", ["boolean", ["feature-state", "selected"], false], 0.85, 0]),
            }}
          />
          <Layer
            id="fields-selected"
            type="line"
            paint={{
              "line-color": onDark ? "#ffffff" : "#14532d",
              "line-width": 2.4,
              "line-opacity": expr(["case", ["boolean", ["feature-state", "selected"], false], 1, 0]),
            }}
          />
        </Source>

        {canals && showCanal ? (
          <Source id="canals" type="geojson" data={canals}>
            <Layer id="canal-casing" type="line" paint={{ "line-color": onDark ? "#0f172a" : "#ffffff", "line-width": 5 }} layout={{ "line-cap": "round", "line-join": "round" }} />
            <Layer id="canal-line" type="line" paint={{ "line-color": "#0284c7", "line-width": 2.6 }} layout={{ "line-cap": "round", "line-join": "round" }} />
          </Source>
        ) : null}
      </MapGL>

      {/* hover tooltip */}
      <div
        ref={tooltipRef}
        role="status"
        className={`glass-panel pointer-events-none absolute top-0 left-0 z-10 px-2.5 py-1.5 text-xs ${hovered ? "block" : "hidden"}`}
      >
        {hovered ? (
          <>
            <p className="font-semibold">Field {hovered.field_id}</p>
            <p className="text-muted-foreground">{cropLabel(hovered, classes).label}</p>
            <p className="mt-0.5 flex items-center gap-1.5">
              <span className="size-2 rounded-full" style={{ backgroundColor: statusDef(statusById.get(hovered.field_id) ?? -1).color }} />
              {statusDef(statusById.get(hovered.field_id) ?? -1).name}
            </p>
          </>
        ) : null}
      </div>

      {/* zoom, north arrow, fit */}
      <div className="glass-panel absolute right-3 bottom-44 z-10 hidden flex-col overflow-hidden sm:flex" style={{ right: 12 + rightInset }}>
        <Tip label="Zoom in" side="left">
          <button type="button" aria-label="Zoom in" className="flex size-9 items-center justify-center hover:bg-accent" onClick={() => mapRef.current?.zoomIn()}>
            <Plus className="size-4" />
          </button>
        </Tip>
        <Tip label="Zoom out" side="left">
          <button type="button" aria-label="Zoom out" className="flex size-9 items-center justify-center border-t hover:bg-accent" onClick={() => mapRef.current?.zoomOut()}>
            <Minus className="size-4" />
          </button>
        </Tip>
        <Tip label="North arrow. Click to reset the map to north-up." side="left">
          <button type="button" aria-label="Reset north" className="flex size-9 items-center justify-center border-t hover:bg-accent" onClick={() => mapRef.current?.resetNorthPitch()}>
            <Compass ref={compassRef} className="size-4 text-primary" style={{ transform: "rotate(-45deg)" }} />
          </button>
        </Tip>
        <Tip label="Fit the whole command area" side="left">
          <button type="button" aria-label="Fit command area" className="flex size-9 items-center justify-center border-t hover:bg-accent" onClick={fitAll}>
            <Maximize className="size-4" />
          </button>
        </Tip>
      </div>

      {/* scale bar and coordinate readout */}
      <div className="pointer-events-none absolute bottom-1 left-3 z-10 flex items-end gap-3 text-[10px] font-medium text-foreground">
        <span className="flex flex-col items-start rounded-sm bg-glass px-1.5 pt-0.5 pb-1">
          <span ref={scaleLabelRef}>—</span>
          <span ref={scaleBarRef} className="block h-1.5 border-x-2 border-b-2 border-foreground" style={{ width: 80 }} />
        </span>
        <span ref={coordRef} className="hidden rounded-sm bg-glass px-1.5 py-0.5 whitespace-pre sm:block">
          Move the pointer for coordinates
        </span>
      </div>
    </div>
  );
}
