import asyncio
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field, field_validator

from .service import ChatService
from .privacy import protect_reply, redact_private
from .storage import Store

DISCLAIMER = "提供一般情绪支持，不替代心理诊断、治疗或紧急服务。"


class ChatRequest(BaseModel):
    conversation_id: UUID
    request_id: UUID
    message: str = Field(min_length=1, max_length=2000)

    @field_validator("message")
    @classmethod
    def non_blank(cls, value):
        if not value.strip():
            raise ValueError("消息不能为空")
        return value.strip()


def create_app(db_path=None, service=None):
    service = service or ChatService(
        mode=os.getenv("CHAT_MODE", "mock"),
        model_path=os.getenv("MODEL_PATH"),
        base_url=os.getenv("MODEL_BASE_URL"),
        api_key=os.getenv("MODEL_API_KEY"),
        emotion_mode=os.getenv("EMOTION_MODE", "auto"))
    store = Store(db_path or os.getenv("DATABASE_PATH", str(Path("work") / "treehouse.sqlite3")))
    # Serialize mutations so retries cannot duplicate messages. Fine for a single-process demo.
    gate = asyncio.Lock()
    app = FastAPI(title="泡泡树屋", version="1.0.0")
    app.state.store = store
    app.state.service = service

    def owner(authorization: Annotated[str | None, Header()] = None):
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "请先进入演示")
        value = store.authenticate(authorization[7:])
        if not value:
            raise HTTPException(401, "演示身份已失效，请重新进入")
        return value

    def conversation(owner_id, conversation_id):
        result = store.get(owner_id, str(conversation_id))
        if result is None:
            raise HTTPException(404, "会话不存在")
        return result

    @app.get("/health")
    async def health():
        return {"status": "ok", "mode": service.mode, "version": "1.0.0", "disclaimer": DISCLAIMER}

    @app.post("/v1/demo/session", status_code=201)
    async def demo_session():
        return {"token": store.issue_token(), "display_name": "树屋访客", "account_type": "demo"}

    @app.get("/v1/conversations")
    async def conversations(owner_id=Depends(owner)):
        return {"items": store.list(owner_id)}

    @app.post("/v1/conversations", status_code=201)
    async def new_conversation(owner_id=Depends(owner)):
        async with gate:
            if len(store.list(owner_id)) >= 200:
                raise HTTPException(409, "演示会话已达上限，请清理历史记录")
            return store.create(owner_id)

    @app.get("/v1/conversations/{conversation_id}")
    async def get_conversation(conversation_id: UUID, owner_id=Depends(owner)):
        return conversation(owner_id, conversation_id)

    @app.delete("/v1/conversations/{conversation_id}", status_code=204)
    async def delete_conversation(conversation_id: UUID, owner_id=Depends(owner)):
        async with gate:
            if not store.delete(owner_id, str(conversation_id)):
                raise HTTPException(404, "会话不存在")

    @app.post("/v1/chat")
    async def chat(request: ChatRequest, owner_id=Depends(owner)):
        async with gate:
            current = conversation(owner_id, request.conversation_id)
            cid, rid = str(request.conversation_id), str(request.request_id)
            cached = store.previous(cid, rid)
            if cached:
                if cached["message"] != redact_private(request.message):
                    raise HTTPException(409, "同一请求标识不能用于不同消息")
                saved = json.loads(cached["payload"])
                saved["reply"] = protect_reply(saved["reply"])
                return saved
            if len(current["messages"]) >= 400:
                raise HTTPException(409, "此会话已达演示上限，请开启新对话")
            try:
                reply = await asyncio.to_thread(service.reply, request.message, current["messages"])
            except Exception:
                # Do not expose upstream credentials, paths, or conversation content.
                raise HTTPException(503, "模型暂时不可用，请稍后重试") from None
            payload = {
                "conversation_id": cid, "request_id": rid, "reply": reply.text,
                "emotion": reply.emotion, "crisis": reply.crisis,
                "emotion_source": reply.emotion_source,
                "response_source": reply.response_source,
                "mode": reply.mode, "disclaimer": DISCLAIMER,
            }
            store.save(cid, request.message, payload, rid)
            return payload
    return app


app = create_app()
