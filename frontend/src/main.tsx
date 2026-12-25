import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import "leaflet/dist/leaflet.css";
import "./styles/global.css";

const root = document.getElementById("root");
if (!root) {
  throw new Error("Root element is missing");
}

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

if (import.meta.env.PROD) {
  void import("virtual:pwa-register").then(({ registerSW }) => {
    registerSW({ immediate: true });
  });
}
