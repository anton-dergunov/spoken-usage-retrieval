import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PLAYBACK_RATES, SpeechClipPlayer } from "./SpeechClipPlayer.js";
import { fixtureResult } from "./fixtures.js";
import type { ClipContext, SearchResult } from "./types.js";
import type { YouTubeNamespace, YouTubePlayer } from "./youtube.js";

const before: ClipContext = {
  text: "Llegué tarde y nadie me esperó.",
  start: 70, end: 76.5, clip_start: 69.65, clip_end: 77.15,
  segments: [
    { text: "Llegué tarde", start: 70, end: 72, char_start: 0, char_end: 12 },
    { text: "y nadie me esperó.", start: 72, end: 76.5, char_start: 13, char_end: 31 },
  ],
};
const after: ClipContext = {
  text: "Por eso me fui.",
  start: 83, end: 86, clip_start: 82.65, clip_end: 86.65,
  segments: [
    { text: "Por eso", start: 83, end: 84, char_start: 0, char_end: 7 },
    { text: "me fui.", start: 84, end: 86, char_start: 8, char_end: 15 },
  ],
};
const clip: SearchResult = { ...fixtureResult, context_before: before, context_after: after };

class MockPlayer implements YouTubePlayer {
  static created: MockPlayer[] = [];
  static primes = true;
  static get latest() { return MockPlayer.created[MockPlayer.created.length - 1]; }
  current = 0;
  /** YouTube reports the old position for a moment after a seek. */
  seekIsSlow = false;
  constructor(_: HTMLElement, readonly options: ConstructorParameters<YouTubeNamespace["Player"]>[1]) {
    MockPlayer.created.push(this);
    queueMicrotask(() => options.events.onReady({ target: this }));
  }
  playVideo = vi.fn(() => this.options.events.onStateChange({ data: 1 }));
  pauseVideo = vi.fn(() => this.options.events.onStateChange({ data: 2 }));
  loadVideoById = vi.fn((options: { videoId: string; startSeconds: number }) => {
    this.current = options.startSeconds;
    if (MockPlayer.primes) this.options.events.onStateChange({ data: 1 });
  });
  seekTo = vi.fn((seconds: number) => { if (!this.seekIsSlow) this.current = seconds; });
  getCurrentTime = () => this.current;
  getPlaybackRate = () => 1;
  getAvailablePlaybackRates = () => [...PLAYBACK_RATES];
  setPlaybackRate = vi.fn();
  mute = vi.fn();
  unMute = vi.fn();
  destroy = vi.fn();
}

const loader = () => Promise.resolve({
  Player: MockPlayer, PlayerState: { ENDED: 0, PLAYING: 1, PAUSED: 2, BUFFERING: 3 },
} as unknown as YouTubeNamespace);

const status = () => screen.getByRole("article").getAttribute("data-status");
const toggle = () => screen.getByRole("button", { name: /Hear more around it|Back to the clip/ });
const playTo = (seconds: number) => {
  MockPlayer.latest.current = seconds;
  act(() => vi.advanceTimersByTime(120));
};
async function show(props: Partial<Parameters<typeof SpeechClipPlayer>[0]> = {}) {
  const result = render(<SpeechClipPlayer clip={clip} youtubeApiLoader={loader} {...props} />);
  await act(async () => {});
  return result;
}

describe("what is said around the clip", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    MockPlayer.created = [];
    MockPlayer.primes = true;
  });
  afterEach(() => vi.useRealTimers());

  it("starts with the clip alone", async () => {
    await show();
    expect(toggle()).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("region", { name: "Before" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Excerpt position")).toHaveAttribute("max", String(clip.clip_end - clip.clip_start));
  });

  it("shows three parts and plays from the first when asked", async () => {
    const onPlayingChange = vi.fn();
    const { container } = await show({ onPlayingChange });
    fireEvent.click(toggle());
    expect(toggle()).toHaveTextContent("Back to the clip");
    expect(screen.getByRole("region", { name: "Before" })).toHaveTextContent(before.text);
    expect(screen.getByRole("region", { name: "After" })).toHaveTextContent(after.text);
    expect([...container.querySelectorAll(".sur-player__section")].map((part) => part.textContent))
      .toEqual(["Before", "Clip", "After"]);
    expect(MockPlayer.latest.seekTo).toHaveBeenLastCalledWith(69.65, true);
    expect(status()).toBe("playing");
    expect(onPlayingChange).toHaveBeenLastCalledWith(true);
    expect(Number(screen.getByLabelText("Excerpt position").getAttribute("max"))).toBeCloseTo(17);
  });

  it("plays across the borders of the clip and stops after what comes after it", async () => {
    await show();
    fireEvent.click(toggle());
    for (const seconds of [71, clip.clip_start, clip.clip_end, 85]) {
      playTo(seconds);
      expect(status()).toBe("playing");
    }
    playTo(86.62);
    expect(status()).toBe("ended");
    fireEvent.click(screen.getByRole("button", { name: "Replay excerpt" }));
    expect(MockPlayer.latest.seekTo).toHaveBeenLastCalledWith(69.65, true);
  });

  it("lights up the surroundings while they are played", async () => {
    await show();
    fireEvent.click(toggle());
    playTo(71);
    const region = screen.getByRole("region", { name: "Before" });
    expect(region.querySelector(".sur-player__timed-fragment--spoken")).toHaveTextContent("Llegué tarde");
    expect(region.querySelector(".sur-player__timed-fragment--upcoming")).toHaveTextContent("y nadie me esperó.");
  });

  it("never loads the video a second time", async () => {
    await show();
    const loads = MockPlayer.latest.loadVideoById.mock.calls.length;
    for (let press = 0; press < 4; press += 1) fireEvent.click(toggle());
    expect(MockPlayer.created).toHaveLength(1);
    expect(MockPlayer.latest.loadVideoById).toHaveBeenCalledTimes(loads);
    expect(MockPlayer.latest.options.playerVars).toMatchObject({ start: 76, end: 87 });
  });

  it("goes back to the clip, from its start unless it is playing already", async () => {
    await show();
    fireEvent.click(toggle());
    playTo(80);
    MockPlayer.latest.seekTo.mockClear();
    fireEvent.click(toggle());
    expect(MockPlayer.latest.seekTo).not.toHaveBeenCalled();
    playTo(clip.clip_end);
    expect(status()).toBe("ended");

    fireEvent.click(toggle());
    playTo(85);
    fireEvent.click(toggle());
    expect(MockPlayer.latest.seekTo).toHaveBeenLastCalledWith(clip.clip_start, true);
    expect(status()).toBe("playing");
  });

  it("does not stop because YouTube still reports where it was before the seek", async () => {
    await show();
    fireEvent.click(toggle());
    playTo(85);
    MockPlayer.latest.seekIsSlow = true;
    fireEvent.click(toggle());
    act(() => vi.advanceTimersByTime(400));
    expect(status()).toBe("playing");
    playTo(clip.clip_start);
    playTo(clip.clip_end);
    expect(status()).toBe("ended");
  });

  it("plays a part from its name", async () => {
    await show();
    fireEvent.click(toggle());
    fireEvent.click(screen.getByRole("button", { name: "After: play from here" }));
    expect(MockPlayer.latest.seekTo).toHaveBeenLastCalledWith(82.65, true);
    fireEvent.click(screen.getByRole("button", { name: "Clip: play from here" }));
    expect(MockPlayer.latest.seekTo).toHaveBeenLastCalledWith(clip.clip_start, true);
  });

  it("loads from the part before where the browser wanted a press first", async () => {
    MockPlayer.primes = false;
    await show();
    act(() => vi.advanceTimersByTime(3000));
    expect(status()).toBe("awaiting-interaction");
    fireEvent.click(toggle());
    expect(MockPlayer.latest.loadVideoById).toHaveBeenLastCalledWith({ videoId: "abc123", startSeconds: 69.65 });
    expect(MockPlayer.latest.unMute).toHaveBeenCalled();
  });

  it("opens and closes with C, but leaves Command-C to the browser", async () => {
    await show();
    const player = screen.getByRole("article");
    fireEvent.keyDown(player, { key: "c", metaKey: true });
    expect(toggle()).toHaveAttribute("aria-expanded", "false");
    fireEvent.keyDown(player, { key: "c" });
    expect(toggle()).toHaveAttribute("aria-expanded", "true");
    fireEvent.keyDown(player, { key: "c" });
    expect(toggle()).toHaveAttribute("aria-expanded", "false");
  });

  it("works with only one side", async () => {
    const { container } = await show({ clip: { ...clip, context_before: null } });
    fireEvent.click(toggle());
    expect(screen.queryByRole("region", { name: "Before" })).not.toBeInTheDocument();
    expect(container.querySelectorAll(".sur-player__section")).toHaveLength(2);
    expect(MockPlayer.latest.seekTo).toHaveBeenLastCalledWith(clip.clip_start, true);
  });

  it.each([
    ["the service sends none", { clip: fixtureResult }],
    ["nothing is said nearby", { clip: { ...clip, context_before: null, context_after: null } }],
    ["the session is blind", { blind: true }],
    ["the host does not want it", { showContext: false }],
  ])("is not offered when %s", async (_, props) => {
    await show(props);
    expect(screen.queryByRole("button", { name: "Hear more around it" })).not.toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("article"), { key: "c" });
    expect(screen.queryByRole("region", { name: "After" })).not.toBeInTheDocument();
    expect(MockPlayer.latest.options.playerVars.end).toBe(84);
  });

  it("can be asked for in blind mode, which also hides rank and score", async () => {
    await show({ blind: true, showContext: true });
    expect(toggle()).toBeInTheDocument();
  });

  it("starts closed again with the next clip", async () => {
    const { rerender } = await show();
    fireEvent.click(toggle());
    rerender(<SpeechClipPlayer clip={{ ...clip, segment_id: "segment-2" }} youtubeApiLoader={loader} />);
    await act(async () => {});
    expect(toggle()).toHaveAttribute("aria-expanded", "false");
  });

  it("takes the host's words", async () => {
    await show({ contextLabels: { open: "Más contexto", before: "Antes" } });
    fireEvent.click(screen.getByRole("button", { name: "Más contexto" }));
    expect(screen.getByRole("region", { name: "Antes" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "After" })).toBeInTheDocument();
  });
});
