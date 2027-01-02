// Honest provenance badge. Cached/recorded runs are NEVER shown as live.

import type { JSX } from "react";
import type { RunSource } from "../types";

const META: Record<RunSource, { label: string; cls: string }> = {
  live: { label: "LIVE", cls: "badge-live" },
  sample: { label: "SAMPLE DATA", cls: "badge-mock" },
  recorded_demo: { label: "RECORDED DEMO", cls: "badge-recorded" },
  previously_computed: { label: "PREVIOUS RUN", cls: "badge-previous" },
  mock: { label: "MOCK DATA", cls: "badge-mock" },
};

export function SourceBadge({
  source,
  date,
}: {
  source: RunSource;
  date?: string;
}): JSX.Element {
  const m = META[source];
  return (
    <span className={`source-badge ${m.cls}`}>
      <span className="dot" aria-hidden="true" />
      {m.label}
      {date && source !== "sample" && source !== "mock" ? <span className="badge-date"> · {date}</span> : null}
    </span>
  );
}
