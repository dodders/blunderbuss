import { parseInfo, type EngineLine } from "./uci";

/** The slice of a Worker the engine needs, so tests can pass a fake. */
export interface EngineWorker {
  postMessage(message: string): void;
  terminate(): void;
  onmessage: ((e: { data: unknown }) => void) | null;
}

export type WorkerFactory = (url: string) => EngineWorker;

const defaultFactory: WorkerFactory = (url) =>
  new Worker(url) as unknown as EngineWorker;

/** Multi-threaded lite build when the page is cross-origin isolated, else single-threaded. */
export function engineUrl(isolated: boolean, base: string): string {
  return `${base}engine/stockfish-19-lite${isolated ? "" : "-single"}.js`;
}

/**
 * Stockfish running in a Web Worker: MultiPV 3, searching until told to stop. One position at a
 * time; `analyse` of a new position stops the previous search first.
 */
export class BrowserEngine {
  private worker: EngineWorker;
  private ready: Promise<void>;
  private turnWhite = true;
  private current = 0;
  private lines = new Map<number, EngineLine>();
  private onLines: ((lines: EngineLine[]) => void) | null = null;
  private resolveReady: (() => void) | null = null;
  private searching = false;
  private pending: string | null = null;

  constructor(url: string, factory: WorkerFactory = defaultFactory) {
    this.worker = factory(url);
    this.ready = new Promise((resolve) => (this.resolveReady = resolve));
    this.worker.onmessage = (e) => this.handle(String(e.data));
    this.worker.postMessage("uci");
  }

  private handle(line: string) {
    if (line === "uciok") {
      this.worker.postMessage("setoption name MultiPV value 3");
      this.worker.postMessage("isready");
    } else if (line === "readyok") {
      this.resolveReady?.();
      this.resolveReady = null;
    } else if (line.startsWith("bestmove")) {
      // The old search has ended; start the queued position, if any.
      this.searching = false;
      if (this.pending) {
        const fen = this.pending;
        this.pending = null;
        this.begin(fen);
      }
    } else {
      const parsed = parseInfo(line, this.turnWhite);
      if (parsed && this.searching && !this.pending) {
        this.lines.set(parsed.multipv, parsed);
        this.onLines?.(
          [...this.lines.values()].sort((a, b) => a.multipv - b.multipv),
        );
      }
    }
  }

  private begin(fen: string) {
    this.turnWhite = fen.split(" ")[1] !== "b";
    this.lines = new Map();
    this.searching = true;
    this.worker.postMessage(`position fen ${fen}`);
    this.worker.postMessage("go infinite");
  }

  /** Start analysing `fen`; `onLines` fires as the search deepens. */
  async analyse(
    fen: string,
    onLines: (lines: EngineLine[]) => void,
  ): Promise<void> {
    await this.ready;
    this.onLines = onLines;
    const id = ++this.current;
    if (this.searching) {
      this.pending = fen; // wait for the old search's `bestmove` before starting the next
      this.worker.postMessage("stop");
    } else if (id === this.current) {
      this.begin(fen);
    }
  }

  stop() {
    this.onLines = null;
    this.pending = null;
    if (this.searching) this.worker.postMessage("stop");
  }

  dispose() {
    this.stop();
    this.worker.terminate();
  }
}
