import type { MoveInfo } from "./game";

interface Props {
  moves: MoveInfo[];
  /** Number of plies played; 0 is the start position. */
  ply: number;
  onSelect: (ply: number) => void;
}

export default function MoveList({ moves, ply, onSelect }: Props) {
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
