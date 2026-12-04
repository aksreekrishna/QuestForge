import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter, Response
from fastapi.responses import StreamingResponse

from .. import repository as repo
from ..config import ENGINES
from ..deps import LlmUser, User
from ..errors import ApiError
from ..models import ChatReq, ChatSessionIn, ChatSessionOut, DeleteResult, MessageIn, MessageOut
from ..services.llm import sse, stream_events, stream_llm
from ..services.prompts import DEMO_CHAT, get_prompt
from ..services.safety import looks_like_injection
from .common import SSE_OK, errs

log = logging.getLogger("questforge.chat")
router = APIRouter(prefix="/api/v1", tags=["chat"], responses=errs(422, 429))
MAX_SESSION_MESSAGES = 200


def _check_engine(engine: str) -> None:
    if engine not in ENGINES:
        raise ApiError(422, "unknown_engine", f"Unknown engine. Choose one of: {', '.join(ENGINES)}")


def _system(engine: str) -> str:
    return get_prompt("code") + f"\n\nTarget engine: {engine}."


@router.post("/chat", summary="Stateless streamed code answer", responses={**SSE_OK, **errs(422, 429)})
async def stateless_chat(req: ChatReq, _user: LlmUser) -> StreamingResponse:
    _check_engine(req.engine)
    gen = stream_llm(
        _system(req.engine), [{"role": m.role, "content": m.content} for m in req.messages], DEMO_CHAT
    )
    return StreamingResponse(gen, media_type="text/event-stream")


@router.post(
    "/chat/sessions", status_code=201, response_model=ChatSessionOut, summary="Start a saved chat session"
)
async def create_session(body: ChatSessionIn, response: Response, user: User) -> dict[str, object]:
    _check_engine(body.engine)
    sid = repo.create_chat(user["id"], body.engine)
    response.headers["Location"] = f"/api/v1/chat/sessions/{sid}/messages"
    return repo.get_chat(user["id"], sid) or {}


@router.get(
    "/chat/sessions/{sid}/messages",
    response_model=list[MessageOut],
    summary="Chat history",
    responses=errs(404),
)
async def session_messages(sid: int, user: User) -> list[dict[str, str]]:
    if repo.get_chat(user["id"], sid) is None:
        raise ApiError(404, "session_not_found", "Chat session not found")
    return repo.get_messages(sid)


@router.post(
    "/chat/sessions/{sid}/messages",
    summary="Send a message and stream the reply (both are saved)",
    responses={**SSE_OK, **errs(404, 409, 422, 429)},
)
async def send_message(sid: int, body: MessageIn, user: LlmUser) -> StreamingResponse:
    chat = repo.get_chat(user["id"], sid)
    if chat is None:
        raise ApiError(404, "session_not_found", "Chat session not found")
    history = repo.get_messages(sid)
    if len(history) >= MAX_SESSION_MESSAGES:
        raise ApiError(409, "session_full", "This chat is full. Start a new session.")
    if looks_like_injection(body.content):  # flagged, not blocked: people may legitimately discuss prompts
        log.warning("Possible prompt injection in chat message (user %s)", user["id"])
    repo.add_message(sid, "user", body.content)
    msgs = [{"role": m["role"], "content": m["content"]} for m in history] + [
        {"role": "user", "content": body.content}
    ]

    async def gen() -> AsyncIterator[str]:
        parts: list[str] = []
        failed = False
        async for event, data in stream_events(_system(chat["engine"]), msgs, DEMO_CHAT):
            if event == "token":
                parts.append(data)
            elif event == "error":
                failed = True
            yield sse(event, data)
        if parts and not failed:  # a reply cut off by a disconnect or error is not saved
            repo.add_message(sid, "assistant", "".join(parts))

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.delete(
    "/chat/sessions/{sid}", response_model=DeleteResult, summary="Delete a chat session", responses=errs(404)
)
async def delete_session(sid: int, user: User) -> dict[str, int]:
    if not repo.purge_chat(user["id"], sid):
        raise ApiError(404, "session_not_found", "Chat session not found")
    return {"deleted": sid}
