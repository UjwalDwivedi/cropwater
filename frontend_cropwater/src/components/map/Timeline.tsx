import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Pause, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Tip } from "@/components/common/InfoTip";
import { fmtPct, fmtWindow, fmtWindowShort } from "@/lib/format";
import { windowStateQuery } from "@/lib/queries";
import { useUi } from "@/lib/store";
import type { WindowDef } from "@/lib/types";
import { cn } from "@/lib/utils";

const SPEEDS = [0.5, 1, 2, 4];
const BASE_MS = 1100;

function isTyping(el: EventTarget | null) {
  if (!(el instanceof HTMLElement)) return false;
  return el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName) || el.getAttribute("role") === "slider";
}

export function Timeline({ seasonId, windows, window: w, urgentShare }: { seasonId: string | undefined; windows: WindowDef[]; window: number; urgentShare: number[] | undefined }) {
  const playing = useUi((s) => s.playing);
  const speed = useUi((s) => s.speed);
  const setUi = useUi((s) => s.set);
  const qc = useQueryClient();
  const n = windows.length;
  const last = Math.max(0, n - 1);

  const step = (d: number) => setUi({ window: Math.min(last, Math.max(0, w + d)) });

  // Play loop: advance one window per tick and wrap at the end of the season.
  useEffect(() => {
    if (!playing || n < 2) return;
    const t = setInterval(() => {
      const s = useUi.getState();
      const cur = s.window ?? w;
      s.set({ window: cur >= last ? 0 : cur + 1 });
    }, BASE_MS / speed);
    return () => clearInterval(t);
    // w is only the fallback for an unset window
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, speed, n, last]);

  // Keep the next two windows warm so scrubbing and playback never wait on the network.
  useEffect(() => {
    if (!seasonId || n === 0) return;
    for (const d of [1, 2]) void qc.prefetchQuery(windowStateQuery(seasonId, (w + d) % n));
  }, [qc, seasonId, w, n]);

  // Left/right step windows and space plays, anywhere on the page except in form fields.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || isTyping(e.target)) return;
      const s = useUi.getState();
      const cur = s.window ?? w;
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        e.preventDefault();
        e.stopPropagation();
        s.set({ window: Math.min(last, Math.max(0, cur + (e.key === "ArrowLeft" ? -1 : 1))), playing: false });
      } else if (e.key === " " && !(e.target instanceof HTMLButtonElement) && !(e.target instanceof HTMLAnchorElement)) {
        e.preventDefault();
        s.set({ playing: !s.playing });
      }
    };
    globalThis.addEventListener("keydown", onKey, true);
    return () => globalThis.removeEventListener("keydown", onKey, true);
  }, [last, w]);

  const max = Math.max(0.01, ...(urgentShare ?? []));
  const label = fmtWindow(windows[w]);

  return (
    <div data-tour="timeline" className="glass-panel w-full px-3 pt-2.5 pb-2" role="group" aria-label="Season timeline">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <div className="flex items-center gap-1">
          <Tip label="Previous window (←)">
            <Button variant="ghost" size="icon-sm" aria-label="Previous window" onClick={() => step(-1)} disabled={w <= 0}>
              <ChevronLeft />
            </Button>
          </Tip>
          <Tip label={playing ? "Pause (Space)" : "Play through the season (Space)"}>
            <Button size="icon-sm" aria-label={playing ? "Pause" : "Play"} onClick={() => setUi({ playing: !playing })} disabled={n < 2}>
              {playing ? <Pause /> : <Play />}
            </Button>
          </Tip>
          <Tip label="Next window (→)">
            <Button variant="ghost" size="icon-sm" aria-label="Next window" onClick={() => step(1)} disabled={w >= last}>
              <ChevronRight />
            </Button>
          </Tip>
          <Select value={String(speed)} onValueChange={(v) => setUi({ speed: Number(v) })}>
            <SelectTrigger aria-label="Playback speed" className="ml-1 h-8 w-[68px] px-2 text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {SPEEDS.map((s) => (
                <SelectItem key={s} value={String(s)}>
                  {s}×
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <p className="min-w-0 text-sm font-semibold" aria-live="polite">
          {n ? label : "Loading windows"}
          <span className="ml-2 text-xs font-normal text-muted-foreground">{n ? `Window ${w + 1} of ${n}` : ""}</span>
        </p>
        <p className="ml-auto hidden text-[11px] text-muted-foreground lg:block">Bars: share of fields to irrigate urgently</p>
      </div>

      {/* sparkline: one bar per window, each labelled with its date range */}
      <div className="mt-2 px-2">
        <div className="flex h-7 items-end gap-px" aria-label="Share of fields flagged irrigate urgently, per window">
          {windows.map((win, i) => {
            const v = urgentShare?.[i] ?? 0;
            return (
              <Tip key={win.index} label={`${fmtWindow(win)} · ${urgentShare ? fmtPct(v) : "…"} irrigate urgently`}>
                <button
                  type="button"
                  tabIndex={-1}
                  aria-label={`Go to ${fmtWindow(win)}`}
                  onClick={() => setUi({ window: i, playing: false })}
                  className="group flex h-full min-w-0 flex-1 items-end"
                >
                  <span
                    className={cn("w-full rounded-t-[2px] transition-[height,background-color] duration-200", i === w ? "bg-destructive" : "bg-destructive/30 group-hover:bg-destructive/60")}
                    style={{ height: `${Math.max(6, (v / max) * 100)}%` }}
                  />
                </button>
              </Tip>
            );
          })}
        </div>
        <Slider
          aria-label="Window"
          aria-valuetext={`${label}, window ${w + 1} of ${n}`}
          className="mt-1.5"
          min={0}
          max={last}
          step={1}
          value={[w]}
          onValueChange={(v) => setUi({ window: v[0] ?? 0, playing: false })}
          disabled={n < 2}
        />
        <div className="mt-1 flex justify-between text-[10px] text-muted-foreground">
          {windows
            .filter((_, i) => i % Math.max(1, Math.ceil(n / 7)) === 0 || i === last)
            .map((win) => (
              <span key={win.index}>{fmtWindowShort(win)}</span>
            ))}
        </div>
      </div>
    </div>
  );
}
