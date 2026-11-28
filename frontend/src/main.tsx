import React from "react";
import { createRoot } from "react-dom/client";
import { App } from "./app/router";
import { mockMode } from "./api/client";
import "@fontsource/inter/latin-400.css";
import "@fontsource/inter/latin-500.css";
import "@fontsource/inter/latin-600.css";
import "@fontsource/jetbrains-mono/latin-400.css";
import "highlight.js/styles/github-dark.css";
import "./style.css";
async function start() {
  if (mockMode) {
    const { worker } = await import("./mocks/browser");
    await worker.start();
  }
  createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <App />
    </React.StrictMode>,
  );
}
void start();
