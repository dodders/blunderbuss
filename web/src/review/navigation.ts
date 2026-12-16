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

const NON_TEXT_INPUTS = new Set([
  "checkbox",
  "radio",
  "button",
  "submit",
  "reset",
  "range",
  "file",
]);

/** True when a key press is meant for a text field, so board shortcuts must not fire. Checkboxes
 *  and buttons keep focus after a click, and arrow keys should still step the board from them. */
export function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.tagName === "INPUT") {
    return !NON_TEXT_INPUTS.has((target as HTMLInputElement).type);
  }
  return target.tagName === "TEXTAREA" || target.tagName === "SELECT";
}
