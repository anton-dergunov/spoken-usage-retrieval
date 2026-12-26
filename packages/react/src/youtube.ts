export interface YouTubeStateEvent { data: number }

export interface YouTubePlayer {
  playVideo(): void;
  pauseVideo(): void;
  loadVideoById(options: { videoId: string; startSeconds: number; endSeconds?: number }): void;
  seekTo(seconds: number, allowSeekAhead: boolean): void;
  getCurrentTime(): number;
  getPlaybackRate(): number;
  getAvailablePlaybackRates(): number[];
  setPlaybackRate(rate: number): void;
  mute(): void;
  unMute(): void;
  setOption?(module: string, option: string, value: unknown): void;
  destroy(): void;
}

export interface YouTubeNamespace {
  Player: new (
    element: HTMLElement,
    options: {
      videoId: string;
      playerVars: Record<string, number | string>;
      events: {
        onReady(event: { target: YouTubePlayer }): void;
        onStateChange(event: YouTubeStateEvent): void;
        onPlaybackRateChange?(event: { data: number }): void;
        onError(event: { data: number }): void;
        onApiChange?(): void;
      };
    },
  ) => YouTubePlayer;
  PlayerState: {
    ENDED: number;
    PLAYING: number;
    PAUSED: number;
    BUFFERING: number;
  };
}

declare global {
  interface Window {
    YT?: YouTubeNamespace;
    onYouTubeIframeAPIReady?: () => void;
  }
}

let loading: Promise<YouTubeNamespace> | null = null;

export function loadYouTubeApi(): Promise<YouTubeNamespace> {
  if (window.YT?.Player) return Promise.resolve(window.YT);
  if (loading) return loading;
  loading = new Promise((resolve, reject) => {
    const previous = window.onYouTubeIframeAPIReady;
    window.onYouTubeIframeAPIReady = () => {
      previous?.();
      if (window.YT) resolve(window.YT);
      else reject(new Error("YouTube API loaded without a player"));
    };
    let script = document.querySelector<HTMLScriptElement>('script[src="https://www.youtube.com/iframe_api"]');
    if (!script) {
      script = document.createElement("script");
      script.src = "https://www.youtube.com/iframe_api";
      script.async = true;
      script.onerror = () => reject(new Error("Could not connect to YouTube"));
      document.head.appendChild(script);
    }
  });
  loading.catch(() => { loading = null; });
  return loading;
}

export type YouTubeApiLoader = () => Promise<YouTubeNamespace>;

/**
 * What to say when YouTube refuses to play a video here (errors 101 and 150).
 *
 * It gives the same answer when the uploader forbids embedding and, for some videos, when the page
 * was opened by IP address. The same videos play on a page opened by a host name.
 */
export function embedRefusalMessage(hostname: string): string {
  const isIpAddress = /^\d{1,3}(\.\d{1,3}){3}$/.test(hostname) || hostname.startsWith("[");
  return isIpAddress
    ? "YouTube does not play some videos on a page opened by IP address. Open this page by a host name instead."
    : "This video does not allow embedded playback.";
}
