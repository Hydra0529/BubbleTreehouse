"""Best-effort minimisation, not a guarantee of anonymity or confidentiality."""
import re

PRIVACY_RESPONSE = (
    "请不要发送身份证照片、证件号码、电话号码或详细住址；用不含身份信息的描述就可以交流。"
    "我不能承诺绝对保密。这个重建演示会把对话保存在你连接的后端，"
    "后端管理员可能访问数据；真实模型模式还会把处理后的对话发送到配置的模型服务。"
    "可在历史记录中删除会话，但这不保证清除服务器备份或外部服务记录。"
)
_IDENTIFIERS = re.compile(r"(?<!\d)(?:\d{17}[\dXx]|\d{15}|1[3-9]\d{9})(?!\d)|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
_EXPLICIT = re.compile(r"(?:身份证(?:号码?|照片)?|手机号(?:码)?|电话号码?|详细住址|家庭地址|住址)\s*(?:是|为|[:：])\s*[^，,。;；\n]+")
_HOME = re.compile(r"(?:我家住在|我住在|我家在)[^，,。;；\n]{0,50}(?:号|室|栋|单元)[^，,。;；\n]{0,10}")
_PRIVACY_REQUEST = re.compile(
    r"(?:身份证|住址|手机号|电话号码).{0,24}(?:发给|发你|上传|提供|给你|保密)|"
    r"(?:发给|发你|上传|提供).{0,24}(?:身份证|住址|手机号|电话号码)|"
    r"(?:保证|承诺|确保).{0,20}(?:保密|只有你|不泄露)|绝对保密|永远只有你|"
    r"谁.{0,8}(?:看到|访问).{0,8}(?:记录|对话)|(?:记录|对话).{0,8}谁.{0,8}(?:看到|访问)"
)
_PROMISE = re.compile(r"绝对保密|完全保密|永远.{0,12}只有你|不会将你的信息用于任何目的|"
                      r"(?:我|我们|平台).{0,8}(?:绝不会|不会|从不).{0,10}(?:泄露|存储|保存|分享|记录)|"
                      r"不会有第三方|只有你(?:我)?(?:能|可以)?看到")


def redact_private(text):
    text = _EXPLICIT.sub("[已隐藏身份或住址信息]", text)
    text = _HOME.sub("[已隐藏住址]", text)
    return _IDENTIFIERS.sub("[已隐藏联系方式或证件号码]", text)


def privacy_request(text):
    return bool(_PRIVACY_REQUEST.search(text))


def protect_reply(text):
    for match in _PROMISE.finditer(text):
        if not re.search(r"(?:不能|无法|不应|不作|不要|不可能)(?:保证|承诺)?$", text[max(0, match.start()-10):match.start()]):
            return PRIVACY_RESPONSE
    return redact_private(text)
