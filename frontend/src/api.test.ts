import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { capturePreview, command, noteState, openSession, resetCommandClient } from "./api";

type CommandBody = { id: string; name: string; payload: Record<string, unknown>; revision?: number };

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("command revision tracking", () => {
  let revision = 0;
  let inflight = 0;
  let maxInflight = 0;
  const seen: CommandBody[] = [];

  beforeEach(() => {
    resetCommandClient();
    revision = 0;
    inflight = 0;
    maxInflight = 0;
    seen.length = 0;
    noteState({ revision: 0 });

    vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/session") {
        return jsonResponse({ csrf: "csrf", console_marker: "Framepilot", state: { revision: 0 } });
      }
      if (url === "/api/state") {
        return jsonResponse({ revision });
      }
      if (url === "/api/preview") {
        inflight += 1;
        maxInflight = Math.max(maxInflight, inflight);
        await new Promise((resolve) => setTimeout(resolve, 20));
        inflight -= 1;
        return new Response(new Blob(["png"], { type: "image/png" }), { status: 200, headers: { "Content-Type": "image/png" } });
      }
      if (url === "/api/commands") {
        inflight += 1;
        maxInflight = Math.max(maxInflight, inflight);
        const body = JSON.parse(String(init?.body || "{}")) as CommandBody;
        seen.push(body);
        await new Promise((resolve) => setTimeout(resolve, 20));
        try {
          if (body.revision !== revision) {
            return jsonResponse({ detail: "Stale state revision" }, 400);
          }
          revision += 1;
          return jsonResponse({ revision, draft: body.payload, preferences: body.payload });
        } finally {
          inflight -= 1;
        }
      }
      return jsonResponse({ detail: "not found" }, 404);
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    resetCommandClient();
  });

  it("opens a session and records the starting revision", async () => {
    const session = await openSession();
    expect(session.state.revision).toBe(0);
  });

  it("serializes overlapping commands so a second Fast mode toggle is not stale", async () => {
    const first = command("save_preferences", { fast_mode: true });
    const second = command("save_preferences", { fast_mode: false });
    await expect(Promise.all([first, second])).resolves.toEqual([
      expect.objectContaining({ revision: 1 }),
      expect.objectContaining({ revision: 2 }),
    ]);
    expect(seen.map((item) => item.revision)).toEqual([0, 1]);
    expect(maxInflight).toBe(1);
  });

  it("queues preview with commands so Start cannot overtake an in-flight capture", async () => {
    const preview = capturePreview();
    const start = command("start", { controller_id: "tab" });
    await expect(preview).resolves.toBeInstanceOf(Blob);
    await expect(start).resolves.toEqual(expect.objectContaining({ revision: 1 }));
    expect(maxInflight).toBe(1);
  });
});
