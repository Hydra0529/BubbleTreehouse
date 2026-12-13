"""Text-only support conversations using a mock, Qwen VL checkpoint, or remote endpoint."""
from dataclasses import dataclass
from threading import Lock

import httpx

from .emotions import CLASSIFIER_PROMPT, classification_text, detect_emotion, parse_model_label
from .memory import collect_memory, memory_answer
from .privacy import PRIVACY_RESPONSE, privacy_request, protect_reply, redact_private
from .safety import crisis_response, risk_kind

SYSTEM_PROMPT = (
    "你叫泡泡，是泡泡树屋的情绪支持助手。先接住情绪，再给出温和具体的引导。"
    "不要诊断疾病、开药、承诺疗效或声称是真人咨询师。尊重用户边界，避免说教和依赖性表达。"
    "若有即时自伤风险，优先鼓励寻求现实中的陪伴与当地紧急帮助。"
)
RUNTIME_INSTRUCTIONS = (
    "优先完成用户明确提出的请求，不要用追问回避已经能够回答的问题。"
    "当用户要求练习时直接开始一个练习；只想倾听时先听，不强行列建议。"
    "明确自己是 AI 情绪支持助手，不冒充持证专业人员。"
    "不要索取证件、联系方式或详细住址，不承诺绝对保密。"
    "本演示的对话会保存在连接的后端，真实模型模式还会调用配置的模型服务。"
)


def trim_history(history, char_budget=6000, max_messages=12):
    """Keep recent whole user/assistant pairs. A token cap is also applied by the local model."""
    kept, used = [], 0
    for index in range(len(history) - 2, -1, -2):
        pair = history[index:index + 2]
        size = sum(len(m["content"]) for m in pair)
        if used + size > char_budget or len(kept) + 2 > max_messages:
            break
        kept = pair + kept
        used += size
    return kept


@dataclass
class Reply:
    text: str
    emotion: str
    crisis: bool
    mode: str
    emotion_source: str = "rules_v2"
    response_source: str = "model"


class ChatService:
    def __init__(self, mode="mock", model_path=None, base_url=None, api_key=None, emotion_mode="auto"):
        if mode not in ("mock", "remote", "local"):
            raise ValueError("CHAT_MODE must be mock, remote, or local")
        self.mode = mode
        if emotion_mode not in ("auto", "rules"):
            raise ValueError("EMOTION_MODE must be auto or rules")
        self.emotion_mode = emotion_mode
        self.model_path = model_path or "Qwen/Qwen2.5-VL-7B-Instruct"
        self.base_url = base_url
        self.api_key = api_key
        self.generation_lock = Lock()
        if mode == "remote" and not base_url:
            raise ValueError("MODEL_BASE_URL is required in remote mode")
        if mode == "local":
            import torch
            from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
            self.processor = AutoProcessor.from_pretrained(self.model_path)
            self.model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
                self.model_path, torch_dtype="auto", device_map="auto")
            self.model.eval()

    def reply(self, message, history=()):
        if kind := risk_kind(message):
            return Reply(crisis_response(kind), "crisis", True, self.mode, "safety", "safety")
        if privacy_request(message):
            return Reply(PRIVACY_RESPONSE, "neutral", False, self.mode, "rules_v2", "privacy")
        message = redact_private(message)
        history = [{"role": m["role"], "content": redact_private(m["content"])} for m in history]
        memory = collect_memory(history, message)
        emotion = detect_emotion(message)
        if answer := memory_answer(message, memory):
            return Reply(answer, emotion, False, self.mode, "rules_v2", "memory")
        history = trim_history(list(history))
        if self.mode == "mock":
            opening = {
                "sad": "听起来你有些难过，愿意说出来已经很不容易了。",
                "anxious": "我注意到你现在有不少压力，这种紧绷感会很消耗人。",
                "angry": "这件事似乎让你很委屈或生气，我在认真听。",
                "happy": "听到你有开心的事情，我也很愿意陪你分享。",
                "neutral": "谢谢你愿意和泡泡聊聊。",
            }[emotion]
            follow = "我们可以接着刚才的话题，先看看现在最需要被照顾的感受是什么。" if history else "如果愿意，可以从最近发生的一件事说起，你现在更想被倾听，还是一起想想办法？"
            if memory.preference == "先倾听，暂不给建议":
                follow = "我会先认真听你说，暂时不急着给建议。"
            return Reply(opening + follow, emotion, False, "mock", response_source="mock")
        messages = [{"role": "system", "content": SYSTEM_PROMPT + RUNTIME_INSTRUCTIONS + memory.prompt()},
                    *history, {"role": "user", "content": message}]
        generated = self._generate(messages)
        text = protect_reply(generated)
        source = "rules_v2"
        if self.emotion_mode == "auto":
            try:
                raw = self._generate([
                    {"role": "system", "content": CLASSIFIER_PROMPT},
                    {"role": "user", "content": classification_text(message)},
                ], classification=True)
                emotion = parse_model_label(raw)
                source = "model"
            except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, RuntimeError, OSError):
                # Classification is optional: preserve the valid chat reply and do not
                # log private text/credentials or pretend the fallback was a model result.
                source = "rules_fallback"
        return Reply(text, emotion, False, self.mode, source, "privacy" if text == PRIVACY_RESPONSE else "model")

    def _generate(self, messages, classification=False):
        max_tokens = 8 if classification else 384
        if self.mode == "remote":
            headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
            timeout = httpx.Timeout(10, connect=3) if classification else httpx.Timeout(90, connect=10)
            with httpx.Client(timeout=timeout, trust_env=False) as client:
                response = client.post(self.base_url.rstrip("/") + "/chat/completions", headers=headers,
                    json={"model": self.model_path, "messages": messages, "max_tokens": max_tokens,
                          "temperature": 0 if classification else 0.7})
                response.raise_for_status()
                text = response.json()["choices"][0]["message"]["content"]
        else:
            import torch
            # The historical application was text-only despite using a VL base model.
            converted = [{"role": m["role"], "content": [{"type": "text", "text": m["content"]}]} for m in messages]
            prompt = self.processor.apply_chat_template(converted, tokenize=False, add_generation_prompt=True)
            inputs = self.processor(text=[prompt], return_tensors="pt", truncation=True, max_length=4096).to(self.model.device)
            with self.generation_lock, torch.inference_mode():
                settings = {"max_new_tokens": max_tokens, "do_sample": not classification}
                if not classification:
                    settings["temperature"] = 0.7
                output = self.model.generate(**inputs, **settings)
            text = self.processor.batch_decode(output[:, inputs.input_ids.shape[1]:], skip_special_tokens=True)[0]
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Empty model response")
        return text.strip()
