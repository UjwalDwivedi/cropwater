import { FlaskConical } from "lucide-react";
import { Swatch } from "@/components/common/States";
import { InfoTip } from "@/components/common/InfoTip";
import { LAYERS, LOW_RELIABILITY_CLASS_IDS, LOW_RELIABILITY_TOOLTIP, STATUS_CLASSES, STATUS_NONE, STRESS_CLASSES, STRESS_NA, ZONES } from "@/lib/constants";
import { useUi } from "@/lib/store";
import type { ClassDef } from "@/lib/types";

export function Legend({ classes, stages }: { classes: ClassDef[]; stages: ClassDef[] }) {
  const layer = useUi((s) => s.layer);
  const showCanal = useUi((s) => s.showCanal);
  const def = LAYERS.find((l) => l.id === layer);
  const items: ClassDef[] =
    layer === "crop" ? classes : layer === "stage" ? stages : layer === "stress" ? [...STRESS_CLASSES, STRESS_NA] : [...STATUS_CLASSES, STATUS_NONE];
  return (
    <div className="glass-panel w-full p-3 text-xs" aria-label="Map legend">
      <p className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">
        {def?.label}
        {layer === "stress" ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-warning-soft px-1.5 py-0.5 text-[10px] font-semibold text-warning-foreground normal-case">
            <FlaskConical className="size-2.5" /> Experimental
          </span>
        ) : null}
      </p>
      <ul className="grid grid-cols-2 gap-x-3 gap-y-1.5">
        {items.map((c) => (
          <li key={c.id} className="flex items-center gap-1.5">
            <Swatch color={c.color} />
            <span className="truncate">{c.name}</span>
            {layer === "crop" && LOW_RELIABILITY_CLASS_IDS.includes(c.id) ? <InfoTip label={LOW_RELIABILITY_TOOLTIP} name={`${c.name}: low-reliability class`} /> : null}
          </li>
        ))}
        {layer === "crop" ? (
          <li className="col-span-2 flex items-center gap-1.5">
            <Swatch color="transparent" dashed />
            <span>Uncertain (confidence below 0.7)</span>
          </li>
        ) : null}
      </ul>
      {showCanal ? (
        <div className="mt-2.5 border-t pt-2">
          <p className="mb-1.5 flex items-center gap-1.5">
            <span className="inline-block h-0.5 w-4 rounded bg-[#0284c7]" /> Canal, with distance bands
            <InfoTip label="Bands are distances from OpenStreetMap canal lines, not an official command-area layer." name="About canal zones" />
          </p>
          <ul className="flex flex-wrap gap-x-3 gap-y-1">
            {ZONES.map((z) => (
              <li key={z.id} className="flex items-center gap-1">
                <Swatch color={z.color} className="size-2.5 rounded-full" /> {z.name} {z.range}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
