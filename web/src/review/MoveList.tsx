import type { MoveInfo } from "./game";
import { LABELS } from "./review";

interface Props {
  moves: MoveInfo[];
  /** Number of plies played; 0 is the start position. */
  ply: number;
  onSelect: (ply: number) => void;
  /** Classification per ply (index 0 is ply 1); shown as a coloured mark after the move. */
  labels?: string[];
}

export default function MoveList({ moves, ply, onSelect, labels }: Props) {
  const rows: number[] = [];
  for (let i = 0; i < moves.length; i += 2) rows.push(i);
  const cell = (i: number) =>
    i < moves.length ? (
      <td>
        <button
          type="button"
          aria-current={ply === i + 1 ? "step" : undefined}
          onClick={() => onSelect(i + 1)}
          style={{
            fontWeight: ply === i + 1 ? 700 : 400,
            background: ply === i + 1 ? "#dbeafe" : "none",
          }}
        >
          {moves[i].san}
          {labels?.[i] && LABELS[labels[i]] && (
            <span
              title={LABELS[labels[i]].title}
              style={{ color: LABELS[labels[i]].color, marginLeft: 2 }}
            >
              {LABELS[labels[i]].symbol}
            </span>
          )}
        </button>
      </td>
    ) : (
      <td />
    );
  return (
    <table aria-label="Moves">
      <tbody>
        {rows.map((i) => (
          <tr key={i}>
            <td>{i / 2 + 1}.</td>
            {cell(i)}
            {cell(i + 1)}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
