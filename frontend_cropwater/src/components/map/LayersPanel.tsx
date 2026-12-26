import { useState } from "react";
import { FlaskConical, RotateCcw, Search, SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { InfoTip, Tip } from "@/components/common/InfoTip";
import { LAYERS, ZONES } from "@/lib/constants";
import { activeFilterCount, useUi } from "@/lib/store";
import type { ClassDef } from "@/lib/types";
import { cn } from "@/lib/utils";

function Chip({ active, onClick, children, color }: { active: boolean; onClick: () => void; children: React.ReactNode; color?: string }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition-colors",
        active ? "border-primary bg-primary-soft text-foreground" : "bg-card text-muted-foreground hover:text-foreground",
      )}
    >
      {color ? <span className="size-2 rounded-full border border-foreground/20" style={{ backgroundColor: color }} /> : null}
      {children}
    </button>
  );
}

function toggle<T>(list: T[], v: T) {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
}

function Row({ id, label, hint, checked, onChange }: { id: string; label: string; hint?: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="flex items-center gap-1.5">
        <Label htmlFor={id} className="text-xs font-medium">
          {label}
        </Label>
        {hint ? <InfoTip label={hint} name={`About ${label.toLowerCase()}`} /> : null}
      </span>
      <Switch id={id} checked={checked} onCheckedChange={onChange} />
    </div>
  );
}

export function LayersPanel({ classes, regions, fieldIds }: { classes: ClassDef[]; regions: string[]; fieldIds: Set<number> }) {
  const ui = useUi();
  const [query, setQuery] = useState("");
  const [notFound, setNotFound] = useState(false);
  const f = ui.filters;
  const count = activeFilterCount(f);
  const active = LAYERS.find((l) => l.id === ui.layer);

  return (
    <div className="flex flex-col gap-4 p-3.5">
      <div>
        <h2 className="mb-2 text-sm font-semibold">Layers</h2>
        <div role="radiogroup" aria-label="Map layer" className="grid grid-cols-2 gap-1 rounded-lg bg-muted p-1">
          {LAYERS.map((l) => (
            <button
              key={l.id}
              type="button"
              role="radio"
              aria-checked={ui.layer === l.id}
              onClick={() => ui.set({ layer: l.id })}
              className={cn(
                "flex items-center justify-center gap-1 rounded-md px-2 py-1.5 text-xs font-medium transition-colors",
                ui.layer === l.id ? "bg-card text-foreground shadow-soft" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {l.label}
              {l.id === "stress" ? <FlaskConical className="size-3 text-warning" aria-label="experimental" /> : null}
            </button>
          ))}
        </div>
        <p className="mt-2 text-[11px] leading-snug text-muted-foreground">{active?.hint}</p>
      </div>

      <div className="flex flex-col gap-2.5 border-t pt-3">
        <Row id="sw-boundaries" label="Field boundaries" checked={ui.showBoundaries} onChange={(v) => ui.set({ showBoundaries: v })} />
        <Row
          id="sw-canal"
          label="Canal and zone bands"
          hint="Canal lines from OpenStreetMap with near (0–1 km), mid (1–3 km) and far (3–5 km) distance bands."
          checked={ui.showCanal}
          onChange={(v) => ui.set({ showCanal: v })}
        />
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium">Basemap</span>
          <div role="radiogroup" aria-label="Basemap" className="flex rounded-md bg-muted p-0.5">
            {(["map", "satellite"] as const).map((b) => (
              <button
                key={b}
                type="button"
                role="radio"
                aria-checked={ui.basemap === b}
                onClick={() => ui.set({ basemap: b })}
                className={cn("rounded px-2.5 py-1 text-xs font-medium capitalize", ui.basemap === b ? "bg-card shadow-soft" : "text-muted-foreground")}
              >
                {b}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="flex flex-col gap-3 border-t pt-3">
        <div className="flex items-center justify-between">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold">
            <SlidersHorizontal className="size-3.5" /> Filters
            {count ? <span className="rounded-full bg-primary px-1.5 text-[10px] text-primary-foreground">{count}</span> : null}
          </h3>
          {count ? (
            <Button variant="ghost" size="xs" onClick={ui.resetFilters}>
              <RotateCcw /> Reset
            </Button>
          ) : null}
        </div>
        <fieldset>
          <legend className="mb-1.5 text-[11px] text-muted-foreground">Crop</legend>
          <div className="flex flex-wrap gap-1">
            {classes.map((c) => (
              <Chip key={c.id} color={c.color} active={f.crops.includes(c.id)} onClick={() => ui.setFilters({ crops: toggle(f.crops, c.id) })}>
                {c.name}
              </Chip>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="mb-1.5 text-[11px] text-muted-foreground">Region</legend>
          <div className="flex flex-wrap gap-1">
            {regions.map((r) => (
              <Chip key={r} active={f.regions.includes(r)} onClick={() => ui.setFilters({ regions: toggle(f.regions, r) })}>
                {r}
              </Chip>
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="mb-1.5 text-[11px] text-muted-foreground">Canal zone</legend>
          <div className="flex flex-wrap gap-1">
            {ZONES.map((z) => (
              <Chip key={z.id} color={z.color} active={f.zones.includes(z.id)} onClick={() => ui.setFilters({ zones: toggle(f.zones, z.id) })}>
                {z.name}
              </Chip>
            ))}
          </div>
        </fieldset>
        <div>
          <div className="mb-2 flex items-center justify-between text-[11px] text-muted-foreground">
            <span>Confidence at least</span>
            <span className="font-semibold text-foreground">{f.minConfidence.toFixed(2)}</span>
          </div>
          <Slider aria-label="Minimum confidence" min={0} max={0.95} step={0.05} value={[f.minConfidence]} onValueChange={(v) => ui.setFilters({ minConfidence: v[0] ?? 0 })} />
        </div>
        <Row
          id="sw-uncertain"
          label="Show uncertain fields"
          hint="Fields with confidence below 0.7. They are drawn faded with a dashed outline."
          checked={f.showUncertain}
          onChange={(v) => ui.setFilters({ showUncertain: v })}
        />
      </div>

      <form
        className="border-t pt-3"
        onSubmit={(e) => {
          e.preventDefault();
          const id = Number(query.trim());
          if (fieldIds.has(id)) {
            setNotFound(false);
            ui.set({ selectedField: id });
          } else setNotFound(true);
        }}
      >
        <Label htmlFor="find-field" className="mb-1.5 block text-xs font-medium">
          Find a field by ID
        </Label>
        <div className="flex gap-1.5">
          <Input id="find-field" inputMode="numeric" placeholder="e.g. 1042" value={query} onChange={(e) => setQuery(e.target.value)} className="h-8 text-xs" aria-invalid={notFound} />
          <Tip label="Open this field">
            <Button type="submit" size="icon-sm" variant="outline" aria-label="Find field">
              <Search />
            </Button>
          </Tip>
        </div>
        {notFound ? <p className="mt-1 text-[11px] text-destructive">No surveyed field has that ID.</p> : null}
      </form>
    </div>
  );
}
