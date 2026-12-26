import React from "react";
import ReactDOM from "react-dom/client";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/literata/400.css";
import "@fontsource/literata/600.css";
import "@spoken-usage-retrieval/react/styles.css";
import "./styles.css";
import App from "./App";
import { playableAddress } from "./address";

const address = playableAddress(window.location.href);
if (address) {
  window.location.replace(address);
} else {
  ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode><App /></React.StrictMode>
  );
}
