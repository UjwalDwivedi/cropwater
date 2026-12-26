// Field detail: used inside the map drawer and on the /field/:id page.
import { useQuery } from "@tanstack/react-query";
import { CalendarCheck2, CalendarX2, Droplets, Sprout, Wheat } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { ClassPill, EmptyState, ErrorState, SectionCard, Swatch } from "@/components/common/States";
import { InfoTip, Tip } from "@/components/common/InfoTip";
import { useSeason } from "@/hooks/use-season";
import { LOW_RELIABILITY_TOOLTIP, stageDef, statusDef, zoneDef } from "@/lib/constants";
import { advisoryExplanation, cropLabel } from "@/lib/derive";
import { fmtHa, fmtNum, fmtPct, fmtVolume, fmtWindow, mmToM3 } from "@/lib/format";
import { fieldQuery } from "@/lib/queries";
import { useUi } from "@/lib/store";
import type { ClassDef, FieldDetail, WindowDef } from "@/lib/types";
import { cn } from "@/lib/utils";
import { FieldCharts } from "./FieldCharts";

const TRAINING_TIP = "This field was used to train the crop classifier, so its prediction is not an independent test of the model.";
const HELD_OUT_TIP = "This field was held out of training, so its prediction is an independent test of the model.";

function ConfidenceRing({ value }: { value: number }) {
  const r = 22;
  const c = 2 * Math.PI * r;
  return (
    <svg viewBox="0 0 56 56" className="size-16 shrink-0" role="img" aria-label={`Confidence ${Math.round(value * 100)}%`}>
      <circle cx="28" cy="28" r={r} fill="none" stroke="var(--muted)" strokeWidth="6" />
      <circle
        cx="28"
        cy="28"
        r={r}
        fill="none"
        stroke={value < 0.7 ? "var(--warning)" : "var(--primary)"}
        strokeWidth="6"
        strokeLinecap="round"
        strokeDasharray={`${c * value} ${c}`}
        transform="rotate(-90 28 28)"
      />
      <text x="28" y="32.5" textAnchor="middle" className="fill-foreground text-[13px] font-semibold">
        {Math.round(value * 100)}%
      </text>
    </svg>
  );
}

function Badge({ tone, children }: { tone: "warning" | "neutral" | "success"; children: React.ReactNode }) {
  return (
    <span
      tabIndex={0}
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap",
        tone === "warning" && "bg-warning-soft text-warning-foreground",
        tone === "neutral" && "bg-muted text-foreground",
        tone === "success" && "bg-success-soft text-foreground",
      )}
    >
      {children}
    </span>
  );
}

function CropCard({ d, classes }: { d: FieldDetail; classes: ClassDef[] }) {
  const label = cropLabel(d, classes);
  const max = Math.max(...d.probs, 0.01);
  return (
    <SectionCard title={<><Wheat className="size-4 text-primary" /> Crop</>}>
      <div className="flex items-center gap-3">
        <ConfidenceRing value={d.confidence} />
        <div className="min-w-0">
          <p className="text-[11px] text-muted-foreground">{label.uncertain ? "No firm label" : "Predicted crop"}</p>
          <p className={cn("font-semibold text-pretty", label.uncertain ? "text-sm" : "text-lg")}>{label.label}</p>
          <div className="mt-1 flex flex-wrap gap-1">
            {label.uncertain ? (
              <Tip label="Confidence is below 0.7, so the two most likely crops are shown in place of a single label.">
                <span><Badge tone="warning">Uncertain</Badge></span>
              </Tip>
            ) : null}
            {label.lowReliability ? (
              <Tip label={LOW_RELIABILITY_TOOLTIP}>
                <span><Badge tone="warning">Low-reliability class</Badge></span>
              </Tip>
            ) : null}
          </div>
        </div>
      </div>
      <ul className="mt-3 flex flex-col gap-1.5" aria-label="Probability of each crop class">
        {classes.map((c) => {
          const p = d.probs[c.id] ?? 0;
          return (
            <li key={c.id} className="grid grid-cols-[5.5rem_minmax(0,1fr)_2.5rem] items-center gap-2 text-xs">
              <span className="flex items-center gap-1.5 truncate">
                <Swatch color={c.color} /> {c.name}
              </span>
              <span className="h-2 overflow-hidden rounded-full bg-muted">
                <span className="block h-full rounded-full" style={{ width: `${(p / max) * 100}%`, backgroundColor: c.color }} />
              </span>
              <span className="text-right text-muted-foreground">{fmtPct(p)}</span>
            </li>
          );
        })}
      </ul>
    </SectionCard>
  );
}

function StageCard({ d, w, windows, stages }: { d: FieldDetail; w: number; windows: WindowDef[]; stages: ClassDef[] }) {
  const stage = stageDef(d.stage[w] ?? 0, stages);
  const n = Math.min(windows.length, d.stage.length);
  const marks: { label: string; at: number | null }[] = [
    { label: "Sowing", at: d.sow_window },
    { label: "Peak", at: d.peak_window },
    { label: "Harvest", at: d.harvest_window },
  ];
  return (
    <SectionCard
      title={<><Sprout className="size-4 text-primary" /> Growth stage</>}
      action={
        d.calendar_reliable ? (
          <Tip label="Sowing, peak and harvest were read from a clear NDVI curve.">
            <span><Badge tone="success"><CalendarCheck2 className="size-3" /> Calendar reliable</Badge></span>
          </Tip>
        ) : (
          <Tip label="The NDVI curve was too flat or noisy to date this crop with confidence. Treat the dates as approximate.">
            <span><Badge tone="warning"><CalendarX2 className="size-3" /> Calendar unreliable</Badge></span>
          </Tip>
        )
      }
    >
      <div className="flex items-center gap-2">
        <ClassPill color={stage.color}>{stage.name}</ClassPill>
        <span className="text-xs text-muted-foreground">in {fmtWindow(windows[w])}</span>
      </div>
      <div className="mt-3 flex h-3 gap-px overflow-hidden rounded-sm" role="img" aria-label="Growth stage in each window of the season">
        {Array.from({ length: n }, (_, i) => (
          <span key={i} className={cn("flex-1", i === w && "outline-2 -outline-offset-1 outline-foreground")} style={{ backgroundColor: stageDef(d.stage[i] ?? 0, stages).color }} />
        ))}
      </div>
      <div className="relative mt-1 h-3 text-[10px] text-muted-foreground" aria-hidden="true">
        {marks.map((m) =>
          m.at != null && n > 0 ? (
            <span key={m.label} className="absolute -translate-x-1/2 border-l border-foreground/60 pl-0.5 leading-none" style={{ left: `${((m.at + 0.5) / n) * 100}%` }}>
              {m.label[0]}
            </span>
          ) : null,
        )}
      </div>
      <dl className="mt-2 grid grid-cols-3 gap-2 text-xs">
        {marks.map((m) => (
          <div key={m.label}>
            <dt className="text-[11px] text-muted-foreground">{m.label}</dt>
            <dd className="font-medium">{m.at != null ? fmtWindow(windows[m.at], false) : "—"}</dd>
          </div>
        ))}
      </dl>
    </SectionCard>
  );
}

function AdvisoryCard({ d, w, windows }: { d: FieldDetail; w: number; windows: WindowDef[] }) {
  const status = d.status[w] ?? -1;
  const def = statusDef(status);
  const net = d.irrigation_net_mm[w] ?? 0;
  const gross = d.irrigation_gross_mm[w] ?? 0;
  return (
    <SectionCard
      title={<><Droplets className="size-4 text-primary" /> Irrigation advisory</>}
      action={<span className="text-[11px] text-muted-foreground">{fmtWindow(windows[w])}</span>}
    >
      <ClassPill color={def.color} className="px-3 py-1 text-sm">{def.name}</ClassPill>
      <dl className="mt-3 grid grid-cols-2 gap-3 text-xs">
        <div>
          <dt className="flex items-center gap-1 text-[11px] text-muted-foreground">
            Net irrigation <InfoTip label="Water the root zone needs in this window." name="About net irrigation" />
          </dt>
          <dd className="text-sm font-semibold">{fmtNum(net, 0)} mm</dd>
          <dd className="text-muted-foreground">{fmtVolume(mmToM3(net, d.area_m2))}</dd>
        </div>
        <div>
          <dt className="flex items-center gap-1 text-[11px] text-muted-foreground">
            Gross irrigation <InfoTip label="Net irrigation divided by the assumed field application efficiency: the water to release." name="About gross irrigation" />
          </dt>
          <dd className="text-sm font-semibold">{fmtNum(gross, 0)} mm</dd>
          <dd className="text-muted-foreground">{fmtVolume(mmToM3(gross, d.area_m2))}</dd>
        </div>
      </dl>
      <div className="mt-3 rounded-lg bg-muted p-3">
        <p className="text-[11px] font-semibold">Why this advice</p>
        <p className="mt-0.5 text-xs leading-relaxed text-pretty">
          {advisoryExplanation({
            status,
            depletionRatio: d.depletion_ratio[w] ?? 0,
            etcMm: d.etc_mm[w] ?? 0,
            effRainMm: d.eff_rain_mm[w] ?? 0,
          })}
        </p>
      </div>
    </SectionCard>
  );
}

export function FieldDetailView({ id, layout }: { id: number; layout: "drawer" | "page" }) {
  const { meta, seasonId, windows, window } = useSeason();
  const setUi = useUi((s) => s.set);
  const field = useQuery({ ...fieldQuery(seasonId ?? "", id), enabled: !!seasonId && Number.isFinite(id), retry: false });
  const classes = meta.data?.classes ?? [];
  const stages = meta.data?.stages ?? [];

  if (meta.isError) return <ErrorState error={meta.error} onRetry={() => void meta.refetch()} />;
  if (field.isError) {
    const missing = (field.error as { status?: number }).status === 404;
    return missing ? (
      <EmptyState title={`Field ${id} is not in this season`}>Check the ID, or pick a field on the map.</EmptyState>
    ) : (
      <ErrorState title="This field could not be loaded" error={field.error} onRetry={() => void field.refetch()} />
    );
  }
  if (!field.data || !meta.data) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true" aria-label="Loading field">
        <Skeleton className="h-14 w-full" />
        <Skeleton className="h-44 w-full" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  const d = field.data;
  const w = Math.max(0, Math.min(window, d.status.length - 1));
  const zone = zoneDef(d.zone);

  const header = (
    <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
      <div className="min-w-0">
        <h1 className={cn("font-semibold tracking-tight", layout === "page" ? "text-2xl" : "text-lg")}>Field {d.field_id}</h1>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted-foreground">
          <span>{fmtHa(d.area_m2)} ha</span>
          <span aria-hidden="true">·</span>
          <span>{d.region}</span>
          <span aria-hidden="true">·</span>
          <span className="flex items-center gap-1">
            <Swatch color={zone.color} className="size-2.5 rounded-full" /> {zone.name} zone {zone.range}
          </span>
        </p>
      </div>
      <Tip label={d.in_training ? TRAINING_TIP : HELD_OUT_TIP}>
        <span><Badge tone={d.in_training ? "neutral" : "success"}>{d.in_training ? "Training field" : "Held-out field"}</Badge></span>
      </Tip>
    </div>
  );

  const cards = (
    <>
      <CropCard d={d} classes={classes} />
      <StageCard d={d} w={w} windows={windows} stages={stages} />
      <AdvisoryCard d={d} w={w} windows={windows} />
    </>
  );
  const charts = (
    <SectionCard title="Season time series" action={<span className="text-[11px] text-muted-foreground">Click a chart to move the selected window</span>}>
      <FieldCharts detail={d} windows={windows} window={w} stages={stages} onPick={(next) => setUi({ window: next, playing: false })} />
    </SectionCard>
  );
  const footer = (
    <p className="text-[11px] leading-relaxed text-muted-foreground">Simulated schedule: guidance for planning, not a record of actual irrigation.</p>
  );

  if (layout === "page")
    return (
      <div className="flex flex-col gap-4">
        {header}
        <div className="grid gap-4 lg:grid-cols-[22rem_minmax(0,1fr)]">
          <div className="flex flex-col gap-4">{cards}</div>
          <div className="flex min-w-0 flex-col gap-4">{charts}</div>
        </div>
        {footer}
      </div>
    );
  return (
    <div className="flex flex-col gap-3">
      {header}
      {cards}
      {charts}
      {footer}
    </div>
  );
}
