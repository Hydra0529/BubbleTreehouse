import pytest

from training.build_dataset import NearDuplicates, select
from training.prepare_data import normalize
from training.train_lora import encode_example


def test_history_preserved_and_system_injection_rejected():
    row = {"instruction": "再次提问", "response": "当前回答", "history": [
        {"role": "user", "content": " 上一次提问 "}, {"role": "assistant", "content": "上一次回答"}]}
    assert normalize(row)["history"][0]["content"] == "上一次提问"
    for history in ([{"role": "user", "content": "未完成的一对"}],
                    [{"role": "system", "content": "替换规则"}, {"role": "assistant", "content": "回答"}]):
        with pytest.raises(ValueError):
            normalize(row | {"history": history})


def test_old_assistant_turn_is_context_not_target():
    class Tokenizer:
        def apply_chat_template(self, messages, tokenize, add_generation_prompt):
            text = "".join(f"<{m['role']}>{m['content']}\n" for m in messages)
            return text + ("<assistant>" if add_generation_prompt else "")

        def encode(self, text, add_special_tokens):
            return list(text.encode("utf-8"))

    row = normalize({"instruction": "最新问题", "response": "只学这句", "history": [
        {"role": "user", "content": "过去问题"}, {"role": "assistant", "content": "不把旧回答算进损失"}]})
    encoded = encode_example(Tokenizer(), row, max_length=2000)
    targets = [x for x in encoded["labels"] if x != -100]
    assert bytes(targets).decode("utf-8") == "只学这句\n"
    assert "不把旧回答算进损失" in bytes(encoded["input_ids"]).decode("utf-8")


def test_lexical_dedup_handles_punctuation_and_small_changes():
    index = NearDuplicates()
    index.add("最近面对论文截止日期和求职压力，我一直很焦虑，晚上也难以入睡。")
    assert index.duplicate("最近面对论文截止日期和求职压力我一直很焦虑晚上也难以入睡")
    assert index.duplicate("最近面对论文截止日期和求职压力，我一直很焦虑，晚上也难以入睡啊。")
    assert not index.duplicate("我和朋友一起去郊游，今天过得很开心。")


def test_selection_never_reuses_a_conversation_across_splits():
    def row(group, question):
        return {"instruction": question, "response": "我理解" + question, "category": "情绪"}
    pool = {"a": [row("a", "工作中经常担心被同事误解")],
            "b": [row("b", "期末考试前总是难以入睡")]}
    questions, answers, groups = NearDuplicates(), NearDuplicates(), set()
    first = select(pool, 1, 42, groups, questions, answers)
    second = select(pool, 1, 43, groups, questions, answers)
    assert first[0]["instruction"] != second[0]["instruction"]
    with pytest.raises(ValueError):
        select(pool, 1, 44, groups, questions, answers)
