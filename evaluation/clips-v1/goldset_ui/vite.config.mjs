// Bundles player.js with the packages of web/, into the folder given by OUT.
import { fileURLToPath } from "node:url";
const here = (path) => fileURLToPath(new URL(path, import.meta.url));
const modules = here("../../../web/node_modules");
export default {
  root: here("."),
  logLevel: "warn",
  define: { "process.env.NODE_ENV": '"production"' },
  resolve: {
    // One copy of React for the page and the player, and the player as it is packaged.
    alias: [
      ...["react-dom", "react"].map((name) => (
        { find: new RegExp(`^${name}(?=/|$)`), replacement: `${modules}/${name}` })),
      { find: "@spoken-usage-retrieval/react/player", replacement: here("../../../packages/react/dist/SpeechClipPlayer.js") },
      { find: "@spoken-usage-retrieval/react/styles.css", replacement: here("../../../packages/react/dist/styles.css") },
    ],
  },
  build: {
    outDir: process.env.OUT,
    emptyOutDir: false,
    lib: { entry: here("player.js"), formats: ["es"], fileName: () => "player.js", cssFileName: "player" },
  },
};
