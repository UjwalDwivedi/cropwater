import { BadgeCheck, Radio } from "lucide-react";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tip } from "@/components/common/InfoTip";
import { useSeason } from "@/hooks/use-season";
import { useUi } from "@/lib/store";
import type { Season } from "@/lib/types";
import { cn } from "@/lib/utils";

export const UNVALIDATED_TOOLTIP = "No ground truth exists for this season; accuracy is unverified";

export function SeasonBadge({ season, className }: { season: Season; className?: string }) {
  if (season.validated)
    return (
      <span className={cn("inline-flex items-center gap-1 rounded-full bg-success-soft px-2 py-0.5 text-[11px] font-semibold text-foreground", className)}>
        <BadgeCheck className="size-3 text-success" /> Validated
      </span>
    );
  return (
    <Tip label={UNVALIDATED_TOOLTIP}>
      <span
        tabIndex={0}
        className={cn("inline-flex items-center gap-1 rounded-full bg-warning-soft px-2 py-0.5 text-[11px] font-semibold text-warning-foreground", className)}
      >
        <Radio className="size-3" /> Live, not validated
      </span>
    </Tip>
  );
}

export function SeasonSelector({ className }: { className?: string }) {
  const { meta, season } = useSeason();
  const setUi = useUi((s) => s.set);
  const seasons = meta.data?.seasons.filter((s) => s.id === "rabi-2021-22") ?? [];
  return (
    <div data-tour="season" className={cn("flex items-center gap-2", className)}>
      <Select
        value={season?.id ?? ""}
        onValueChange={(id) => setUi({ season: id, window: undefined, selectedField: undefined, playing: false })}
        disabled={!seasons.length}
      >
        <SelectTrigger aria-label="Season" className="h-9 w-auto min-w-36 gap-2 border-0 bg-transparent font-semibold shadow-none">
          <SelectValue placeholder="Loading season" />
        </SelectTrigger>
        <SelectContent align="end">
          {seasons.map((s) => (
            <SelectItem key={s.id} value={s.id}>
              {s.name}
              <span className="ml-2 text-xs text-muted-foreground">{s.validated ? "validated" : "live, not validated"}</span>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {season ? <SeasonBadge season={season} className="mr-2" /> : null}
    </div>
  );
}
