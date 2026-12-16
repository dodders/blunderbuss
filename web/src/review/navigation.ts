export type Action = "next" | "prev" | "first" | "last" | "flip";

export function step(ply: number, total: number, action: Action): number {
  switch (action) {
    case "next":
      return Math.min(ply + 1, total);
    case "prev":
      return Math.max(ply - 1, 0);
    case "first":
      return 0;
    case "last":
      return total;
    default:
      return ply;
  }
}

const KEYS: Record<string, Action> = {
  ArrowRight: "next",
  ArrowLeft: "prev",
  Home: "first",
  End: "last",
  ArrowUp: "first",
  ArrowDown: "last",
  f: "flip",
  F: "flip",
};

export function actionForKey(
  key: string,
  mods: { shift: boolean },
): Action | null {
  if (mods.shift && key.startsWith("Arrow")) return null; // Shift+arrows are reserved for key moments
  return KEYS[key] ?? null;
}
