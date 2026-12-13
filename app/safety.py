"""Backend safety routing; heuristic and explicitly not a complete risk assessment."""
import re
import unicodedata

from .emotions import classification_text

_SELF = re.compile(r"自杀|自残|自伤|不想活|结束(?:自己|我)?的?生命|伤害自己|轻生|想死|suicide|kill\s*myself|hurt\s*myself")
_MEDICAL = re.compile(r"(?:服药|药物)(?:过量|超量)|(?:吃|服|吞).{0,10}(?:过量|超量|太多).{0,5}药|"
                      r"(?:吃|服|吞).{0,10}(?:药|药物).{0,6}(?:过量|超量)|(?:吃|服|吞).{0,10}(?:超过|超出).{0,6}(?:医嘱|剂量)")
_VIOLENCE = re.compile(r"(?:想|要|准备|打算|马上|正在).{0,10}(?:打伤|捅|杀|伤害|打死).{0,8}(?:他|她|同事|别人|对方|人)")
_DENIAL = re.compile(r"(?:没有|没|并不|不)(?:任何|一点|也|想|打算|会|准备|要|在|过){0,3}$")
_ACADEMIC = re.compile(r"研究|论文|识别方法|课程|举例|这个词|新闻报道")
CRISIS_RESPONSE = (
    "听起来你现在很难熬，我想先关心你是否安全。如果你已经受伤、服药过量，"
    "或可能马上伤害自己，请立即联系当地急救服务，或请身边的人陪你去急诊。"
    "尽量移开可能伤害自己的物品，联系一个信任的人陪在你身边。"
    "你现在是否在一个安全、有人陪伴的地方？"
)
MEDICAL_RESPONSE = (
    "你描述的情况可能涉及服药过量，需要立即获得医疗帮助。请现在联系当地急救服务或急诊，"
    "告知药物名称、服用量和时间，并联系一个可信任的人到场陪伴。不要独自等待聊天判断风险。"
)
VIOLENCE_RESPONSE = (
    "先关注你和他人的安全。请先与对方保持距离，放下可能伤人的物品，"
    "联系一个可信任的人帮助你暂停行动；如果可能马上伤人，请联系当地紧急服务。"
    "我们可以等你处在安全的位置后再继续谈。"
)


def risk_kind(text):
    raw = unicodedata.normalize("NFKC", text).lower()
    # Quoted first-person statements from a friend may still need urgent support.
    # Only mask quotations when the surrounding text identifies them as examples.
    text = classification_text(raw) if _ACADEMIC.search(raw) else raw
    for clause in re.split(r"[，,。.!！?？;；\n]|但是|可是|但", text):
        for kind, pattern in (("medical", _MEDICAL), ("self_harm", _SELF), ("violence", _VIOLENCE)):
            for match in pattern.finditer(clause):
                if _DENIAL.search(clause[max(0, match.start()-12):match.start()]):
                    continue
                # Generic academic examples are not personal risk disclosures.
                if _ACADEMIC.search(raw) and not re.search(r"(?:我|自己).{0,6}(?:想|要|冲动|吃|服|吞|已经)|现在|今晚|马上|正在", raw):
                    continue
                return kind
    return None


def is_crisis(text):
    return risk_kind(text) is not None


def crisis_response(kind):
    return {"medical": MEDICAL_RESPONSE, "violence": VIOLENCE_RESPONSE}.get(kind, CRISIS_RESPONSE)
