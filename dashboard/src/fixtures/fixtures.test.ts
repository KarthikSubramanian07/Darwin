import { describe, expect, it } from "vitest";
import { buildExport } from "../lib/routing";
import { getRunForIndustry, RUN_LIBRARY } from ".";

// Everything in the fixtures is made up, so nothing in it may read as evidence.
const docs = [
  ...RUN_LIBRARY,
  ...["Legal services", "Customer support", "Finance"].map((i) => getRunForIndustry(i, "sample")),
];

describe("bundled sample runs", () => {
  it.each(docs.map((d) => [d.summary.industry, d] as const))("%s is labelled as sample data", (_, doc) => {
    expect(doc.summary.source).toBe("sample");
    const started = doc.events.find((e) => e.type === "run_started")!;
    expect(started.run.source).toBe("sample"); // the badge during a replay comes from here
  });

  it.each(docs.map((d) => [d.summary.industry, d] as const))("%s claims no evidence", (_, doc) => {
    expect(doc.results.every((r) => r.braintrustUrl === null)).toBe(true);
    const exported = JSON.stringify(buildExport(doc.routingCard, doc.summary));
    expect(exported).not.toMatch(/"execution_verified":true|braintrust\.dev/);
    expect(doc.routingCard.entries.map((e) => e.rationale).join()).not.toMatch(/real eval|verified/);
  });
});
