import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.dashboard import overview
from app.core.config import settings
from app.core.database import engine
from app.services.auth import verify

router = APIRouter()


def snapshot(token: str) -> dict | None:
    with Session(engine()) as db:
        identity = verify(db, token, "access")
        return overview(db, identity[0]) if identity else None


@router.websocket("/api/v1/live")
async def live_updates(socket: WebSocket) -> None:
    if socket.headers.get("origin") not in settings().console_origins:
        await socket.close(code=1008)
        return
    await socket.accept()
    try:
        message = await asyncio.wait_for(socket.receive_json(), timeout=5)
        token = message.get("access_token") if isinstance(message, dict) else None
        if not isinstance(token, str) or len(token) > 2048:
            await socket.close(code=1008)
            return

        while True:
            state = await run_in_threadpool(snapshot, token)
            if state is None:
                await socket.close(code=1008)
                return
            await socket.send_json(state)
            try:
                await asyncio.wait_for(socket.receive_text(), timeout=10)
            except TimeoutError:
                continue
            await socket.close(code=1008)
            return
    except WebSocketDisconnect:
        return
    except (TimeoutError, ValueError):
        await socket.close(code=1008)
