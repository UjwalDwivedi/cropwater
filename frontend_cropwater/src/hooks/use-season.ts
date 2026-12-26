import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { metaQuery } from "@/lib/queries";
import { defaultWindow, useUi } from "@/lib/store";

/** Resolves the active season, its windows and the selected window (clamped to what exists). */
export function useSeason() {
  const seasonPref = useUi((s) => s.season);
  const windowPref = useUi((s) => s.window);
  const meta = useQuery({ ...metaQuery(seasonPref), placeholderData: keepPreviousData });
  const windows = meta.data?.windows ?? [];
  const last = Math.max(0, windows.length - 1);
  const window = Math.min(last, Math.max(0, windowPref ?? defaultWindow(windows.length)));
  return {
    meta,
    seasonId: meta.data?.season.id,
    season: meta.data?.season,
    windows,
    window,
    windowDef: windows[window],
  };
}
