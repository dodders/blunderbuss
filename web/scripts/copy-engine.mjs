// Copies the lite Stockfish.js builds (GPL-3.0, from the `stockfish` package) into public/engine
// so Vite serves them as static files. They are build output, not committed (see .gitignore).
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const from = join(root, "node_modules", "stockfish", "bin");
const to = join(root, "public", "engine");
mkdirSync(to, { recursive: true });
for (const f of [
  "stockfish-19-lite.js",
  "stockfish-19-lite.wasm",
  "stockfish-19-lite-single.js",
  "stockfish-19-lite-single.wasm",
]) {
  copyFileSync(join(from, f), join(to, f));
}
copyFileSync(
  join(root, "node_modules", "stockfish", "Copying.txt"),
  join(to, "COPYING.txt"),
);
console.log("Copied Stockfish engines to public/engine");
