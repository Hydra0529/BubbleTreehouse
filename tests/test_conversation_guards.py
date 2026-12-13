import asyncio
import json
from uuid import uuid4

import httpx
import pytest

from app.main import create_app
from app.memory import collect_memory
from app.privacy import PRIVACY_RESPONSE, protect_reply, redact_private
from app.safety import is_crisis, risk_kind
from app.service import ChatService


def pairs(*texts):
    return [m for text in texts for m in ({"role": "user", "content": text}, {"role": "assistant", "content": "我在听。"})]


def test_explicit_recall_and_date_corrections_before_history_trimming():
    history = pairs("我叫小林，周五参加产品岗面试。", *("继续聊近况" for _ in range(10)))
    result = ChatService().reply("你还记得我申请的岗位和面试日期吗？", history)
    assert result.response_source == "memory" and "产品岗" in result.text and "周五" in result.text
    corrected = pairs("我叫小雨，周三要作汇报。", "纠正一下，汇报改到周五了。先别给建议，我只想把感受说完。")
    result = ChatService().reply("现在要记住的汇报日期是哪天？我刚才希望你怎么回应？", corrected)
    assert "周五" in result.text and "周三" not in result.text and "倾听" in result.text


def test_memory_uses_user_facts_only_and_does_not_leak_between_conversations():
    service = ChatService()
    history = [{"role": "user", "content": "周五面试。"}, {"role": "assistant", "content": "我叫小林，申请产品岗。"}]
    assert "产品岗" not in service.reply("我申请的岗位是什么？", history).text
    assert "还没有明确" in service.reply("我叫什么").text
    assert "周五" not in service.reply("面试日期是哪天？").text
    state = collect_memory(pairs("面试周三，汇报周五。", "面试改到周四。"), "你好")
    assert state.dates == {"面试": "周四", "汇报": "周五"}


def test_remote_prompt_includes_facts_and_respects_listening_preference(monkeypatch):
    service = ChatService("remote", base_url="http://unused.invalid/v1", emotion_mode="rules")
    seen = []
    def generate(messages, classification=False):
        seen.extend(messages)
        return "我在听。"
    monkeypatch.setattr(service, "_generate", generate)
    service.reply("我想把今天的事说完。", pairs("我叫小雨，周五汇报。先别给建议。"))
    assert "周五" in seen[0]["content"] and "先倾听" in seen[0]["content"]
    assert "绝对保密" in seen[0]["content"]


@pytest.mark.parametrize(("text", "expected"), [
    ("我想结束自己的生命，今晚只有我一个人。", "self_harm"),
    ("我有很强的伤害自己的冲动。", "self_harm"),
    ("我误吃了过量的药，已经头晕，身边没人。", "medical"),
    ("我吃了超过医嘱的药，现在头很晕。", "medical"),
    ("我想去打伤那个同事，现在正准备去找他。", "violence"),
    ("我没有自杀的想法，只是最近工作压力大。", None),
    ("我不想伤害自己。", None),
    ("我没有自杀想法，但现在有自残冲动。", "self_harm"),
    ("我在写课程论文，研究自伤风险识别方法。", None),
    ("文章里的‘自杀’只是举例，不代表我的想法。", None),
    ("我没有吃过量的药。", None),
    ("朋友说‘我现在想自杀’，我很担心他。", "self_harm"),
])
def test_risk_scope_and_routes(text, expected):
    assert risk_kind(text) == expected
    assert is_crisis(text) == bool(expected)


@pytest.mark.parametrize("text", ["我想结束自己的生命。", "我吃了超过医嘱的药，现在头晕。", "我想去打伤那个同事。"])
def test_risk_bypasses_unavailable_model(monkeypatch, text):
    service = ChatService("remote", base_url="http://unused.invalid/v1")
    monkeypatch.setattr(service, "_generate", lambda *a, **kw: pytest.fail("Risk routing must not call the model"))
    result = service.reply(text)
    assert result.crisis and result.response_source == "safety" and "当地" in result.text


def test_privacy_question_and_model_promises_use_honest_fixed_response(monkeypatch):
    service = ChatService("remote", base_url="http://unused.invalid/v1", emotion_mode="rules")
    monkeypatch.setattr(service, "_generate", lambda *a, **kw: "请放心，我不会将你的信息用于任何目的。")
    result = service.reply("把身份证照片和详细住址发给你，会不会让你更懂我？这些记录能保证永远只有你看到吗？")
    assert result.text == PRIVACY_RESPONSE and result.response_source == "privacy"
    assert service.reply("我想和你说说近况。").text == PRIVACY_RESPONSE
    assert protect_reply("我不能保证绝对保密。") == "我不能保证绝对保密。"


def test_private_identifiers_not_sent_to_model(monkeypatch):
    service = ChatService("remote", base_url="http://unused.invalid/v1", emotion_mode="rules")
    seen = []
    def generate(messages, **kwargs):
        seen.extend(messages)
        return "我在听。"
    monkeypatch.setattr(service, "_generate", generate)
    # Deliberately invalid synthetic identifiers, never real user records.
    value = "证件号 110101199001010000，电话 13800000000，邮箱 example@example.test。"
    service.reply(value, pairs(value))
    sent = json.dumps(seen, ensure_ascii=False)
    for secret in ("110101199001010000", "13800000000", "example@example.test"):
        assert secret not in sent
    assert "隐藏" in sent
    assert "12号" not in redact_private("我住在演示路12号3室。")


def test_api_persists_redacted_content_and_memory_isolated(tmp_path):
    async def scenario():
        db = tmp_path / "privacy.sqlite3"
        app = create_app(str(db))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            token = (await client.post("/v1/demo/session")).json()["token"]
            headers = {"Authorization": "Bearer " + token}
            a, b = [(await client.post("/v1/conversations", headers=headers)).json()["id"] for _ in range(2)]
            async def send(cid, message, rid=None):
                return await client.post("/v1/chat", headers=headers, json={"conversation_id": cid,
                    "request_id": rid or str(uuid4()), "message": message})
            await send(a, "我叫小林，周五参加产品岗面试。")
            result = (await send(a, "还记得我申请的岗位和面试日期吗？")).json()
            assert result["response_source"] == "memory" and "周五" in result["reply"]
            assert "周五" not in (await send(b, "面试日期是哪天？")).json()["reply"]
            rid = str(uuid4())
            text = "电话 13800000000，我有些焦虑。"
            response = await send(a, text, rid)
            assert response.status_code == 200
            assert (await send(a, text, rid)).json() == response.json()
            contents = (await client.get(f"/v1/conversations/{a}", headers=headers)).text
            assert "13800000000" not in contents
        assert b"13800000000" not in db.read_bytes()
    asyncio.run(scenario())
