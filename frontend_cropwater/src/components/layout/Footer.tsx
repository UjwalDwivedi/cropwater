import { FlaskConical } from "lucide-react";

const ATTRIBUTION =
  "Contains modified Copernicus Sentinel data · CHIRPS (Climate Hazards Center, UCSB) · ERA5-Land (Copernicus Climate Change Service) · © OpenStreetMap contributors · Imagery © Esri";
const NOTICE = "Research prototype, not for insurance or compliance decisions";

export function Footer({ compact = false }: { compact?: boolean }) {
  if (compact) {
    return (
      <footer className="flex h-7 shrink-0 items-center gap-3 border-t bg-card px-3 text-[11px] text-muted-foreground">
        <span className="flex shrink-0 items-center gap-1 font-medium text-warning-foreground">
          <FlaskConical className="size-3" /> {NOTICE}
        </span>
        <span className="hidden min-w-0 truncate md:block" title={ATTRIBUTION}>
          {ATTRIBUTION}
        </span>
      </footer>
    );
  }
  return (
    <footer className="mt-12 border-t bg-card">
      <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-6 text-xs text-muted-foreground sm:px-6">
        <p className="flex items-center gap-1.5 font-medium text-warning-foreground">
          <FlaskConical className="size-3.5 shrink-0" /> {NOTICE}.
        </p>
        <p className="leading-relaxed">{ATTRIBUTION}.</p>
        <p>CropWater · Crop, stress and irrigation intelligence from space</p>
      </div>
    </footer>
  );
}
