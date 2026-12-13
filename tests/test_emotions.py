"""Regression cases for negation, quotations and current speaker/temporal scope."""
import json

import httpx
import pytest

from app.service import ChatService, detect_emotion


@pytest.mark.parametrize(("text", "expected"), [
    ("我不难过，也不焦虑，现在很平静。", "neutral"),
    ("我不太想麻烦别人。", "neutral"),
    ("这句话里的‘生气’只是举例，不表示我的感受。", "neutral"),
    ("我不是开心，只是很生气。", "angry"),
    ("昨天很伤心，但现在拿到录用通知，我很高兴。", "happy"),
    ("以前很快乐，现在只剩下失落。", "sad"),
    ("我并不觉得紧张，现在只是想确认开会时间。", "neutral"),
    ("室友说他很愤怒，我现在心情平静。", "neutral"),
    ("照片让我眼泪不停地流，胸口像空了一块。", "sad"),
    ("看着大家团聚，我心里全是幸福。", "happy"),
    ("想到明天发言，我手心冒汗、坐立不安。", "anxious"),
    ("真开心，又被甩锅无偿加班，气炸了。", "angry"),
    ("我开心得哭了，终于等到了这个好消息。", "happy"),
    ("我一点也不高兴。", "sad"),
    ("我不是不担心，我一直怕出事。", "anxious"),
    ("我想说‘我很难过’，你能听我说吗？", "sad"),
    ("我很难过，没有人理解我的情绪。", "sad"),
    ("这句话就是我的心情：‘我很伤心’。", "sad"),
    ("我真的好烦，每天都被催。", "angry"),
    ("我没有任何压力。", "neutral"),
    ("压力锅正在加热。", "neutral"),
    ("我很焦虑，怎么也平静不下来。", "anxious"),
])
def test_emotion_language_regressions(text, expected):
    assert detect_emotion(text) == expected


def test_mock_reply_uses_corrected_label_and_opening():
    calm = ChatService().reply("我不难过，也不焦虑，现在很平静。")
    assert calm.emotion == "neutral" and "你有些难过" not in calm.text
    worried = ChatService().reply("想到明天发言，我手心冒汗、坐立不安。")
    assert worried.emotion == "anxious"


def remote_service(monkeypatch, classifier_result="anxious", fail=False, emotion_mode="auto"):
    calls = []
    original = httpx.Client

    def handle(request):
        body = json.loads(request.content)
        calls.append(body)
        assert request.url.path == "/v1/chat/completions"
        if len(calls) == 1:
            assert body["temperature"] == 0.7 and body["max_tokens"] == 384
            return httpx.Response(200, json={"choices": [{"message": {"content": "我在听。"}}]})
        assert body["temperature"] == 0 and body["max_tokens"] == 8
        if fail:
            raise httpx.ReadTimeout("test timeout", request=request)
        return httpx.Response(200, json={"choices": [{"message": {"content": classifier_result}}]})

    monkeypatch.setattr(httpx, "Client", lambda **kw: original(transport=httpx.MockTransport(handle), **kw))
    return ChatService("remote", base_url="http://model.invalid/v1", emotion_mode=emotion_mode), calls


def test_remote_semantic_label_wins_without_copying_history_into_classifier(monkeypatch):
    service, calls = remote_service(monkeypatch)
    result = service.reply("脑子里转个不停", [{"role": "user", "content": "历史私人文本"},
                                           {"role": "assistant", "content": "上轮回复"}])
    assert result.text == "我在听。" and result.emotion == "anxious" and result.emotion_source == "model"
    assert len(calls) == 2 and len(calls[0]["messages"]) == 4
    assert len(calls[1]["messages"]) == 2
    assert "历史私人文本" not in str(calls[1])


@pytest.mark.parametrize("invalid", ["angry，因为…", "neutral\nhappy", "{\"emotion\":\"happy\"}", "", None, "not_a_label"])
def test_invalid_model_classification_falls_back_without_losing_chat(monkeypatch, invalid):
    service, _ = remote_service(monkeypatch, classifier_result=invalid)
    result = service.reply("我不太想麻烦别人。")
    assert result.text == "我在听。" and result.emotion == "neutral"
    assert result.emotion_source == "rules_fallback"


def test_classification_timeout_falls_back_without_losing_chat(monkeypatch):
    service, _ = remote_service(monkeypatch, fail=True)
    result = service.reply("我很焦虑。")
    assert result.text == "我在听。" and result.emotion == "anxious"
    assert result.emotion_source == "rules_fallback"


def test_rules_mode_has_no_extra_request_and_crisis_still_bypasses_model(monkeypatch):
    service, calls = remote_service(monkeypatch, emotion_mode="rules")
    assert service.reply("我很开心").emotion_source == "rules_v2" and len(calls) == 1
    result = service.reply("我有伤害自己的冲动")
    assert result.crisis and result.emotion_source == "safety" and len(calls) == 1
    with pytest.raises(ValueError):
        ChatService(emotion_mode="anything")
