import { readFileSync } from "node:fs";
import { resolve } from "node:path";

// Pages serves public/_headers verbatim. Without COOP/COEP the Stockfish WASM
// engine loses SharedArrayBuffer and drops to one thread.
const headers = readFileSync(resolve(__dirname, "../public/_headers"), "utf8");

describe("public/_headers", () => {
  it("applies cross-origin isolation to every path", () => {
    expect(headers).toMatch(/^\/\*\s*$/m);
    expect(headers).toMatch(/Cross-Origin-Opener-Policy:\s*same-origin/);
    expect(headers).toMatch(/Cross-Origin-Embedder-Policy:\s*require-corp/);
  });
});
