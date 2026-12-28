import { describe, expect, it, vi } from "vitest";
import { createSpeechRetrievalClient, SpeechRetrievalApiError } from "./client.js";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "X-Request-ID": "request-1" },
  });
}

describe("createSpeechRetrievalClient", () => {
  it("uses the supplied base URL and fetch implementation for read routes", async () => {
    const fetchImplementation = vi.fn(() => Promise.resolve(json({ results: [] })));
    const client = createSpeechRetrievalClient({
      baseUrl: "https://speech.test/api/v1/",
      fetch: fetchImplementation,
      operatorToken: "secret",
    });
    await client.search({ query: "la verdad", language: "es", matchMode: "lemma", order: "random", seed: 7, limit: 4 });
    const [url, init] = fetchImplementation.mock.calls[0];
    expect(url).toBe("https://speech.test/api/v1/search?q=la+verdad&language=es&match_mode=lemma&order=random&limit=4&seed=7");
    expect(new Headers(init.headers).has("Authorization")).toBe(false);
  });

  it("sends a preferred variety only when one is given", async () => {
    const fetchImplementation = vi.fn((_url: string) => Promise.resolve(json({ results: [] })));
    const client = createSpeechRetrievalClient({ baseUrl: "https://speech.test/api/v1", fetch: fetchImplementation as typeof fetch });
    await client.search({ query: "coche", language: "es" });
    await client.search({ query: "coche", language: "es", variety: "es-MX", varietyMode: "only" });
    const urls = fetchImplementation.mock.calls.map(([url]) => String(url));
    expect(urls[0]).not.toContain("variety");
    expect(urls[1]).toContain("variety=es-MX&variety_mode=only");
  });

  it("asks for a saved clip by its place in the video", async () => {
    const fetchImplementation = vi.fn((_url: string) => Promise.resolve(json({ segment_id: "cut_1" })));
    const client = createSpeechRetrievalClient({ baseUrl: "/api/v1", fetch: fetchImplementation as typeof fetch });
    await client.clipAt({ videoUrl: "https://youtube.test/watch?v=a&b", start: 15, end: 20, text: "¿Qué tal?" });
    const url = new URL(String(fetchImplementation.mock.calls[0][0]), "https://host.test");
    expect(url.pathname).toBe("/api/v1/clips");
    expect(Object.fromEntries(url.searchParams)).toEqual({
      video_url: "https://youtube.test/watch?v=a&b", start: "15", end: "20", text: "¿Qué tal?",
    });
  });

  it("sends the operator token only on management mutations", async () => {
    const fetchImplementation = vi.fn(() => Promise.resolve(json({ id: "channel" })));
    const client = createSpeechRetrievalClient({ baseUrl: "/api/v1", fetch: fetchImplementation, operatorToken: "secret" });
    await client.channels();
    await client.setChannelEnabled("pt-BR", "channel/id", true);
    expect(new Headers(fetchImplementation.mock.calls[0][1].headers).has("Authorization")).toBe(false);
    expect(new Headers(fetchImplementation.mock.calls[1][1].headers).get("Authorization")).toBe("Bearer secret");
    expect(fetchImplementation.mock.calls[1][0]).toBe("/api/v1/channels/pt-BR/channel%2Fid/enable");
    await client.removeChannel("pt-BR", "channel/id");
    const [url, init] = fetchImplementation.mock.calls[2];
    expect([url, init.method]).toEqual(["/api/v1/channels/pt-BR/channel%2Fid", "DELETE"]);
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer secret");
  });

  it("throws a typed service error", async () => {
    const fetchImplementation = vi.fn(() => Promise.resolve(json({
      error: { code: "unsupported_analysis", message: "No local model", details: { language: "ja" } },
      request_id: "request-1",
    }, 400)));
    const client = createSpeechRetrievalClient({ baseUrl: "/api/v1", fetch: fetchImplementation });
    await expect(client.status()).rejects.toMatchObject<Partial<SpeechRetrievalApiError>>({
      name: "SpeechRetrievalApiError",
      message: "No local model",
      status: 400,
      code: "unsupported_analysis",
      requestId: "request-1",
    });
  });

  it("starts and inspects translation jobs and cache-warming batches", async () => {
    const fetchImplementation = vi.fn(() => Promise.resolve(json({ status: "queued" })));
    const client = createSpeechRetrievalClient({ baseUrl: "/api/v1", fetch: fetchImplementation });
    await client.requestTranslation("segment/1", { targetLanguage: "ru", retryFailed: true });
    await client.translation("job/1");
    await client.cancelTranslation("job/1");
    await client.createTranslationBatch({ segmentIds: ["one", "two"], targetLanguage: "en", retryFailed: true });
    expect(fetchImplementation.mock.calls.map(([url, init]) => [url, init.method])).toEqual([
      ["/api/v1/clips/segment%2F1/translations", "POST"],
      ["/api/v1/translations/job%2F1", undefined],
      ["/api/v1/translations/job%2F1", "DELETE"],
      ["/api/v1/translation-batches", "POST"],
    ]);
    expect(JSON.parse(String(fetchImplementation.mock.calls[0][1].body))).toEqual({
      target_language: "ru", retry_failed: true,
    });
    expect(JSON.parse(String(fetchImplementation.mock.calls[3][1].body))).toEqual({
      segment_ids: ["one", "two"], target_language: "en", retry_failed: true,
    });
  });
});
