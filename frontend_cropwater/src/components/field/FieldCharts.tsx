// The five time-series charts of a field. They share one x-axis (the season's windows),
// the growth-stage background bands and a cursor on the window selected on the map.
import { useMemo, type ReactElement, type ReactNode } from "react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { InfoTip } from "@/components/common/InfoTip";
import { DEPLETION_SOON, DEPLETION_URGENT, STRESS_BREAKS, STRESS_CLASSES, stageDef } from "@/lib/constants";
import { fmtWindow, fmtWindowShort } from "@/lib/format";
import type { ClassDef, FieldDetail, WindowDef } from "@/lib/types";

const MUTED = "var(--muted-foreground)";
const TICK = { fontSize: 10, fill: MUTED };

function runs<T>(values: T[]) {
  const out: { value: T; from: number; to: number }[] = [];
  values.forEach((v, i) => {
    const last = out[out.length - 1];
    if (last && last.value === v) last.to = i;
    else out.push({ value: v, from: i, to: i });
  });
  return out;
}

function Key({ color, children, shape = "line" }: { color: string; children: ReactNode; shape?: "line" | "dot" | "bar" | "band" }) {
  const cls = shape === "line" ? "h-0.5 w-3.5" : shape === "dot" ? "size-2 rounded-full" : shape === "bar" ? "h-2.5 w-1.5" : "h-2.5 w-3.5 rounded-xs opacity-70";
  return (
    <span className="flex items-center gap-1">
      <span aria-hidden="true" className={`inline-block ${cls}`} style={{ backgroundColor: color }} />
      {children}
    </span>
  );
}

function Frame({ title, hint, keys, children }: { title: string; hint: string; keys: ReactNode; children: ReactNode }) {
  return (
    <figure className="min-w-0" aria-label={title}>
      <figcaption className="mb-1 flex flex-wrap items-center gap-x-3 gap-y-0.5">
        <span className="flex items-center gap-1 text-xs font-semibold">
          {title} <InfoTip label={hint} name={`About ${title}`} />
        </span>
        <span className="flex flex-wrap items-center gap-x-2.5 text-[10px] text-muted-foreground">{keys}</span>
      </figcaption>
      {children}
    </figure>
  );
}

export function FieldCharts({
  detail,
  windows,
  window: cur,
  stages,
  onPick,
}: {
  detail: FieldDetail;
  windows: WindowDef[];
  window: number;
  stages: ClassDef[];
  onPick: (w: number) => void;
}) {
  const n = Math.min(windows.length, detail.ndvi_smooth.length);
  const rows = useMemo(
    () =>
      Array.from({ length: n }, (_, w) => {
        const stress = detail.stress[w];
        return {
          w,
          ndvi_obs: detail.ndvi_obs[w] ?? null,
          ndvi_smooth: detail.ndvi_smooth[w] ?? null,
          vv: detail.vv_db[w] ?? null,
          vh: detail.vh_db[w] ?? null,
          rain: detail.rain_mm[w] ?? 0,
          etc: detail.etc_mm[w] ?? 0,
          depletion: detail.depletion_ratio[w] ?? null,
          stress: stress != null && stress >= 0 ? stress : null,
        };
      }),
    [detail, n],
  );
  const stageRuns = useMemo(() => runs(detail.stage.slice(0, n)).filter((r) => r.value > 0), [detail, n]);
  const gapRuns = useMemo(() => runs(detail.optical_observed.slice(0, n)).filter((r) => !r.value), [detail, n]);
  const irrigations = rows.filter((r) => (detail.irrigation_net_mm[r.w] ?? 0) > 0 && r.depletion != null);
  const ticks = rows.map((r) => r.w).filter((w) => w % 4 === 0);
  const maxDepletion = Math.max(1.2, ...rows.map((r) => r.depletion ?? 0));

  const shared = (unit: string, digits: number, y: { domain?: [number, number]; ticks?: number[] } = {}): ReactElement[] => [
    <CartesianGrid key="grid" vertical={false} stroke="var(--border)" />,
    ...stageRuns.map((r) => (
      <ReferenceArea key={`stage-${r.from}`} x1={r.from - 0.5} x2={r.to + 0.5} fill={stageDef(r.value, stages).color} fillOpacity={0.3} stroke="none" ifOverflow="hidden" />
    )),
    <XAxis
      key="x"
      dataKey="w"
      type="number"
      domain={[-0.5, n - 0.5]}
      ticks={ticks}
      tick={TICK}
      tickLine={false}
      axisLine={{ stroke: "var(--border)" }}
      tickFormatter={(w: number) => fmtWindowShort(windows[w])}
      allowDecimals={false}
    />,
    <YAxis key="y" width={34} tick={TICK} tickLine={false} axisLine={false} {...(y.domain ? { domain: y.domain } : {})} {...(y.ticks ? { ticks: y.ticks } : {})} />,
    <Tooltip
      key="tip"
      isAnimationActive={false}
      cursor={{ stroke: MUTED, strokeWidth: 1 }}
      contentStyle={{ background: "var(--popover)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 11, padding: "6px 8px", color: "var(--popover-foreground)" }}
      itemStyle={{ color: "var(--popover-foreground)", padding: 0 }}
      labelFormatter={(w) => fmtWindow(windows[Number(w)])}
      formatter={(v) => (typeof v === "number" ? `${v.toFixed(digits)}${unit}` : String(v))}
    />,
    <ReferenceLine key="cursor" x={cur} stroke="var(--foreground)" strokeWidth={1.5} strokeDasharray="4 3" ifOverflow="hidden" />,
  ];

  const chart = (children: ReactNode, height = 128) => (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart
        data={rows}
        syncId="field-series"
        margin={{ top: 6, right: 10, bottom: 0, left: 0 }}
        onClick={(s) => {
          if (s?.activeLabel != null) onPick(Number(s.activeLabel));
        }}
        style={{ cursor: "pointer" }}
      >
        {children}
      </ComposedChart>
    </ResponsiveContainer>
  );

  const stageKeys = stages.filter((s) => s.id > 0).map((s) => (
    <Key key={s.id} color={s.color} shape="band">
      {s.name}
    </Key>
  ));

  return (
    <div className="flex flex-col gap-4">
      <p className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[10px] text-muted-foreground">
        <span className="font-medium text-foreground">Background:</span> {stageKeys}
        <span className="flex items-center gap-1">
          <span aria-hidden="true" className="inline-block h-3 border-l-2 border-dashed border-foreground" /> selected window
        </span>
      </p>

      <Frame
        title="NDVI"
        hint="Greenness of the field. Dots are cloud-free optical observations; the line is the smoothed curve. Hatched windows had no optical data and were filled from radar."
        keys={
          <>
            <Key color="var(--foreground)" shape="dot">Observed</Key>
            <Key color="var(--primary)">Smoothed</Key>
            <Key color={MUTED} shape="band">Radar-filled gap</Key>
          </>
        }
      >
        {chart(
          <>
            <defs>
              <pattern id="gap-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                <rect width="6" height="6" fill={MUTED} fillOpacity={0.1} />
                <line x1="0" y1="0" x2="0" y2="6" stroke={MUTED} strokeWidth="2" strokeOpacity={0.55} />
              </pattern>
            </defs>
            {shared("", 2, { domain: [0, 1], ticks: [0, 0.25, 0.5, 0.75, 1] })}
            {gapRuns.map((r) => (
              <ReferenceArea key={`gap-${r.from}`} x1={r.from - 0.5} x2={r.to + 0.5} fill="url(#gap-hatch)" stroke="none" ifOverflow="hidden" />
            ))}
            <Line name="Smoothed" dataKey="ndvi_smooth" stroke="var(--primary)" strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line name="Observed" dataKey="ndvi_obs" stroke="none" dot={{ r: 2.6, fill: "var(--foreground)", stroke: "var(--card)", strokeWidth: 1 }} activeDot={false} isAnimationActive={false} />
          </>,
          150,
        )}
      </Frame>

      <Frame
        title="Radar backscatter (dB)"
        hint="Sentinel-1 VV and VH backscatter. Radar sees through cloud and follows crop structure."
        keys={
          <>
            <Key color="var(--teal)">VV</Key>
            <Key color="var(--warning)">VH</Key>
          </>
        }
      >
        {chart(
          <>
            {shared(" dB", 1)}
            <Line name="VV" dataKey="vv" stroke="var(--teal)" strokeWidth={1.8} dot={false} isAnimationActive={false} />
            <Line name="VH" dataKey="vh" stroke="var(--warning)" strokeWidth={1.8} dot={false} isAnimationActive={false} />
          </>,
        )}
      </Frame>

      <Frame
        title="Rain and crop water use (mm per window)"
        hint="CHIRPS rainfall as bars and crop evapotranspiration (ETc) as a line, both in millimetres per 8-day window."
        keys={
          <>
            <Key color="#0284c7" shape="bar">Rain</Key>
            <Key color="var(--primary)">ETc</Key>
          </>
        }
      >
        {chart(
          <>
            {shared(" mm", 1)}
            <Bar name="Rain" dataKey="rain" fill="#0284c7" barSize={7} radius={[2, 2, 0, 0]} isAnimationActive={false} />
            <Line name="ETc" dataKey="etc" stroke="var(--primary)" strokeWidth={2} dot={false} isAnimationActive={false} />
          </>,
        )}
      </Frame>

      <Frame
        title="Soil-water depletion ratio"
        hint="Root-zone depletion as a share of the allowable limit. 0.6 raises irrigate soon, 1.0 raises irrigate urgently. Drops mark simulated irrigation events."
        keys={
          <>
            <Key color="var(--foreground)">Depletion</Key>
            <Key color="#fdae6b">0.6 soon</Key>
            <Key color="#de2d26">1.0 urgent</Key>
            <Key color="#0284c7" shape="dot">Simulated irrigation</Key>
          </>
        }
      >
        {chart(
          <>
            {shared("", 2, { domain: [0, Math.ceil(maxDepletion * 5) / 5] })}
            <ReferenceLine y={DEPLETION_SOON} stroke="#f08a24" strokeDasharray="5 3" label={{ value: "soon", position: "insideTopRight", fontSize: 10, fill: MUTED }} />
            <ReferenceLine y={DEPLETION_URGENT} stroke="#de2d26" strokeDasharray="5 3" label={{ value: "urgent", position: "insideTopRight", fontSize: 10, fill: MUTED }} />
            <Line name="Depletion" dataKey="depletion" stroke="var(--foreground)" strokeWidth={1.8} dot={false} isAnimationActive={false} />
            {irrigations.map((r) => (
              <ReferenceDot key={`irr-${r.w}`} x={r.w} y={r.depletion ?? 0} r={4} fill="#0284c7" stroke="var(--card)" strokeWidth={1.5} ifOverflow="extendDomain" />
            ))}
          </>,
        )}
      </Frame>

      <Frame
        title="Moisture stress index (experimental)"
        hint="Relative under-performance index from 0 to 1. Experimental: independent weather validation was weak."
        keys={STRESS_CLASSES.map((c) => (
          <Key key={c.id} color={c.color} shape="band">
            {c.name}
          </Key>
        ))}
      >
        {chart(
          <>
            <CartesianGrid vertical={false} stroke="var(--border)" />
            {STRESS_CLASSES.map((c, i) => (
              <ReferenceArea key={`sc-${c.id}`} y1={i === 0 ? 0 : (STRESS_BREAKS[i - 1] ?? 0)} y2={STRESS_BREAKS[i] ?? 1} fill={c.color} fillOpacity={0.45} stroke="none" />
            ))}
            {shared("", 2, { domain: [0, 1], ticks: [0, 0.25, 0.5, 0.75, 1] }).filter((el) => el.key !== "grid" && !String(el.key).startsWith("stage-"))}
            <Line name="Stress" dataKey="stress" stroke="var(--foreground)" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls={false} />
          </>,
        )}
      </Frame>
    </div>
  );
}
