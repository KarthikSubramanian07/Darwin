import { afterEach, describe, expect, it, vi } from "vitest";
import { mayHaveLiveServer } from "./wsUrl";

const on = (hostname: string, env: Record<string, string> = {}) => {
  vi.stubEnv("DEV", false);
  vi.stubEnv("VITE_WS_URL", "");
  vi.stubEnv("VITE_API_URL", "");
  for (const [k, v] of Object.entries(env)) vi.stubEnv(k, v);
  vi.stubGlobal("location", { hostname });
  return mayHaveLiveServer();
};

describe("mayHaveLiveServer", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("does not look for a server on the public site", () => {
    expect(on("trydarwin.pages.dev")).toBe(false);
  });

  it("looks for one locally or when a backend is configured", () => {
    expect(on("localhost")).toBe(true);
    expect(on("127.0.0.1")).toBe(true);
    expect(on("trydarwin.pages.dev", { VITE_API_URL: "https://api.example.com" })).toBe(true);
    expect(on("trydarwin.pages.dev", { VITE_WS_URL: "wss://example.com/ws" })).toBe(true);
  });
});
