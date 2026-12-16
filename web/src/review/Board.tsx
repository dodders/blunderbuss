import { Chessground } from "chessground";
import type { Api } from "chessground/api";
import type { DrawShape } from "chessground/draw";
import type { Key } from "chessground/types";
import "chessground/assets/chessground.base.css";
import "chessground/assets/chessground.brown.css";
import "chessground/assets/chessground.cburnett.css";
import { useEffect, useRef } from "react";

interface Props {
  fen: string;
  lastMove?: [Key, Key];
  orientation: "white" | "black";
  /** Arrows and badges drawn over the board. */
  shapes?: DrawShape[];
  /** Called with +1 / -1 when the wheel turns over the board. */
  onWheelStep?: (direction: 1 | -1) => void;
}

export default function Board({
  fen,
  lastMove,
  orientation,
  shapes,
  onWheelStep,
}: Props) {
  const el = useRef<HTMLDivElement>(null);
  const api = useRef<Api | null>(null);
  const wheel = useRef(onWheelStep);

  useEffect(() => {
    wheel.current = onWheelStep;
  }, [onWheelStep]);

  useEffect(() => {
    const node = el.current!;
    api.current = Chessground(node, {
      viewOnly: true,
      animation: { duration: 120 },
    });
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      wheel.current?.(e.deltaY > 0 ? 1 : -1);
    };
    node.addEventListener("wheel", onWheel, { passive: false });
    return () => {
      node.removeEventListener("wheel", onWheel);
      api.current?.destroy();
      api.current = null;
    };
  }, []);

  useEffect(() => {
    // `lastMove` is always passed (even undefined) so chessground clears a stale highlight.
    api.current?.set({ fen, lastMove, orientation });
  }, [fen, lastMove, orientation]);

  useEffect(() => {
    api.current?.setAutoShapes(shapes ?? []);
  }, [shapes]);

  return (
    <div style={{ width: "min(90vw, 560px)", aspectRatio: "1" }}>
      <div
        ref={el}
        data-testid="board"
        style={{ width: "100%", height: "100%" }}
      />
    </div>
  );
}
