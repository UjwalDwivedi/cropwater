import type { ReactNode } from "react";
import { Clock, Droplets, Layers3, Sprout, Waves } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { Tip } from "@/components/common/InfoTip";
import { fmtNum, fmtPct, relDays } from "@/lib/format";
import type { ViewKpis } from "@/lib/derive";
import type { ClassDef, Meta } from "@/lib/types";

function Kpi({ icon, label, value, hint }: { icon: ReactNode; label: string; value: ReactNode; hint: string }) {
  return (
    <Tip label={hint} side="bottom">
      <div tabIndex={0} className="flex min-w-fit items-center gap-2.5 rounded-lg px-3 py-1.5">
        <span className="flex size-7 shrink-0 items-center justify-center rounded-md bg-primary-soft text-primary">{icon}</span>
        <span className="flex flex-col leading-tight">
          <span className="text-[11px] whitespace-nowrap text-muted-foreground">{label}</span>
          <span className="text-sm font-semibold whitespace-nowrap">{value}</span>
        </span>
      </div>
    </Tip>
  );
}

export function KpiStrip({ kpis, meta, classes, now }: { kpis: ViewKpis | undefined; meta: Meta | undefined; classes: ClassDef[]; now: number | undefined }) {
  const loading = <Skeleton className="h-4 w-14" />;
  const crop = classes.find((c) => c.id === kpis?.dominantCropId);
  return (
    <div data-tour="kpis" className="glass-panel scrollbar-thin flex min-w-0 items-center divide-x overflow-x-auto p-1" aria-label="Key figures for the fields in view">
      <Kpi icon={<Layers3 className="size-4" />} label="Fields in view" value={kpis ? fmtNum(kpis.fields) : loading} hint="Surveyed fields inside the current map view that match the filters." />
      <Kpi
        icon={<Sprout className="size-4" />}
        label="Dominant crop"
        value={
          kpis ? (
            <span className="flex items-center gap-1.5">
              {crop ? <span className="size-2.5 rounded-full border border-foreground/20" style={{ backgroundColor: crop.color }} /> : null}
              {crop?.name ?? "—"}
            </span>
          ) : (
            loading
          )
        }
        hint="Most common predicted crop among the fields in view."
      />
      <Kpi icon={<Droplets className="size-4" />} label="Need irrigation now" value={kpis?.shareIrrigateNow != null ? fmtPct(kpis.shareIrrigateNow) : loading} hint="Share of cropped fields in view flagged irrigate soon or irrigate urgently in the selected window." />
      <Kpi icon={<Waves className="size-4" />} label="Mean gross demand" value={kpis?.meanGrossMm != null ? `${fmtNum(kpis.meanGrossMm, 0)} mm` : loading} hint="Mean gross irrigation depth across fields with a simulated irrigation in the selected window." />
      <Kpi
        icon={<Clock className="size-4" />}
        label="Data freshness"
        value={meta && now ? `Updated ${relDays(meta.last_updated, now)}, next update ${relDays(meta.next_update, now)}` : loading}
        hint="The pipeline runs every 8 days, once a window is complete."
      />
    </div>
  );
}
