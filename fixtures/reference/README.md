# Reference set (phase 2 gate)

20 games with hand-labelled moves. The gate: our classification matches the label on at least
80% of labelled moves (PRD, success metrics).

Per game, two files with the same stem:

- `<name>.pgn`: the game.
- `<name>.labels.json`: `{"labels": {"<ply>": "<label>", ...}}`, plies 1-based (1 = White's first
  move). Only labelled plies are scored. Labels: `brilliant great best excellent good book
  inaccuracy mistake miss blunder forced`.

Games without a labels file are ignored. Until 20 labelled games exist, the CI gate test
(`server/tests/test_reference.py`) skips. Score locally with real Stockfish:

```
cd server && python -m app.reference            # standard depth 18
python -m app.reference ../fixtures/reference 14   # quick
```

It prints the agreement, the most common disagreements and each mismatching ply, and exits 1
below 80%. Use the mismatches to tune `Thresholds` in `app/classification.py`.
