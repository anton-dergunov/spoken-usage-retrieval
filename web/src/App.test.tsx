import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import App, { PLAYBACK_RATE_STORAGE_KEY, storedPlaybackRate, storePlaybackRate } from "./App";

const suggestionResponse = {
  source_language: "es",
  suggestions: [{ source_language: "es", text: "la verdad", normalized: "la verdad", size: 2, occurrences: 4, videos: 2 }]
};
const statusResponse = {
  ready: true, error: null, package_version: "0.1.0", database_schema_version: 1,
  built_at: "2026-09-04T00:00:00Z", max_ngram: 5, analyzer_selection: "auto",
  analyzer_id: "unicode-script-v2",
  configured_languages: ["es"], enabled_languages: ["es"], indexed_languages: ["es"],
  languages: [{ source_language: "es", configured: true, enabled: true, indexed: true,
    configured_channels: 24, enabled_channels: 4, videos: 10, channels: { one: 10 }, segments: 321, occurrences: 4000,
    caption_kinds: { manual: 2, automatic: 8 }, analyzer_id: "unicode-script-v2" }],
  videos: 10, segments: 321, occurrences: 4000, caption_kinds: { manual: 2, automatic: 8 },
  channel_mutations_enabled: false,
};
const searchResponse = {
  query: "la verdad", normalized_query: "la verdad", source_language: "es",
  total_occurrences: 2, returned: 2,
  match_mode: "auto", order: "ranked", seed: null, morphology_available: true, morphology_unavailable_reason: null,
  totals_by_mode: { exact: 1, lemma: 2, auto: 2 }, query_analyses: [],
  results: [
    {
      match_type: "exact",
      rank: 1, score: .93,
      occurrence_id: "one", segment_id: "segment-one", source_language: "es",
      sentence: "La verdad es una buena idea.",
      match: { text: "La verdad", char_start: 0, char_end: 9, accent_exact: true },
      sentence_start: 1, sentence_end: 3, clip_start: .65, clip_end: 3.65,
      segments: [{ text: "La verdad es una buena idea.", start: 1, end: 3, char_start: 0, char_end: 29 }],
      boundary: { reason: "punctuation", confidence: 1 }, quality_score: .93,
      video: { video_key: "video-one", provider: "youtube", id: "one", url: "https://youtube.test/one", title: "One",
        channel_id: "c1", channel: "Easy Spanish", source_language: "es", varieties: ["Mexico"], speech_style: ["conversation"],
        duration: 100, thumbnail: null, track_id: "track-one", caption_kind: "manual", caption_language: "es" }
    },
    {
      match_type: "lemma",
      rank: 2, score: .87,
      occurrence_id: "two", segment_id: "segment-two", source_language: "es",
      sentence: "Esa es, la verdad, otra historia.",
      match: { text: "la verdad", char_start: 8, char_end: 17, accent_exact: true },
      sentence_start: 5, sentence_end: 8, clip_start: 4.65, clip_end: 8.65,
      segments: [{ text: "Esa es, la verdad, otra historia.", start: 5, end: 8, char_start: 0, char_end: 33 }],
      boundary: { reason: "punctuation", confidence: 1 }, quality_score: .87,
      video: { video_key: "video-two", provider: "youtube", id: "two", url: "https://youtube.test/two", title: "Two",
        channel_id: "c2", channel: "LUZU TV", source_language: "es", varieties: ["Argentina"], speech_style: ["conversation"],
        duration: 100, thumbnail: null, track_id: "track-two", caption_kind: "automatic", caption_language: "es-orig" }
    }
  ]
};

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

it("validates and safely persists the host-owned playback preference", () => {
  localStorage.setItem(PLAYBACK_RATE_STORAGE_KEY, "0.75");
  expect(storedPlaybackRate()).toBe(0.75);
  localStorage.setItem(PLAYBACK_RATE_STORAGE_KEY, "0.9");
  expect(storedPlaybackRate()).toBe(1);

  const getItem = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocked"); });
  expect(storedPlaybackRate()).toBe(1);
  getItem.mockRestore();
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
  expect(() => storePlaybackRate(1.5)).not.toThrow();
});

it("keeps the stored playback preference when another result opens", async () => {
  localStorage.setItem(PLAYBACK_RATE_STORAGE_KEY, "0.75");
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    const body = url.includes("suggestions") ? suggestionResponse : url.includes("status") ? statusResponse : searchResponse;
    return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }));
  }));
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "la verdad" }));
  expect(await screen.findByLabelText("Playback speed")).toHaveValue("0.75");

  fireEvent.click(screen.getByRole("button", { name: /Esa es, la verdad/ }));

  expect(await screen.findByLabelText("Playback speed")).toHaveValue("0.75");
  expect(localStorage.getItem(PLAYBACK_RATE_STORAGE_KEY)).toBe("0.75");
});

it("offers corpus suggestions and loads diverse results", async () => {
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    const body = url.includes("suggestions") ? suggestionResponse : url.includes("status") ? statusResponse : searchResponse;
    return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }));
  }));
  render(<App />);
  expect(await screen.findByText("10 videos")).toBeInTheDocument();
  fireEvent.click(await screen.findByRole("button", { name: "la verdad" }));
  expect(await screen.findByText("Results for “la verdad”")).toBeInTheDocument();
  expect(screen.getByText("Easy Spanish", { selector: ".result-meta span" })).toBeInTheDocument();
  expect(screen.getByText("LUZU TV", { selector: ".result-meta span" })).toBeInTheDocument();
  expect(screen.getAllByText("La verdad").length).toBeGreaterThan(0);
  expect(vi.mocked(fetch).mock.calls.some(([input]) => String(input).includes("language=es"))).toBe(true);
});

it("requests the runtime-configured target language when a clip opens", async () => {
  const translatedStatus = {
    ...statusResponse,
    translation: {
      provider_available: true,
      provider: "gemini",
      model: "gemini-3.1-flash-lite",
      target_languages: ["en", "ru"],
      default_target_language: "en",
      cache: { completed_entries: 0, invalid_entries: 0, hits: 0, misses: 0, active_jobs: 0, database_bytes: 0, concurrency: 4 },
    },
  };
  const job = {
    job_id: "job-one", segment_id: "segment-one", target_language: "en", status: "complete",
    cache_hit: false, error: null, created_at: "now", updated_at: "now",
    result: {
      source_language: "es", target_language: "en", source_text_hash: "hash",
      target_text: "The truth is a good idea.", alignment_groups: [], provenance: "llm",
      provider: "gemini", model: "gemini-3.1-flash-lite", prompt_version: "v1", schema_version: 1,
      authored_track_language: null, authored_track_id: null, warnings: [], latency_ms: 10, usage: null,
    },
  };
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    const body = url.includes("status") ? translatedStatus
      : url.includes("suggestions") ? suggestionResponse
      : url.includes("translations") ? job
      : searchResponse;
    return Promise.resolve(new Response(JSON.stringify(body), { status: url.includes("translations") ? 202 : 200 }));
  }));
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "la verdad" }));
  expect(await screen.findByText("The truth is a good idea.")).toBeInTheDocument();
  expect(screen.getByLabelText("Translation")).toHaveValue("en");
  expect(vi.mocked(fetch).mock.calls.some(([input]) => String(input).includes("/translations"))).toBe(true);
});

it("cancels obsolete translation polling and suppresses a stale language result", async () => {
  const translatedStatus = {
    ...statusResponse,
    translation: {
      provider_available: true,
      provider: "gemini",
      model: "gemini-3.1-flash-lite",
      target_languages: ["en", "ru"],
      default_target_language: "en",
      cache: { completed_entries: 0, failed_entries: 0, invalid_entries: 0, hits: 0, misses: 0, active_jobs: 0, database_bytes: 0, concurrency: 4 },
    },
  };
  let englishSignal: AbortSignal | undefined;
  let finishEnglish: ((response: Response) => void) | undefined;
  const completedJob = (targetLanguage: string, targetText: string) => ({
    job_id: `job-${targetLanguage}`, segment_id: "segment-one", target_language: targetLanguage,
    status: "complete", cache_hit: false, error: null, created_at: "now", updated_at: "now",
    result: {
      source_language: "es", target_language: targetLanguage, source_text_hash: "hash",
      target_text: targetText, alignment_groups: [], provenance: "llm", provider: "gemini",
      model: "gemini-3.1-flash-lite", prompt_version: "v3", schema_version: 1,
      authored_track_language: null, authored_track_id: null, warnings: [], latency_ms: 10,
      usage: null, provider_metadata: null,
    },
  });
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.includes("status")) return Promise.resolve(new Response(JSON.stringify(translatedStatus), { status: 200 }));
    if (url.includes("suggestions")) return Promise.resolve(new Response(JSON.stringify(suggestionResponse), { status: 200 }));
    if (!url.includes("translations")) return Promise.resolve(new Response(JSON.stringify(searchResponse), { status: 200 }));
    const targetLanguage = JSON.parse(String(init?.body)).target_language;
    if (targetLanguage === "en") {
      englishSignal = init?.signal ?? undefined;
      return new Promise<Response>((resolve) => { finishEnglish = resolve; });
    }
    return Promise.resolve(new Response(JSON.stringify(completedJob("ru", "Правда — хорошая идея.")), { status: 202 }));
  }));

  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "la verdad" }));
  await waitFor(() => expect(englishSignal).toBeDefined());
  fireEvent.change(screen.getByLabelText("Translation"), { target: { value: "ru" } });
  expect(englishSignal?.aborted).toBe(true);
  expect(await screen.findByText("Правда — хорошая идея.")).toBeInTheDocument();
  finishEnglish?.(new Response(JSON.stringify(completedJob("en", "Stale English result")), { status: 202 }));
  await waitFor(() => expect(screen.queryByText("Stale English result")).not.toBeInTheDocument());
});

it("sends retry_failed only after the learner explicitly retries", async () => {
  const translatedStatus = {
    ...statusResponse,
    translation: {
      provider_available: true, provider: "gemini", model: "gemini-3.1-flash-lite",
      target_languages: ["en", "ru"], default_target_language: "en", cache: {},
    },
  };
  const requestBodies: Array<Record<string, unknown>> = [];
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.includes("status")) return Promise.resolve(new Response(JSON.stringify(translatedStatus)));
    if (url.includes("suggestions")) return Promise.resolve(new Response(JSON.stringify(suggestionResponse)));
    if (!url.includes("translations")) return Promise.resolve(new Response(JSON.stringify(searchResponse)));
    if (init?.method === "DELETE") return Promise.resolve(new Response(JSON.stringify({ status: "cancelled" })));
    const body = JSON.parse(String(init?.body));
    requestBodies.push(body);
    const retried = body.retry_failed === true;
    return Promise.resolve(new Response(JSON.stringify({
      job_id: retried ? "job-retry" : "job-first", segment_id: "segment-one",
      target_language: "en", status: retried ? "complete" : "failed", cache_hit: !retried,
      error: retried ? null : { code: "invalid_output", message: "Translation could not be generated.", retryable: true },
      created_at: "now", updated_at: "now",
      result: retried ? {
        source_language: "es", target_language: "en", source_text_hash: "hash",
        target_text: "The truth is a good idea.", alignment_groups: [], alignment_graph: null,
        alignment_status: "unavailable", alignment_error_code: null, alignment_quality: null,
        provenance: "llm", provider: "gemini", model: "gemini-3.1-flash-lite",
        prompt_version: "literal-translation-v1", schema_version: 1,
        alignment_prompt_version: null, alignment_schema_version: null,
        alignment_provider: null, alignment_model: null, source_tokenizer: null,
        target_tokenizer: null, authored_track_language: null, authored_track_id: null,
        warnings: [], latency_ms: 10, usage: null, provider_metadata: null,
      } : null,
    }), { status: 202 }));
  }));
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "la verdad" }));
  fireEvent.click(await screen.findByRole("button", { name: "Retry translation" }));
  expect(await screen.findByText("The truth is a good idea.")).toBeInTheDocument();
  expect(requestBodies.map((body) => body.retry_failed)).toEqual([false, true]);
});

it("requires a language choice when several enabled corpora are indexed", async () => {
  const multilingualStatus = {
    ...statusResponse,
    configured_languages: ["en", "es"], enabled_languages: ["en", "es"],
    indexed_languages: ["en", "es"],
  };
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
    const body = String(input).includes("status") ? multilingualStatus : {
      source_language: "en", suggestions: [],
    };
    return Promise.resolve(new Response(JSON.stringify(body), {
      status: 200, headers: { "Content-Type": "application/json" },
    }));
  }));
  render(<App />);
  const input = await screen.findByLabelText("Search source-language speech");
  expect(input).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Source language"), { target: { value: "en" } });
  expect(input).toBeEnabled();
  await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(
    ([request]) => String(request).includes("suggestions") && String(request).includes("language=en")
  )).toBe(true));
});

it("renders API failures as an accessible notice", async () => {
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(
    JSON.stringify({ error: { code: "corpus_unavailable", message: "Search index not found" }, request_id: "test" }),
    { status: 503, headers: { "Content-Type": "application/json" } }
  ))));
  render(<App />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Search index not found");
});

it("uses the system color scheme initially and allows a session-only override", async () => {
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    const body = url.includes("suggestions") ? suggestionResponse : statusResponse;
    return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }));
  }));
  vi.stubGlobal("matchMedia", vi.fn(() => ({
    matches: true,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  })));

  render(<App />);
  const colorSwitch = screen.getByRole("switch", { name: "Use dark color scheme" });
  expect(colorSwitch).toHaveAttribute("aria-checked", "true");
  expect(document.documentElement).toHaveAttribute("data-theme", "dark");

  fireEvent.click(colorSwitch);
  expect(colorSwitch).toHaveAttribute("aria-checked", "false");
  expect(document.documentElement).toHaveAttribute("data-theme", "light");
  expect(localStorage).toHaveLength(0);
});


it("defaults to all forms and lets users compare exact and lemma searches", async () => {
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    const body = url.includes("suggestions") ? suggestionResponse : url.includes("status") ? statusResponse : searchResponse;
    return Promise.resolve(new Response(JSON.stringify(body), { status: 200 }));
  }));
  render(<App />);
  expect(screen.getByLabelText("Word forms")).toHaveValue("auto");
  fireEvent.click(await screen.findByRole("button", { name: "la verdad" }));
  await screen.findByText("Results for “la verdad”");
  expect(screen.getByText("Related form")).toBeInTheDocument();
  expect(screen.getByText("Exact form", { selector: ".match-type" })).toBeInTheDocument();
  expect(vi.mocked(fetch).mock.calls.some(([input]) => String(input).includes("match_mode=auto"))).toBe(true);
  for (const mode of ["exact", "lemma"]) {
    fireEvent.change(screen.getByLabelText("Word forms"), { target: { value: mode } });
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([input]) => String(input).includes(`match_mode=${mode}`))).toBe(true));
  }
});

it("explains exact-only fallback and renders typed unsupported-analysis errors", async () => {
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    const unsupported = url.includes("match_mode=lemma");
    const body = url.includes("status") ? statusResponse : url.includes("suggestions") ? suggestionResponse : unsupported
      ? { error: { code: "unsupported_analysis", message: "No local morphology model" }, request_id: "test" }
      : { ...searchResponse, morphology_available: false };
    return Promise.resolve(new Response(JSON.stringify(body), { status: unsupported ? 400 : 200 }));
  }));
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "la verdad" }));
  expect(await screen.findByText("Only exact forms are available for this language in the current index.")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Word forms"), { target: { value: "lemma" } });
  expect(await screen.findByRole("alert")).toHaveTextContent("No local morphology model");
});

it("aborts the previous search when the word-form mode changes", async () => {
  let oldSignal: AbortSignal | undefined;
  let finishOld: ((response: Response) => void) | undefined;
  vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.includes("match_mode=auto")) {
      oldSignal = init?.signal ?? undefined;
      return new Promise<Response>((resolve) => { finishOld = resolve; });
    }
    const body = url.includes("status") ? statusResponse : url.includes("suggestions") ? suggestionResponse : { ...searchResponse, query: "new mode" };
    return Promise.resolve(new Response(JSON.stringify(body), { status: 200 }));
  }));
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "la verdad" }));
  await waitFor(() => expect(oldSignal).toBeDefined());
  fireEvent.change(screen.getByLabelText("Word forms"), { target: { value: "exact" } });
  expect(oldSignal?.aborted).toBe(true);
  await screen.findByText("Results for “new mode”");
  finishOld?.(new Response(JSON.stringify(searchResponse), { status: 200 }));
  await waitFor(() => expect(screen.queryByText("Results for “la verdad”")).not.toBeInTheDocument());
});
