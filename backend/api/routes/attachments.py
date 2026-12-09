"""Files and folders you attach in a conversation (Phase 2). Processed on this PC only.
POST   /attachments                      multipart files (filename may carry a folder path); ?conversation_id=
GET    /conversations/{id}/attachments   the conversation's files with status and what was extracted
GET    /attachments/{id}                 one file's metadata
GET    /attachments/{id}/text            the text AURA extracted (what the model sees)
GET    /attachments/{id}/file            the original file
DELETE /attachments/{id}"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse

from backend.attachments.store import MAX_FILE

router = APIRouter(tags=["attachments"])


def _store(request: Request):
    st = request.app.state.container.attachments
    if st is None:
        raise HTTPException(409, "attachments are not available")
    return st


@router.post("/attachments")
async def upload(request: Request, files: list[UploadFile], conversation_id: str | None = None):
    st = _store(request)
    db = request.app.state.container.db
    if conversation_id and db.get_conversation(conversation_id) is None:
        raise HTTPException(404, "conversation not found")
    items = []
    for f in files:
        data = await f.read(MAX_FILE + 1)  # a larger file is recorded as skipped, not read in full
        items.append((f.filename or "file", data))
    try:
        res = st.add_many(items, conversation_id)
    except ValueError as exc:
        raise HTTPException(413, str(exc)) from exc
    s = res["summary"]
    db.log_activity("attachments.added", f"You attached {len(items)} file(s): {s['ready']} readable, "
                    f"{s['unsupported'] + s['error']} not readable, {s['skipped']} skipped",
                    detail={"upload_id": res["upload_id"], "conversation_id": conversation_id})
    return res


@router.get("/conversations/{conv_id}/attachments")
def list_for_conversation(conv_id: str, request: Request):
    return _store(request).list(conv_id)


def _get(request: Request, aid: str):
    a = _store(request).get(aid)
    if a is None:
        raise HTTPException(404, "attachment not found")
    return a


@router.get("/attachments/{aid}")
def get_one(aid: str, request: Request):
    return _get(request, aid)


@router.get("/attachments/{aid}/text", response_class=PlainTextResponse)
def text(aid: str, request: Request):
    _get(request, aid)
    return _store(request).text(aid)


@router.get("/attachments/{aid}/file")
def original(aid: str, request: Request):
    a = _get(request, aid)
    p = _store(request).original_path(aid)
    if p is None:
        raise HTTPException(404, "the original was not stored")
    return FileResponse(p, filename=a["name"])


@router.delete("/attachments/{aid}")
def delete(aid: str, request: Request):
    if not _store(request).delete(aid):
        raise HTTPException(404, "attachment not found")
    return {"ok": True}
