from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.datastructures import UploadFile

from .auth import Authed, Db, require_csrf
from .importer import ImportConflict, store_games, summary
from .pgn import MAX_BYTES, PgnLimitError, parse_pgn

router = APIRouter()


async def _read_input(request: Request) -> str:
    """PGN text from a multipart upload (`file`), a form field (`text`) or JSON `{"text": ...}`."""
    ctype = request.headers.get("content-type", "")
    try:
        if ctype.startswith("application/json"):
            body: Any = await request.json()
            text = body.get("text", "") if isinstance(body, dict) else ""
            return text if isinstance(text, str) else ""
        form = await request.form(max_part_size=MAX_BYTES + 1)
    except Exception:
        raise HTTPException(400, "Send PGN as a file, a `text` field, or JSON") from None
    upload = form.get("file")
    if isinstance(upload, UploadFile):
        data = await upload.read(MAX_BYTES + 1)
        return data.decode("utf-8", errors="replace")
    text = form.get("text", "")
    return text if isinstance(text, str) else ""


@router.post("/imports/pgn", status_code=201)
async def import_pgn(
    request: Request, authed: Authed, _: Annotated[None, Depends(require_csrf)], db: Db
) -> dict[str, Any]:
    text = (await _read_input(request)).lstrip("﻿")
    try:
        parsed = parse_pgn(text)
    except PgnLimitError as e:
        raise HTTPException(413, str(e)) from None
    errors = [asdict(e) for e in parsed.errors]
    if not parsed.games:
        detail = "No PGN games found" if not errors else "No games could be imported"
        raise HTTPException(400, {"message": detail, "errors": errors})

    try:
        stored = await store_games(db, authed[0], parsed.games, "pgn")
    except ImportConflict:
        raise HTTPException(409, "Import conflicted with another import; try again") from None
    new, duplicates = stored.new, stored.duplicates
    return {
        "imported": [g.id for g in new],
        "duplicates": duplicates,
        "errors": errors,
        "summary": summary(len(new), duplicates, len(errors)),
    }
