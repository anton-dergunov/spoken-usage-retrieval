import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import type {
  AlignmentGroup,
  AlignmentToken,
  ClipContext,
  MatchSpan,
  SpeechClipPlayerClip,
  TimedText,
  TranslationState,
  WordAlignmentGraph,
} from "./types.js";
import {
  embedRefusalMessage,
  loadYouTubeApi,
  type YouTubeApiLoader,
  type YouTubePlayer,
} from "./youtube.js";

export type SpeechClipPlayerStatus =
  | "connecting"
  | "priming"
  | "awaiting-interaction"
  | "starting"
  | "ready"
  | "playing"
  | "paused"
  | "buffering"
  | "ended"
  | "error";

export const PLAYBACK_RATES = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2] as const;
export type PlaybackRate = (typeof PLAYBACK_RATES)[number];

const PLAYBACK_RATE_PRESETS: readonly PlaybackRate[] = [0.5, 0.75, 1, 1.5];

export interface SpeechClipPlayerError {
  message: string;
  code: "unsupported-provider" | "embed-unavailable" | "player-error" | "connection-error";
  recoverable: boolean;
  sourceUrl: string;
  cause?: unknown;
}

export interface SpeechClipPlayerProps {
  clip: SpeechClipPlayerClip;
  sourceLanguage?: string;
  sourceTiming?: TimedText[];
  playing?: boolean;
  onPlayingChange?: (playing: boolean) => void;
  playbackRate?: PlaybackRate;
  defaultPlaybackRate?: PlaybackRate;
  onPlaybackRateChange?: (playbackRate: PlaybackRate) => void;
  onStatusChange?: (status: SpeechClipPlayerStatus) => void;
  onTimeChange?: (absoluteSeconds: number) => void;
  onError?: (error: SpeechClipPlayerError) => void;
  blind?: boolean;
  /**
   * Which characters of the source text to mark, when the clip does not say.
   *
   * A search result carries its own `match` and ignores this. A clip fetched by id carries none, so
   * a host that knows the word it was looking for supplies the span here.
   */
  match?: MatchSpan;
  showReplayControl?: boolean;
  onReplay?: () => void;
  targetText?: string | null;
  targetLanguage?: string | null;
  translationStatus?: TranslationState;
  translationProvenance?: "llm" | "authored_track" | null;
  alignmentStatus?: "complete" | "failed" | "unavailable";
  alignmentGroups?: AlignmentGroup[] | null;
  alignmentGraph?: WordAlignmentGraph | null;
  onTranslationRequest?: (targetLanguage: string) => void;
  onTranslationRetry?: (targetLanguage: string) => void;
  onTranslationCancel?: () => void;
  /**
   * Whether to offer what is said before and after the clip, where the clip carries it. It opens on
   * the learner's request. By default yes, except in blind mode, where a judge sees only the clip.
   */
  showContext?: boolean;
  /** The words of that part of the player, for a host in another language. */
  contextLabels?: Partial<ContextLabels>;
  accessibleName?: string;
  youtubeApiLoader?: YouTubeApiLoader;
}

export interface ContextLabels {
  /** The button that shows and plays the surroundings, and the one that leaves them again. */
  open: string;
  close: string;
  before: string;
  clip: string;
  after: string;
  /** Read out after a section's name, whose button plays from its start. */
  playFrom: string;
}

const CONTEXT_LABELS: ContextLabels = {
  open: "Hear more around it",
  close: "Back to the clip",
  before: "Before",
  clip: "Clip",
  after: "After",
  playFrom: "play from here",
};

type InternalPause = "prime" | "awaiting" | "finish" | "restart" | null;

const PRIME_TIMEOUT_MS = 2500;
/** How long YouTube may still report the old position after a seek. */
const SEEK_SETTLES_MS = 1500;
/** Below these shares of the timeline a section's name does not fit over it on a phone. */
const NAME_FITS = { before: .16, clip: .11, after: .16 };

/** What is played, in seconds of the video. */
interface PlayedRange { start: number; end: number }
type SectionName = "before" | "clip" | "after";

export function formatClock(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(whole / 3600);
  const minutes = Math.floor((whole % 3600) / 60);
  const remainder = whole % 60;
  return hours
    ? `${hours}:${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`
    : `${minutes}:${String(remainder).padStart(2, "0")}`;
}

function clipText(clip: SpeechClipPlayerClip): string {
  return "sentence" in clip ? clip.sentence : clip.source_text;
}

function clipMatch(clip: SpeechClipPlayerClip, supplied?: MatchSpan): MatchSpan | undefined {
  // The clip's own span wins: it came from the search that found this passage. `supplied` is for a
  // host that did not arrive through search — `GET /clips/{id}` carries no match and structurally
  // cannot, because a segment id does not know which word was being looked for. Without this such a
  // host can mark nothing, and the searched word is the one thing a learner is looking at the
  // passage *for*.
  // A *value* check, not a key check: `{...clip, match: undefined}` still has the key, and `in`
  // alone would take the undefined and ignore what the host supplied.
  const own = "match" in clip ? clip.match : undefined;
  return own ?? supplied;
}

function directSourceUrl(clip: SpeechClipPlayerClip): string {
  if (clip.video.provider === "youtube") {
    return `https://www.youtube.com/watch?v=${encodeURIComponent(clip.video.id)}&t=${Math.floor(clip.clip_start)}s`;
  }
  return clip.video.url;
}

function PlayIcon({ pause = false }: { pause?: boolean }) {
  return pause
    ? <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5h4v14H7zm6 0h4v14h-4z" /></svg>
    : <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m8 5 11 7-11 7z" /></svg>;
}

function ContextIcon() {
  return <svg className="sur-player__context-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M9 7v10M15 7v10M6 9l-3 3 3 3M18 9l3 3-3 3" />
  </svg>;
}

function SectionHeading({ name, playFrom, disabled, onPlay }: {
  name: string;
  playFrom: string;
  disabled: boolean;
  onPlay: () => void;
}) {
  return <button type="button" className="sur-player__section-name" disabled={disabled}
    onClick={onPlay} aria-label={`${name}: ${playFrom}`}><PlayIcon />{name}</button>;
}

function RepeatIcon() {
  return <svg className="sur-player__repeat-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
    <path d="M3 3v5h5" />
  </svg>;
}

export function isPlaybackRate(value: unknown): value is PlaybackRate {
  return typeof value === "number" && PLAYBACK_RATES.some((rate) => rate === value);
}

function closestPlaybackRate(requested: PlaybackRate, available: readonly PlaybackRate[]): PlaybackRate {
  return available.reduce((closest, candidate) => {
    const distance = Math.abs(candidate - requested);
    const closestDistance = Math.abs(closest - requested);
    if (distance < closestDistance) return candidate;
    if (distance === closestDistance && Math.abs(candidate - 1) < Math.abs(closest - 1)) return candidate;
    return closest;
  }, available[0] ?? 1);
}

function playbackRateLabel(rate: PlaybackRate): string {
  return `${rate}×`;
}

function disabledPlayerStatus(status: SpeechClipPlayerStatus): boolean {
  return status === "connecting" || status === "priming" || status === "starting" || status === "error";
}

export function HighlightedSourceText({ text, match }: { text: string; match?: MatchSpan }): ReactNode {
  if (!match) return text;
  const characters = Array.from(text);
  const start = Math.max(0, Math.min(characters.length, match.char_start));
  const end = Math.max(start, Math.min(characters.length, match.char_end));
  return <>
    {characters.slice(0, start).join("")}
    <mark className="sur-player__match">{characters.slice(start, end).join("")}</mark>
    {characters.slice(end).join("")}
  </>;
}

export function ProgressiveSourceText({
  text,
  match,
  timing,
  currentTime,
}: {
  text: string;
  match?: MatchSpan;
  timing: TimedText[];
  currentTime: number;
}) {
  if (timing.length <= 1) return <span><HighlightedSourceText text={text} match={match} /></span>;

  const characters = Array.from(text);
  const renderRange = (rangeStart: number, rangeEnd: number) => {
    const boundaries = new Set([rangeStart, rangeEnd]);
    for (const group of timing) {
      if (group.char_start > rangeStart && group.char_start < rangeEnd) boundaries.add(group.char_start);
      if (group.char_end > rangeStart && group.char_end < rangeEnd) boundaries.add(group.char_end);
    }
    const points = [...boundaries].sort((left, right) => left - right);
    return points.slice(0, -1).map((start, index) => {
      const end = points[index + 1];
      const group = timing.find((item) => start >= item.char_start && end <= item.char_end);
      const className = group
        ? `sur-player__timed-fragment sur-player__timed-fragment--${currentTime >= group.start ? "spoken" : "upcoming"}`
        : "sur-player__timed-gap";
      return <span className={className} key={`${start}:${end}`}>{characters.slice(start, end).join("")}</span>;
    });
  };
  const start = Math.max(0, Math.min(characters.length, match?.char_start ?? 0));
  const end = Math.max(start, Math.min(characters.length, match?.char_end ?? 0));

  return <span aria-label={text}>
    {match ? <>
      {renderRange(0, start)}
      <mark className="sur-player__match">{renderRange(start, end)}</mark>
      {renderRange(end, characters.length)}
    </> : renderRange(0, characters.length)}
  </span>;
}

/** What is said before or after the clip. It is quieter than the clip and is not translated. */
function ContextSection({ context, name, playFrom, currentTime, disabled, onPlay }: {
  context: ClipContext;
  name: string;
  playFrom: string;
  currentTime: number;
  disabled: boolean;
  onPlay: () => void;
}) {
  return <section className="sur-player__context" aria-label={name}>
    <SectionHeading name={name} playFrom={playFrom} disabled={disabled} onPlay={onPlay} />
    <p className="sur-player__context-text">
      <ProgressiveSourceText text={context.text} timing={context.segments} currentTime={currentTime} />
    </p>
  </section>;
}

export function ProgressiveTargetText({
  sourceText,
  text,
  groups,
  timing,
  currentTime,
}: {
  sourceText: string;
  text: string;
  groups: AlignmentGroup[];
  timing: TimedText[];
  currentTime: number;
}) {
  void sourceText;
  const characters = Array.from(text);
  if (!hasGranularTiming(timing)) return <span aria-label={text}>{text}</span>;
  const activeSource = timing.filter((item) => currentTime >= item.start && currentTime < item.end);
  const activeRanges = groups.flatMap((group) => {
    const active = group.source_ranges.some((range) => activeSource.some(
      (timed) => range.start < timed.char_end && range.end > timed.char_start,
    ));
    return active ? group.target_ranges : [];
  });
  const boundaries = new Set([0, characters.length]);
  for (const range of activeRanges) {
    boundaries.add(Math.max(0, Math.min(characters.length, range.start)));
    boundaries.add(Math.max(0, Math.min(characters.length, range.end)));
  }
  const points = [...boundaries].sort((left, right) => left - right);
  return <span aria-label={text}>{points.slice(0, -1).map((start, index) => {
    const end = points[index + 1];
    const active = activeRanges.some((range) => start >= range.start && end <= range.end);
    return <span
      className={active ? "sur-player__target-fragment sur-player__target-fragment--active" : "sur-player__target-fragment"}
      key={`${start}:${end}`}
    >{characters.slice(start, end).join("")}</span>;
  })}</span>;
}

export function hasGranularTiming(timing: TimedText[]): boolean {
  const distinct = new Set(timing.map((item) => `${item.start}:${item.end}:${item.char_start}:${item.char_end}`));
  if (distinct.size < 2) return false;
  const tokenSets = new Set(timing.map((item) => `${item.char_start}:${item.char_end}`));
  return tokenSets.size >= 2;
}

function GraphLine({
  text,
  tokens,
  side,
  selected,
  playback,
  timing,
  currentTime,
  match,
  onEnter,
  onLeave,
  onPin,
}: {
  text: string;
  tokens: AlignmentToken[];
  side: "source" | "target";
  selected: Set<string>;
  playback: Set<string>;
  timing: TimedText[];
  currentTime: number;
  match?: MatchSpan;
  onEnter: (side: "source" | "target", id: string) => void;
  onLeave: () => void;
  onPin: (side: "source" | "target", id: string) => void;
}) {
  const characters = Array.from(text);
  const parts: ReactNode[] = [];
  let offset = 0;
  for (const token of tokens) {
    const start = Math.max(offset, Math.min(characters.length, token.range.start));
    const end = Math.max(start, Math.min(characters.length, token.range.end));
    if (start > offset) parts.push(<span key={`gap:${offset}`}>{characters.slice(offset, start).join("")}</span>);
    const timed = side === "source" ? timing.find((item) => start < item.char_end && end > item.char_start) : undefined;
    const matched = side === "source" && match && start < match.char_end && end > match.char_start;
    const classNames = ["sur-player__alignment-token", `sur-player__alignment-token--${side}`];
    if (selected.has(token.id)) classNames.push("sur-player__alignment-token--selected");
    if (playback.has(token.id)) classNames.push("sur-player__alignment-token--playback");
    if (matched) classNames.push("sur-player__alignment-token--match");
    if (timed) classNames.push(`sur-player__timed-fragment--${currentTime >= timed.start ? "spoken" : "upcoming"}`);
    parts.push(<button
      type="button"
      className={classNames.join(" ")}
      key={token.id}
      aria-label={`Show translation links for ${token.text}`}
      onMouseEnter={() => onEnter(side, token.id)}
      onMouseLeave={onLeave}
      onFocus={() => onEnter(side, token.id)}
      onBlur={onLeave}
      onClick={(event) => { event.stopPropagation(); onPin(side, token.id); }}
    >{characters.slice(start, end).join("")}</button>);
    offset = end;
  }
  if (offset < characters.length) parts.push(<span key={`gap:${offset}`}>{characters.slice(offset).join("")}</span>);
  return <span aria-label={text}>{parts}</span>;
}

function statusMessage(status: SpeechClipPlayerStatus): string {
  switch (status) {
    case "connecting": return "Connecting to media player";
    case "priming": return "Preparing excerpt";
    case "awaiting-interaction": return "Excerpt ready to load";
    case "starting": return "Loading excerpt";
    case "ready": return "Excerpt ready";
    case "playing": return "Excerpt playing";
    case "paused": return "Excerpt paused";
    case "buffering": return "Excerpt buffering";
    case "ended": return "Excerpt finished";
    case "error": return "Embedded playback unavailable";
  }
}

export function SpeechClipPlayer({
  clip,
  sourceLanguage,
  sourceTiming,
  playing,
  onPlayingChange,
  playbackRate,
  defaultPlaybackRate = 1,
  onPlaybackRateChange,
  onStatusChange,
  onTimeChange,
  onError,
  blind = false,
  match: matchSpan,
  showReplayControl = true,
  onReplay,
  accessibleName,
  youtubeApiLoader = loadYouTubeApi,
  targetText,
  targetLanguage,
  translationStatus = "not_requested",
  translationProvenance,
  alignmentStatus = "unavailable",
  alignmentGroups,
  alignmentGraph,
  onTranslationRequest,
  onTranslationRetry,
  onTranslationCancel,
  showContext = !blind,
  contextLabels,
}: SpeechClipPlayerProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const playerRef = useRef<YouTubePlayer | null>(null);
  const replayRef = useRef(false);
  const primingRef = useRef(false);
  const startingRef = useRef(false);
  const awaitingInteractionRef = useRef(false);
  const internalPauseRef = useRef<InternalPause>(null);
  const onPlayingChangeRef = useRef(onPlayingChange);
  const requestedPlaybackRateRef = useRef<PlaybackRate>(playbackRate ?? defaultPlaybackRate);
  const onStatusChangeRef = useRef(onStatusChange);
  const onTimeChangeRef = useRef(onTimeChange);
  const onErrorRef = useRef(onError);
  const [uncontrolledPlaybackRate, setUncontrolledPlaybackRate] = useState<PlaybackRate>(defaultPlaybackRate);
  const requestedPlaybackRate = playbackRate ?? uncontrolledPlaybackRate;
  const [availablePlaybackRates, setAvailablePlaybackRates] = useState<readonly PlaybackRate[]>(PLAYBACK_RATES);
  const [effectivePlaybackRate, setEffectivePlaybackRate] = useState<PlaybackRate>(requestedPlaybackRate);
  const [status, setStatus] = useState<SpeechClipPlayerStatus>("connecting");
  const [current, setCurrent] = useState(clip.clip_start);
  const [playerError, setPlayerError] = useState<SpeechClipPlayerError | null>(null);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [hoveredAlignment, setHoveredAlignment] = useState<{ side: "source" | "target"; id: string } | null>(null);
  const [pinnedAlignment, setPinnedAlignment] = useState<{ side: "source" | "target"; id: string } | null>(null);
  const text = clipText(clip);
  const match = clipMatch(clip, matchSpan);
  const timing = sourceTiming ?? clip.segments;
  const labels = { ...CONTEXT_LABELS, ...contextLabels };
  const before: ClipContext | null = (showContext && clip.context_before) || null;
  const after: ClipContext | null = (showContext && clip.context_after) || null;
  const hasContext = before !== null || after !== null;
  const widestStart = Math.min(clip.clip_start, before?.clip_start ?? clip.clip_start);
  const widestEnd = Math.max(clip.clip_end, after?.clip_end ?? clip.clip_end);
  // Which clip is open rather than whether one is, so that the next clip never flashes up open.
  const [openedClip, setOpenedClip] = useState<string | null>(null);
  const open = hasContext && openedClip === clip.segment_id;
  const range: PlayedRange = open
    ? { start: widestStart, end: widestEnd }
    : { start: clip.clip_start, end: clip.clip_end };
  // The callbacks read the range here, so that changing it never builds a new YouTube player.
  const rangeRef = useRef(range);
  rangeRef.current = range;
  const seekSettlesAtRef = useRef(0);
  const duration = Math.max(0.1, range.end - range.start);
  const sourceUrl = useMemo(() => directSourceUrl(clip), [clip]);
  const selectedAlignment = pinnedAlignment ?? hoveredAlignment;
  const graphSelection = useMemo(() => {
    const source = new Set<string>();
    const target = new Set<string>();
    if (!selectedAlignment || !alignmentGraph) return { source, target };
    (selectedAlignment.side === "source" ? source : target).add(selectedAlignment.id);
    for (const edge of alignmentGraph.edges) {
      if (selectedAlignment.side === "source" && edge.source_token_id === selectedAlignment.id) target.add(edge.target_token_id);
      if (selectedAlignment.side === "target" && edge.target_token_id === selectedAlignment.id) source.add(edge.source_token_id);
    }
    return { source, target };
  }, [alignmentGraph, selectedAlignment]);
  const playbackTargetIds = useMemo(() => {
    const result = new Set<string>();
    if (!alignmentGraph || !hasGranularTiming(timing) || pinnedAlignment) return result;
    const active = timing.filter((item) => current >= item.start && current < item.end);
    const activeSource = new Set(alignmentGraph.source_tokens.filter((token) => active.some(
      (item) => token.range.start < item.char_end && token.range.end > item.char_start,
    )).map((token) => token.id));
    for (const edge of alignmentGraph.edges) if (activeSource.has(edge.source_token_id)) result.add(edge.target_token_id);
    return result;
  }, [alignmentGraph, current, pinnedAlignment, timing]);

  useEffect(() => { onPlayingChangeRef.current = onPlayingChange; }, [onPlayingChange]);
  useEffect(() => { requestedPlaybackRateRef.current = requestedPlaybackRate; }, [requestedPlaybackRate]);
  useEffect(() => { onStatusChangeRef.current = onStatusChange; }, [onStatusChange]);
  useEffect(() => { onTimeChangeRef.current = onTimeChange; }, [onTimeChange]);
  useEffect(() => { onErrorRef.current = onError; }, [onError]);
  useEffect(() => { onStatusChangeRef.current?.(status); }, [status]);
  useEffect(() => { onTimeChangeRef.current?.(current); }, [current]);
  useEffect(() => {
    if (playerError) onErrorRef.current?.(playerError);
  }, [playerError]);
  useEffect(() => {
    if (targetLanguage && !targetText && translationStatus === "not_requested") {
      onTranslationRequest?.(targetLanguage);
    }
  }, [onTranslationRequest, targetLanguage, targetText, translationStatus]);

  const disableYouTubeCaptions = useCallback((playerInstance: YouTubePlayer) => {
    try {
      playerInstance.setOption?.("captions", "track", {});
    } catch {
      // YouTube controls caption preferences; custom source text remains available below.
    }
  }, []);

  const applyPlaybackRate = useCallback((playerInstance: YouTubePlayer) => {
    let available: PlaybackRate[] = [1];
    try {
      const reported = playerInstance.getAvailablePlaybackRates();
      const supported = PLAYBACK_RATES.filter((rate) => reported.includes(rate));
      if (supported.length > 0) available = supported;
    } catch {
      // Some videos expose only normal speed until playback has begun.
    }
    setAvailablePlaybackRates((currentRates) =>
      currentRates.length === available.length && currentRates.every((rate, index) => rate === available[index])
        ? currentRates
        : available,
    );
    const target = closestPlaybackRate(requestedPlaybackRateRef.current, available);
    try {
      if (playerInstance.getPlaybackRate() !== target) playerInstance.setPlaybackRate(target);
      const confirmed = playerInstance.getPlaybackRate();
      if (isPlaybackRate(confirmed)) setEffectivePlaybackRate(confirmed);
    } catch {
      setEffectivePlaybackRate(1);
    }
  }, []);

  const finishClip = useCallback((playerInstance = playerRef.current) => {
    if (!playerInstance) return;
    replayRef.current = true;
    internalPauseRef.current = "finish";
    const frameTime = playerInstance.getCurrentTime();
    playerInstance.pauseVideo();
    const { start, end } = rangeRef.current;
    setCurrent(Math.min(end, Math.max(start, frameTime)));
    setStatus("ended");
    onPlayingChangeRef.current?.(false);
  }, []);

  const seekPlayer = useCallback((seconds: number) => {
    seekSettlesAtRef.current = Date.now() + SEEK_SETTLES_MS;
    playerRef.current?.seekTo(seconds, true);
    setCurrent(seconds);
  }, []);

  useEffect(() => {
    let cancelled = false;
    let playerInstance: YouTubePlayer | null = null;
    let primeTimer: number | undefined;
    setStatus("connecting");
    setPlayerError(null);
    setHoveredAlignment(null);
    setPinnedAlignment(null);
    setOpenedClip(null);
    rangeRef.current = { start: clip.clip_start, end: clip.clip_end };
    setCurrent(clip.clip_start);
    setAvailablePlaybackRates(PLAYBACK_RATES);
    setEffectivePlaybackRate(requestedPlaybackRateRef.current);
    replayRef.current = false;
    primingRef.current = false;
    startingRef.current = false;
    awaitingInteractionRef.current = false;
    internalPauseRef.current = null;
    hostRef.current?.replaceChildren();

    if (clip.video.provider !== "youtube") {
      const error: SpeechClipPlayerError = {
        message: `The ${clip.video.provider} provider is not supported for embedded playback.`,
        code: "unsupported-provider",
        recoverable: false,
        sourceUrl,
      };
      setPlayerError(error);
      setStatus("error");
      return;
    }

    const mount = document.createElement("div");
    mount.className = "sur-player__youtube-mount";
    hostRef.current?.appendChild(mount);

    youtubeApiLoader().then((YT) => {
      if (cancelled) return;
      playerInstance = new YT.Player(mount, {
        videoId: clip.video.id,
        playerVars: {
          controls: 0,
          cc_load_policy: 0,
          disablekb: 1,
          enablejsapi: 1,
          fs: 0,
          iv_load_policy: 3,
          playsinline: 1,
          rel: 0,
          start: Math.floor(clip.clip_start),
          // YouTube's own stop, behind ours. Set once, so it has to leave room for the context.
          end: Math.ceil(widestEnd),
          origin: window.location.origin,
        },
        events: {
          onReady: ({ target }) => {
            playerRef.current = target;
            disableYouTubeCaptions(target);
            setCurrent(clip.clip_start);
            setStatus("priming");
            primingRef.current = true;
            try {
              target.mute();
              target.loadVideoById({ videoId: clip.video.id, startSeconds: clip.clip_start });
              primeTimer = window.setTimeout(() => {
                if (cancelled || !primingRef.current) return;
                primingRef.current = false;
                awaitingInteractionRef.current = true;
                internalPauseRef.current = "awaiting";
                target.pauseVideo();
                setStatus("awaiting-interaction");
              }, PRIME_TIMEOUT_MS);
            } catch {
              primingRef.current = false;
              awaitingInteractionRef.current = true;
              setStatus("awaiting-interaction");
              setPlayerError(null);
            }
          },
          onStateChange: ({ data }) => {
            if (data === YT.PlayerState.ENDED) finishClip(playerInstance);
            else if (data === YT.PlayerState.PLAYING) {
              if (playerInstance) applyPlaybackRate(playerInstance);
              if (primingRef.current) {
                primingRef.current = false;
                if (primeTimer !== undefined) window.clearTimeout(primeTimer);
                const frameTime = playerInstance?.getCurrentTime() ?? clip.clip_start;
                setCurrent(Math.min(clip.clip_end, Math.max(clip.clip_start, frameTime)));
                internalPauseRef.current = "prime";
                playerInstance?.pauseVideo();
                setStatus("ready");
              } else if (awaitingInteractionRef.current || replayRef.current) {
                internalPauseRef.current = awaitingInteractionRef.current ? "awaiting" : "finish";
                playerInstance?.pauseVideo();
                setStatus(awaitingInteractionRef.current ? "awaiting-interaction" : "ended");
              } else {
                startingRef.current = false;
                setStatus("playing");
              }
            } else if (data === YT.PlayerState.BUFFERING) {
              if (primingRef.current) setStatus("priming");
              else if (awaitingInteractionRef.current) setStatus("awaiting-interaction");
              else if (startingRef.current) setStatus("starting");
              else setStatus(replayRef.current ? "ended" : "buffering");
            } else if (data === YT.PlayerState.PAUSED) {
              const reason = internalPauseRef.current;
              internalPauseRef.current = null;
              if (primingRef.current) setStatus("priming");
              else if (reason === "prime" || reason === "restart") setStatus("ready");
              else if (reason === "awaiting") setStatus("awaiting-interaction");
              else if (reason === "finish" || replayRef.current) setStatus("ended");
              else setStatus("paused");
            }
          },
          onError: ({ data }) => {
            if (primeTimer !== undefined) window.clearTimeout(primeTimer);
            primingRef.current = false;
            startingRef.current = false;
            const unavailable = data === 101 || data === 150;
            setPlayerError({
              message: unavailable
                ? embedRefusalMessage(window.location.hostname)
                : `YouTube player error ${data}.`,
              code: unavailable ? "embed-unavailable" : "player-error",
              recoverable: !unavailable,
              sourceUrl,
            });
            setStatus("error");
          },
          onPlaybackRateChange: ({ data }) => {
            if (isPlaybackRate(data)) setEffectivePlaybackRate(data);
          },
          onApiChange: () => {
            if (playerRef.current) disableYouTubeCaptions(playerRef.current);
          },
        },
      });
      playerRef.current = playerInstance;
    }).catch((cause: unknown) => {
      if (cancelled) return;
      setPlayerError({
        message: cause instanceof Error ? cause.message : "Could not connect to YouTube",
        code: "connection-error",
        recoverable: true,
        sourceUrl,
        cause,
      });
      setStatus("error");
    });

    return () => {
      cancelled = true;
      if (primeTimer !== undefined) window.clearTimeout(primeTimer);
      playerInstance?.destroy();
      if (playerRef.current === playerInstance) playerRef.current = null;
      hostRef.current?.replaceChildren();
    };
  }, [
    clip.clip_end,
    clip.clip_start,
    clip.segment_id,
    clip.video.id,
    clip.video.provider,
    disableYouTubeCaptions,
    finishClip,
    loadAttempt,
    sourceUrl,
    youtubeApiLoader,
    applyPlaybackRate,
    widestEnd,
  ]);

  useEffect(() => {
    const playerInstance = playerRef.current;
    if (!playerInstance || disabledPlayerStatus(status)) return;
    applyPlaybackRate(playerInstance);
  }, [applyPlaybackRate, requestedPlaybackRate, status]);

  useEffect(() => {
    if (status !== "playing") return;
    const interval = window.setInterval(() => {
      const time = playerRef.current?.getCurrentTime();
      if (typeof time !== "number") return;
      const { start, end } = rangeRef.current;
      if (time >= end - 0.05) {
        // Right after a seek this may be where the player was before it.
        if (Date.now() >= seekSettlesAtRef.current) finishClip();
      } else if (time < start - 0.5) {
        seekPlayer(start);
      } else {
        seekSettlesAtRef.current = 0;
        setCurrent(Math.max(start, time));
      }
    }, 100);
    return () => window.clearInterval(interval);
  }, [finishClip, seekPlayer, status]);

  /** Play on from where it is, or from a place given. False if the player is not ready for it. */
  const play = useCallback((from?: number): boolean => {
    const playerInstance = playerRef.current;
    if (!playerInstance || disabledPlayerStatus(status)) return false;
    playerInstance.unMute();
    if (status === "awaiting-interaction") {
      const start = from ?? rangeRef.current.start;
      awaitingInteractionRef.current = false;
      replayRef.current = false;
      startingRef.current = true;
      setCurrent(start);
      setStatus("starting");
      playerInstance.loadVideoById({ videoId: clip.video.id, startSeconds: start });
      return true;
    }
    if (from !== undefined) {
      replayRef.current = false;
      seekPlayer(from);
    } else if (replayRef.current || status === "ended") {
      replayRef.current = false;
      seekPlayer(rangeRef.current.start);
      onReplay?.();
    }
    playerInstance.playVideo();
    return true;
  }, [clip.video.id, onReplay, seekPlayer, status]);

  const requestPlayback = useCallback((shouldPlay: boolean) => {
    if (shouldPlay) play();
    else if (status === "playing" || status === "buffering") playerRef.current?.pauseVideo();
  }, [play, status]);

  const togglePlayback = useCallback(() => {
    const active = status === "playing" || status === "buffering";
    const next = !active;
    onPlayingChange?.(next);
    requestPlayback(next);
  }, [onPlayingChange, requestPlayback, status]);

  useEffect(() => {
    if (playing === undefined) return;
    const active = status === "playing" || status === "buffering";
    if (playing && !active && status !== "ended") requestPlayback(true);
    else if (!playing && active) requestPlayback(false);
  }, [playing, requestPlayback, status]);

  const replay = useCallback(() => {
    const playerInstance = playerRef.current;
    if (!playerInstance) return;
    awaitingInteractionRef.current = false;
    startingRef.current = false;
    replayRef.current = false;
    internalPauseRef.current = "restart";
    playerInstance.pauseVideo();
    seekPlayer(rangeRef.current.start);
    setStatus("ready");
    onPlayingChange?.(false);
    onReplay?.();
  }, [onPlayingChange, onReplay, seekPlayer]);

  const seek = useCallback((relativeSeconds: number) => {
    const { start, end } = rangeRef.current;
    replayRef.current = false;
    seekPlayer(Math.min(end, Math.max(start, start + relativeSeconds)));
    if (status === "ended") setStatus("paused");
  }, [seekPlayer, status]);

  const playSection = (section: SectionName) => {
    const from = { before: before?.clip_start, clip: clip.clip_start, after: after?.clip_start }[section];
    if (from !== undefined && play(from)) onPlayingChange?.(true);
  };

  /** Show what is around the clip and play it all, or go back to the clip alone. */
  const toggleContext = () => {
    if (!open) {
      rangeRef.current = { start: widestStart, end: widestEnd };
      setOpenedClip(clip.segment_id);
      if (play(widestStart)) onPlayingChange?.(true);
      return;
    }
    rangeRef.current = { start: clip.clip_start, end: clip.clip_end };
    setOpenedClip(null);
    const inside = current >= clip.clip_start && current < clip.clip_end - 0.05;
    if (inside || disabledPlayerStatus(status) || status === "awaiting-interaction") {
      setCurrent((time) => Math.min(clip.clip_end, Math.max(clip.clip_start, time)));
      return;
    }
    // Playing goes on, with the clip from its start. Otherwise it waits there.
    replayRef.current = false;
    seekPlayer(clip.clip_start);
    if (status === "ended") setStatus("ready");
  };

  const choosePlaybackRate = useCallback((rate: PlaybackRate) => {
    requestedPlaybackRateRef.current = rate;
    if (playbackRate === undefined) setUncontrolledPlaybackRate(rate);
    onPlaybackRateChange?.(rate);
    const playerInstance = playerRef.current;
    if (playerInstance) applyPlaybackRate(playerInstance);
  }, [applyPlaybackRate, onPlaybackRateChange, playbackRate]);

  const handleKeys = (event: KeyboardEvent<HTMLElement>) => {
    if (event.key === "Escape" && pinnedAlignment) {
      event.preventDefault();
      setPinnedAlignment(null);
      return;
    }
    // With a modifier it is the browser's: Command-C copies and Command-R reloads.
    if (event.target !== event.currentTarget || event.metaKey || event.ctrlKey || event.altKey) return;
    if (event.code === "Space" || event.key.toLowerCase() === "k") {
      event.preventDefault();
      togglePlayback();
    } else if (event.key.toLowerCase() === "r") {
      event.preventDefault();
      replay();
    } else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      seek(current - range.start + (event.key === "ArrowLeft" ? -1 : 1));
    } else if (event.key.toLowerCase() === "c" && hasContext) {
      event.preventDefault();
      toggleContext();
    }
  };

  const relativeCurrent = Math.min(duration, Math.max(0, current - range.start));
  const shares = {
    before: Math.max(0, clip.clip_start - range.start) / duration,
    after: Math.max(0, range.end - clip.clip_end) / duration,
  };
  const sections: Array<{ name: SectionName; share: number }> = [
    { name: "before", share: shares.before },
    { name: "clip", share: 1 - shares.before - shares.after },
    { name: "after", share: shares.after },
  ];
  const progress = `${(relativeCurrent / duration) * 100}%`;
  const disabled = status === "connecting" || status === "priming" || status === "starting" || status === "error";
  const navigationDisabled = disabled || status === "awaiting-interaction";
  const active = status === "playing" || status === "buffering";
  const interactive = status === "ready" || active || status === "paused" || status === "ended";
  const label = accessibleName ?? `Speech clip from ${clip.video.channel || clip.video.title}`;

  return <article
    className="sur-player"
    onKeyDown={handleKeys}
    tabIndex={0}
    aria-label={label}
    lang={sourceLanguage ?? clip.source_language}
    data-status={status}
  >
    <span className="sur-player__sr-status" role="status" aria-live="polite">{statusMessage(status)}</span>
    <div className="sur-player__chrome">
      <div className="sur-player__video-stage" ref={hostRef} />
      {(status === "connecting" || status === "priming" || status === "starting") && <div className="sur-player__cover sur-player__cover--loading">
        <span className="sur-player__spinner" aria-hidden="true" />
        {status === "starting" ? "Loading excerpt…" : "Preparing excerpt…"}
      </div>}
      {status === "awaiting-interaction" && <div className="sur-player__cover sur-player__cover--awaiting">
        <button type="button" className="sur-player__stage-play" onClick={togglePlayback} aria-label="Load and play excerpt"><PlayIcon /></button>
      </div>}
      {status === "error" && <div className="sur-player__cover sur-player__cover--error" role="alert">
        <span className="sur-player__error-symbol" aria-hidden="true">!</span>
        <strong>Embedded playback unavailable</strong>
        <span>{playerError?.message}</span>
        {playerError?.recoverable && <button type="button" className="sur-player__retry" onClick={() => setLoadAttempt((value) => value + 1)}>Retry embedded player</button>}
        <a href={sourceUrl} target="_blank" rel="noreferrer">Open this moment at the source ↗</a>
      </div>}
      {interactive && <button
        type="button"
        className="sur-player__playback-shield"
        onClick={togglePlayback}
        aria-label={active ? "Pause video" : status === "ended" ? "Replay video excerpt" : "Play video"}
      />}
    </div>

    <div className={`sur-player__transport${showReplayControl ? "" : " sur-player__transport--no-replay"}`}>
      <button type="button" className="sur-player__transport-primary" onClick={togglePlayback} disabled={disabled}
        aria-label={active ? "Pause excerpt" : status === "ended" ? "Replay excerpt" : "Play excerpt"}>
        <PlayIcon pause={active} />
      </button>
      {showReplayControl && <button type="button" className="sur-player__transport-secondary" onClick={replay}
        disabled={navigationDisabled} aria-label="Replay from excerpt start">
        <RepeatIcon />
      </button>}
      <div className={`sur-player__timeline${open ? " sur-player__timeline--sections" : ""}`}>
        {open && <div className="sur-player__sections" aria-hidden="true">
          {sections.filter(({ share }) => share > 0).map(({ name, share }) => <span
            key={name} className={`sur-player__section sur-player__section--${name}`}
            style={{ flexGrow: share }}
          >{share >= NAME_FITS[name] && <span>{labels[name]}</span>}</span>)}
        </div>}
        <input className="sur-player__range" type="range" min="0" max={duration} step="0.1"
          value={relativeCurrent} onChange={(event) => seek(Number(event.target.value))}
          disabled={navigationDisabled} aria-label="Excerpt position"
          style={{ "--sur-player-progress": progress } as CSSProperties} />
      </div>
      <div className="sur-player__transport-footer">
        <div className="sur-player__time-row">
          <span>{formatClock(relativeCurrent)} <small>/ {formatClock(duration)}</small></span>
          {status === "buffering" && <span className="sur-player__buffering"><i />Buffering</span>}
        </div>
        <div className="sur-player__speed-controls" role="group" aria-label="Playback speed shortcuts">
          {PLAYBACK_RATE_PRESETS.map((rate) => <button
            type="button"
            className="sur-player__speed-preset"
            key={rate}
            disabled={disabled || !availablePlaybackRates.includes(rate)}
            aria-label={`Set playback speed to ${playbackRateLabel(rate)}`}
            aria-pressed={effectivePlaybackRate === rate}
            onClick={() => choosePlaybackRate(rate)}
          >{playbackRateLabel(rate)}</button>)}
          <select
            className="sur-player__speed-select"
            aria-label="Playback speed"
            disabled={disabled}
            value={effectivePlaybackRate}
            onChange={(event) => {
              const rate = Number(event.target.value);
              if (isPlaybackRate(rate)) choosePlaybackRate(rate);
            }}
          >
            {availablePlaybackRates.map((rate) => <option key={rate} value={rate}>{playbackRateLabel(rate)}</option>)}
          </select>
        </div>
      </div>
    </div>

    <div className="sur-player__copy" onClick={() => setPinnedAlignment(null)}>
      {open && before && <ContextSection context={before} name={labels.before} playFrom={labels.playFrom}
        currentTime={current} disabled={disabled} onPlay={() => playSection("before")} />}
      <div className={`sur-player__clip-text${open ? " sur-player__clip-text--section" : ""}`}>
        {open && <SectionHeading name={labels.clip} playFrom={labels.playFrom} disabled={disabled}
          onPlay={() => playSection("clip")} />}
        <p className="sur-player__source-text">
          {alignmentGraph ? <GraphLine
            text={text} tokens={alignmentGraph.source_tokens} side="source"
            selected={graphSelection.source} playback={new Set()} timing={timing}
            currentTime={current} match={match}
            onEnter={(side, id) => setHoveredAlignment({ side, id })}
            onLeave={() => setHoveredAlignment(null)}
            onPin={(side, id) => setPinnedAlignment((value) => value?.side === side && value.id === id ? null : { side, id })}
          /> : <ProgressiveSourceText text={text} match={match} timing={timing} currentTime={current} />}
        </p>
        {targetLanguage && (targetText || translationStatus !== "not_requested") && <div
          className="sur-player__translation"
          lang={targetLanguage}
          aria-live="polite"
          data-provenance={translationProvenance || undefined}
        >
          {targetText ? <p className="sur-player__target-text">
            {translationProvenance !== "authored_track" && alignmentGraph
              ? <GraphLine
                text={targetText} tokens={alignmentGraph.target_tokens} side="target"
                selected={graphSelection.target} playback={playbackTargetIds} timing={timing}
                currentTime={current} onEnter={(side, id) => setHoveredAlignment({ side, id })}
                onLeave={() => setHoveredAlignment(null)}
                onPin={(side, id) => setPinnedAlignment((value) => value?.side === side && value.id === id ? null : { side, id })}
              />
              : translationProvenance !== "authored_track" && alignmentGroups?.length
                ? <ProgressiveTargetText sourceText={text} text={targetText} groups={alignmentGroups} timing={timing} currentTime={current} />
                : targetText}
            {translationStatus === "complete" && alignmentStatus === "failed" && onTranslationRetry && !alignmentGraph && translationProvenance !== "authored_track" && <button
              type="button" className="sur-player__translation-retry"
              onClick={(event) => { event.stopPropagation(); onTranslationRetry(targetLanguage); }}
              aria-label="Retry translation links"
            ><RepeatIcon /></button>}
          </p> : (translationStatus === "queued" || translationStatus === "running") ? <p className="sur-player__translation-status">
            Translating… {onTranslationCancel && <button type="button" onClick={onTranslationCancel}>Cancel</button>}
          </p> : <p className="sur-player__translation-status">
            {translationStatus === "unavailable" ? "Translation is unavailable." : "Translation could not be loaded."}
            {translationStatus === "failed" && onTranslationRetry && <button
              type="button" className="sur-player__translation-retry"
              onClick={() => onTranslationRetry(targetLanguage)} aria-label="Retry translation"
            ><RepeatIcon /></button>}
          </p>}
        </div>}
      </div>
      {open && after && <ContextSection context={after} name={labels.after} playFrom={labels.playFrom}
        currentTime={current} disabled={disabled} onPlay={() => playSection("after")} />}
      {hasContext && <button type="button" className="sur-player__context-toggle" onClick={toggleContext}
        aria-expanded={open} aria-keyshortcuts="C"><ContextIcon />{open ? labels.close : labels.open}</button>}
      <div className="sur-player__source-line">
        <span>{clip.video.channel}</span>
        {!blind && "rank" in clip && <span className="sur-player__evaluation-meta">Rank {clip.rank} · Score {clip.score.toFixed(3)}</span>}
        <a href={sourceUrl} target="_blank" rel="noreferrer">{formatClock(clip.clip_start)} at source ↗</a>
      </div>
    </div>
  </article>;
}

export default SpeechClipPlayer;
