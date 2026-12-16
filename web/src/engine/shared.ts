import { BrowserEngine, engineUrl } from "./engine";

let engine: BrowserEngine | null = null;

/** One engine per page, started on first use (the download is ~1.7 MB, so not before). */
export function getEngine(): BrowserEngine {
  engine ??= new BrowserEngine(
    engineUrl(window.crossOriginIsolated, import.meta.env.BASE_URL),
  );
  return engine;
}
