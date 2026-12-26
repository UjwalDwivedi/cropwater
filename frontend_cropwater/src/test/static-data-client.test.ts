import { afterEach, describe, expect, it, vi } from "vitest";
import { api, USING_STATIC_DEMO } from "@/lib/api";

afterEach(() => vi.unstubAllGlobals());

describe("static demo data client", () => {
  it("uses the bundled Rabi 2021–22 JSON paths without an API server", async () => {
    expect(USING_STATIC_DEMO).toBe(true);
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input);
      const payload = path.endsWith("meta.json")
        ? { season: { id: "rabi-2021-22", name: "Rabi 2021-22", validated: true }, seasons: [], windows: [], classes: [], stages: [], bounds: [0, 0, 1, 1], zones: [], model: { version: "test", trained_on: "test", metrics: {} }, last_updated: "2021-01-01", next_update: "2021-01-09" }
        : { field_ids: [7], stage: [1], stress_class: [0], stress: [0.2], status: [1], irrigation_gross_mm: [10], etc_mm: [20] };
      return new Response(JSON.stringify(payload), { status: 200, headers: { "Content-Type": "application/json" } });
    });
    vi.stubGlobal("fetch", fetchMock);

    const meta = await api.getMeta();
    const state = await api.getWindowState(3, "rabi-2021-22");

    expect(meta.season.id).toBe("rabi-2021-22");
    expect(state.field_ids).toEqual([7]);
    expect(fetchMock).toHaveBeenNthCalledWith(1, "/data/cropwater/rabi-2021-22/meta.json", expect.any(Object));
    expect(fetchMock).toHaveBeenNthCalledWith(2, "/data/cropwater/rabi-2021-22/windows/3.json", expect.any(Object));
  });
});
