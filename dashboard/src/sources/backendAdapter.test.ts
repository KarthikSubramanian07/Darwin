import { describe, expect, it } from "vitest";
import { initialRunState, runReducer } from "../store/reducer";
import { adaptBackendEvent } from "./backendAdapter";

// What darwin/core/engine.py really sends; tests/test_event_payloads.py covers the other side.
const engineStart = {
  type: "run_started",
  ts: 1_800_000_000,
  payload: {
    run_id: "run-1337-1800000000-abc123",
    task: "coding_bench",
    total_cases: 16,
    generations: 6,
    population_size: 8,
    real_isolation: false,
  },
};

describe("backend adapter", () => {
  it("turns the engine's run_started into a live run the reducer accepts", () => {
    const event = adaptBackendEvent(engineStart)!;
    const s = runReducer(initialRunState, { kind: "event", event });
    expect(s.source).toBe("live");
    expect(s.summary).toMatchObject({ runId: engineStart.payload.run_id, industry: "coding_bench" });
    expect(s.models).toEqual([]);
  });

  it("still passes through a race-aware run_started", () => {
    const run = { runId: "r", industry: "Legal", source: "live" };
    const event = adaptBackendEvent({ type: "run_started", payload: { run, models: [{ id: "m" }] } });
    expect(event).toMatchObject({ type: "run_started", run, models: [{ id: "m" }] });
  });
});
