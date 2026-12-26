import { createFileRoute } from "@tanstack/react-router";
import { useCallback, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { X, ArrowUpRight } from "lucide-react";
import MapCanvas from "@/components/map/MapCanvas";
import { LayersPanel } from "@/components/map/LayersPanel";
import { Legend } from "@/components/map/Legend";
import { KpiStrip } from "@/components/map/KpiStrip";
import { Timeline } from "@/components/map/Timeline";
import { SeasonSelector } from "@/components/map/SeasonSelector";
import { FieldDetailView } from "@/components/field/FieldDetailView";
import { useSeason } from "@/hooks/use-season";
import { useTheme } from "@/hooks/use-theme";
import { fieldsQuery, canalsQuery, windowStateQuery, summaryQuery } from "@/lib/queries";
import { viewKpis } from "@/lib/derive";
import { useUi } from "@/lib/store";

export const Route = createFileRoute("/")({ component: Index });
function Index() {
  const { meta, seasonId, windows, window } = useSeason();
  const season = seasonId ?? "rabi-2021-22";
  const fields = useQuery(fieldsQuery(season));
  const canals = useQuery(canalsQuery());
  const state = useQuery(windowStateQuery(season, window));
  const summary = useQuery(summaryQuery(season, { window }));
  const dark = useTheme().theme === "dark";
  const selected = useUi((s) => s.selectedField);
  const setUi = useUi((s) => s.set);
  const [inView, setInView] = useState<Set<number>>(new Set());
  const onInView = useCallback((ids: Set<number>) => setInView(ids), []);
  const kpis = useMemo(() => fields.data ? viewKpis(inView.size ? inView : new Set(fields.data.features.map(f => f.properties.field_id)), fields.data, state.data) : undefined, [inView, fields.data, state.data]);
  if (fields.isError || state.isError || meta.isError) return <div className="p-8 text-sm">The static demo data could not load. Please refresh the app.</div>;
  return <div className="relative h-full min-h-[620px] overflow-hidden bg-muted/30">
    <div className="absolute inset-0">{fields.data && meta.data && <MapCanvas fields={fields.data} state={state.data} canals={canals.data} classes={meta.data.classes} stages={meta.data.stages} bounds={meta.data.bounds} dark={dark} rightInset={selected ? 390 : 0} onInView={onInView} />}</div>
    <div className="pointer-events-none absolute inset-x-3 top-3 z-10 flex flex-col gap-2 sm:inset-x-4 sm:top-4">
      <div className="pointer-events-auto flex flex-wrap items-start justify-between gap-2"><div className="max-w-full sm:max-w-[calc(100%-300px)]">{meta.data && <KpiStrip kpis={kpis} meta={meta.data} classes={meta.data.classes} now={Date.now()} />}</div><div className="glass-panel pointer-events-auto"><SeasonSelector /></div></div>
    </div>
    <div className="pointer-events-none absolute left-3 top-[100px] z-10 w-[min(300px,calc(100vw-24px))] sm:left-4 sm:top-[92px] max-h-[calc(100%-300px)]"><div className="pointer-events-auto glass-panel max-h-full overflow-y-auto overscroll-contain">{meta.data && fields.data && <LayersPanel classes={meta.data.classes} regions={[...new Set(fields.data.features.map(f=>f.properties.region))]} fieldIds={inView} />}</div></div>
    <div className="pointer-events-none absolute bottom-[96px] left-3 z-[9] w-[min(360px,calc(100vw-24px))] sm:bottom-[104px] sm:left-4"><div className="pointer-events-auto glass-panel">{meta.data && <Legend classes={meta.data.classes} stages={meta.data.stages} />}</div></div>
    <div className="pointer-events-none absolute bottom-3 left-3 right-3 z-10 sm:bottom-4 sm:left-4 sm:right-4"><div className="pointer-events-auto mx-auto max-w-5xl">{meta.data && <Timeline seasonId={seasonId} windows={windows} window={window} urgentShare={summary.data?.urgent_share_series} />}</div></div>
    {selected != null && <aside className="absolute inset-y-0 right-0 z-20 w-full overflow-y-auto border-l bg-background shadow-2xl sm:w-[390px]"><div className="sticky top-0 z-10 flex items-center justify-between border-b bg-background/95 px-4 py-3 backdrop-blur"><div><p className="text-xs text-muted-foreground">Selected field</p><p className="font-semibold">Field {selected}</p></div><div className="flex gap-1"><a href={`/field/${selected}`} className="inline-flex size-8 items-center justify-center rounded-md hover:bg-muted" aria-label="Open full field page"><ArrowUpRight className="size-4"/></a><button onClick={()=>setUi({selectedField:undefined})} className="inline-flex size-8 items-center justify-center rounded-md hover:bg-muted" aria-label="Close field drawer"><X className="size-4"/></button></div></div><FieldDetailView id={selected} layout="drawer"/></aside>}
  </div>;
}
