import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tip } from "@/components/common/InfoTip";
import { useSeason } from "@/hooks/use-season";
import { fmtWindow } from "@/lib/format";
import { useUi } from "@/lib/store";

/** Compact 8-day window selector for pages without the map timeline. */
export function WindowPicker() {
  const { windows, window: w } = useSeason();
  const setUi = useUi((s) => s.set);
  const last = Math.max(0, windows.length - 1);
  return (
    <div className="flex items-center gap-1" role="group" aria-label="Selected window">
      <Tip label="Previous window">
        <Button variant="outline" size="icon-sm" aria-label="Previous window" disabled={w <= 0} onClick={() => setUi({ window: w - 1 })}>
          <ChevronLeft />
        </Button>
      </Tip>
      <Select value={windows.length ? String(w) : ""} onValueChange={(v) => setUi({ window: Number(v) })} disabled={!windows.length}>
        <SelectTrigger aria-label="Window" className="h-8 w-48 text-xs font-medium">
          <SelectValue placeholder="Loading windows" />
        </SelectTrigger>
        <SelectContent>
          {windows.map((win, i) => (
            <SelectItem key={win.index} value={String(i)}>
              {fmtWindow(win)}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Tip label="Next window">
        <Button variant="outline" size="icon-sm" aria-label="Next window" disabled={w >= last} onClick={() => setUi({ window: w + 1 })}>
          <ChevronRight />
        </Button>
      </Tip>
    </div>
  );
}
