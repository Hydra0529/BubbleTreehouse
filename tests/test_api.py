import asyncio
from uuid import uuid4

import httpx
import pytest

from app.main import create_app
from app.service import ChatService, trim_history


def run(scenario):
    asyncio.run(scenario())


async def client_for(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def identity(client):
    response = await client.post("/v1/demo/session")
    assert response.status_code == 201
    return {"Authorization": "Bearer " + response.json()["token"]}


async def conversation(client, headers):
    response = await client.post("/v1/conversations", headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


def test_chat_history_retry_and_persistence(tmp_path):
    async def scenario():
        db = str(tmp_path / "store.sqlite3")
        app = create_app(db)
        async with await client_for(app) as client:
            headers = await identity(client)
            cid = await conversation(client, headers)
            request = {"conversation_id": cid, "request_id": str(uuid4()), "message": "我最近很焦虑"}
            response = await client.post("/v1/chat", json=request, headers=headers)
            assert response.status_code == 200
            assert response.json()["emotion"] == "anxious"
            assert response.json()["emotion_source"] == "rules_v2"
            repeated = await client.post("/v1/chat", json=request, headers=headers)
            assert repeated.json() == response.json()
            history = (await client.get("/v1/conversations/" + cid, headers=headers)).json()
            assert [m["role"] for m in history["messages"]] == ["user", "assistant"]
            request["message"] = "换了内容"
            assert (await client.post("/v1/chat", json=request, headers=headers)).status_code == 409
            second = {"conversation_id": cid, "request_id": str(uuid4()), "message": "你能继续听我说吗"}
            result = await client.post("/v1/chat", json=second, headers=headers)
            assert "接着刚才" in result.json()["reply"]
        async with await client_for(create_app(db)) as restarted:
            saved = await restarted.get("/v1/conversations/" + cid, headers=headers)
            assert len(saved.json()["messages"]) == 4
            assert (await restarted.delete("/v1/conversations/" + cid, headers=headers)).status_code == 204
            assert (await restarted.get("/v1/conversations/" + cid, headers=headers)).status_code == 404
    run(scenario)


def test_device_isolation_and_validation(tmp_path):
    async def scenario():
        async with await client_for(create_app(str(tmp_path / "db"))) as client:
            assert (await client.get("/v1/conversations")).status_code == 401
            a, b = await identity(client), await identity(client)
            cid = await conversation(client, a)
            assert (await client.get("/v1/conversations", headers=b)).json()["items"] == []
            assert (await client.get("/v1/conversations/" + cid, headers=b)).status_code == 404
            assert (await client.delete("/v1/conversations/" + cid, headers=b)).status_code == 404
            for message in ("", "   ", "x" * 2001):
                payload = {"message": message, "conversation_id": cid, "request_id": str(uuid4())}
                assert (await client.post("/v1/chat", json=payload, headers=a)).status_code == 422
            assert (await client.get("/v1/conversations/not-a-uuid", headers=a)).status_code == 422
    run(scenario)


def test_corrected_emotions_reach_api_and_history_does_not_override_current_message(tmp_path):
    async def scenario():
        async with await client_for(create_app(str(tmp_path / "emotion.sqlite3"))) as client:
            headers = await identity(client)
            cid = await conversation(client, headers)
            for text, expected in [
                ("我很开心", "happy"),
                ("我不难过，也不焦虑，现在很平静。", "neutral"),
                ("我不想麻烦别人。", "neutral"),
                ("我手心冒汗、坐立不安。", "anxious"),
            ]:
                result = await client.post("/v1/chat", headers=headers, json={
                    "conversation_id": cid, "request_id": str(uuid4()), "message": text})
                assert result.status_code == 200
                assert result.json()["emotion"] == expected
                assert result.json()["emotion_source"] == "rules_v2"
            history = (await client.get("/v1/conversations/" + cid, headers=headers)).json()
            assert len(history["messages"]) == 8
    run(scenario)


def test_crisis_and_model_failure_do_not_expose_private_details(tmp_path):
    class Failing(ChatService):
        def reply(self, *args):
            raise RuntimeError("secret-upstream-key")

    async def scenario():
        app = create_app(str(tmp_path / "db"), Failing())
        async with await client_for(app) as client:
            headers = await identity(client)
            cid = await conversation(client, headers)
            payload = {"message": "压力很大", "conversation_id": cid, "request_id": str(uuid4())}
            response = await client.post("/v1/chat", json=payload, headers=headers)
            assert response.status_code == 503 and "secret" not in response.text
            assert (await client.get("/v1/conversations/" + cid, headers=headers)).json()["messages"] == []
        result = ChatService().reply("我不想活了")
        assert result.crisis and "急救" in result.text
    run(scenario)


def test_trim_whole_pairs_and_config_fail_closed():
    history = [{"role": role, "content": str(i) * 10} for i in range(8) for role in ("user", "assistant")]
    selected = trim_history(history, char_budget=45)
    assert len(selected) == 4 and selected[0]["role"] == "user"
    assert selected == history[-4:]
    with pytest.raises(ValueError):
        ChatService("remote")
    with pytest.raises(ValueError):
        ChatService("unknown")
