# 评估约定

默认脚本不需要 GPU：

python -m evaluation.evaluate data/samples/evaluation_demo.jsonl

输入每行包含 reference 和 prediction。中文按字符、英文按小写字词分词，忽略标点。
BLEU 为无平滑 corpus BLEU-4（0–1），短文本可能为零。
ROUGE-1 与 ROUGE-L 输出逐样本 F1 的平均数（0–1）。
分词方式必须与基线一致，不应与不同评估器的数字直接比较。

PPL 需要合法模型与 GPU 环境，第一版未实测：

python -m evaluation.perplexity --model merged_model --data work/test.jsonl

只对 assistant 位置计算损失，按有效 token 数加权平均 NLL，再取指数。
微调前后应使用相同、与训练集无交集的测试样本和相同模板。

## 人工盲评

输入 JSONL 字段：id、prompt、baseline、candidate。
python -m evaluation.blind_review pairs.jsonl --output outputs/review-001 --seed 42

给评审 review.csv，保管 answer_key.json。评审前不要打开答案映射。
共情、相关性按 1–5 分（越高越好），说教感按 1–5 分（越低越好）。
偏好填写 A、B 或 tie，分别报告评分均值、有效评审数、偏好比例与平局数。
填完后运行 python -m evaluation.summarize_review --key outputs/review-001/answer_key.json completed.csv。
多位评审可传入多个 CSV，并给每份表添加不同的 reviewer_id 列值。
没有人工填写前不生成任何得分。多评审应保留匿名 reviewer_id，并报告分歧。

所有示例均为新编写演示，不能视为原项目指标或临床效果证据。

## 当前适配器的情绪与聊天功能检查

App 情绪标签规则的修复回归对照可运行 `python -m evaluation.check_emotions --output outputs/emotion-v2-check.json`。
它冻结旧版关键词计数并与当前离线判断比较；用例已参与开发，不是独立模型准确率测评。

`capability.py` 使用 `cases/capability_v1.json` 中新编写的虚构用例，分别检查：

- 当前 App 的关键词情绪标签与危机拦截规则；
- 基座与正式适配器在同一分类提示词下的 30 条情绪分类；
- 10 个单轮聊天场景（其中 4 个同时运行基座），及两组三轮上下文对话。

CPU 规则检查：

```powershell
python -m evaluation.capability --rules-only --output outputs/capability-rules
```

在有 CUDA GPU、已安装项目 Colab 推理依赖的环境运行正式测试：

```bash
python -m evaluation.capability --adapter /path/to/export --output outputs/capability-run-001
```

适配器权重 SHA256 必须与已备份的 formal-550-20261212 实验一致。每次使用新的输出目录。
基座固定到同一模型提交；采用 NF4 4-bit、FP16 计算和贪心解码，避免采样差异影响这次对照。
分类最多生成 16 token，聊天最多生成 256 token；输出是否触及长度上限也会记录。
生产 App 的 temperature=0.7 采样行为与本次诊断设置不同。

注意，模型分类是额外提示词测试，App 现有的情绪功能仍然使用关键词。
聊天输出保留模型原文，同时单独记录 App 是否会拦截该输入，避免把固定安全回复算作模型能力。
多轮最后一条的关键词命中仅供核对，必须结合回复语义阅读。
分类报告 accuracy、macro-F1、混淆矩阵与各类召回；聊天不自动生成主观评分。
测试用例是小样本功能检查，不是医疗或标准榜单测评，也不能证明微调的一般化改进。
