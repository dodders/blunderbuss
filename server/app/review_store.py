from dataclasses import asdict

from sqlalchemy.ext.asyncio import AsyncSession

from .classification import DEFAULT_THRESHOLDS, Thresholds
from .evals import score_to_json
from .models import Review, ReviewMove
from .review import ReviewResult


async def save_review(
    db: AsyncSession,
    game_id: int,
    preset: str,
    engine_version: str,
    result: ReviewResult,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    review: Review | None = None,
) -> Review:
    """Write a finished review (and its moves) and mark it done."""
    if review is None:
        review = Review(game_id=game_id, preset=preset)
        db.add(review)
    review.engine_version = engine_version
    review.status = "done"
    review.accuracy_white = result.accuracy_white
    review.accuracy_black = result.accuracy_black
    review.thresholds_json = asdict(thresholds)
    await db.flush()
    db.add_all(
        ReviewMove(
            review_id=review.id,
            ply=m.ply,
            san=m.san,
            uci=m.uci,
            fen_before=m.fen_before,
            eval_before=score_to_json(m.eval_before),
            eval_after=score_to_json(m.eval_after),
            best_uci=m.best_uci,
            best_pv=m.best_pv,
            threat_pv=m.threat_pv,
            win_loss=m.win_loss,
            classification=m.classification,
            motifs=m.motifs,
            explanation=m.explanation,
            facts=m.facts,
        )
        for m in result.moves
    )
    await db.commit()
    return review
