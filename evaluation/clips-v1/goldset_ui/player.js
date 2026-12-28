// The packaged player for a page without React: mount(node, onChange)(clip) shows a clip.
import { createElement } from "react";
import { createRoot } from "react-dom/client";
import { SpeechClipPlayer } from "@spoken-usage-retrieval/react/player";
import "@spoken-usage-retrieval/react/styles.css";

export function mount(node, onStatus) {
  const root = createRoot(node);
  return (clip) => root.render(createElement(SpeechClipPlayer, {
    key: clip.segment_id, clip, blind: true, onStatusChange: onStatus,
  }));
}
