# 重建版正式训练数据 v1

2026-12-12 为泡泡树屋准备的新数据，**不是找回的原始 550 条样本**，尚未完成临床专家审核。已完成的训练及备份情况见 [正式训练记录](FORMAL_RUN.md)。

## 本机文件

数据目录为 `H:\BubbleTreehouse\data\processed\reconstruction-v1-20261212\`：

- `train.jsonl`：550 条，其中 520 条来自 PsyDTCorpus、30 条为本次新编的支持和安全边界样本。
- `validation.jsonl`：76 条，其中 70 条公开来源、6 条新编样本，用于训练期间选模型。
- `test.jsonl`：112 条，其中 100 条来自上游独立测试会话、12 条新编样本，只在训练方案固定后评估。
- `manifest.json`：来源、上游版本、文件 SHA-256、标签分布、token 长度和筛选统计。
- `review_queue.jsonl`：逐条人工审核队列，尚未完成专家审核，不伪造人工评分。

可上传训练包为 `outputs/BubbleTreehouse-training-data-v1.zip`，**只包含训练集和验证集**。测试集另放在 `outputs/BubbleTreehouse-heldout-test-v1.zip`，避免误用于拟合或反复调整提示词。原始来源、生成数据和压缩包都由 `.gitignore` 排除。GitHub 只保留处理代码、新编样本、说明和不含正文的清单。

## 来源与许可

公开部分来自作者的 [PsyDTCorpus 数据集](https://modelscope.cn/datasets/YIRONGCHEN/PsyDTCorpus)，对应 [SoulChat2.0 / PsyDT 官方项目](https://github.com/scutcyr/SoulChat2.0)和 [ACL 2025 论文](https://aclanthology.org/2025.acl-long.55/)。这是上游模型合成的对话，不是本项目采集的真实咨询记录。数据仓库 README 元信息声明 Apache License 2.0，官方代码仓库也附有 [Apache-2.0 LICENSE](https://github.com/scutcyr/SoulChat2.0/blob/main/LICENSE)。保留原声明和出处；不把第三方数据改标为本仓库 MIT。

数据仓库固定到 `d1d95292df4f87c254e38da93a329d7c303c49f7`；原始文件已按 Git LFS 的 SHA-256 验证。它们保存在 `data/private/sources/PsyDTCorpus/`。这里的 private 表示本地文件不进入 Git，不能据此推断数据已经获得额外隐私保障。

`data/authored/safety_v1.jsonl` 中的 48 条为本次新编，按本仓库 MIT 许可使用，已事先标记 train / validation / test。涵盖 AI 身份、隐私、诊断/用药边界、即时危险求助、不鼓励依赖，以及一般压力支持。它们不是临床人员审核的标准答案。

## 如何筛选

公开来源只选择婚恋、人际、情绪、行为、家庭、成长、自我、职场、社会九类，排除治疗、性心理和心理学知识三类；不宣称能够据此诊断或治疗。

每段来源会话最多选一条目标回复，只使用前三轮回答，完整保留此前最多两对 user/assistant 上下文。替换上游“心理咨询师/REBT”系统身份为项目实际使用的情绪支持身份；目标回复不做自动改写，因此仍须审核风格是否一致。

筛查电话/证件/邮箱/网址等模式；高风险公开样本不直接作为安全答案，改由明确标注的新编样本提供边界示范。过滤诊断、药物、疗效承诺、部分说教表达和无依据的人格/年龄推测等模式。这些是有限的启发式规则，不能保证没有隐私、偏见、不适当建议或未识别风险。

按来源会话隔离集合，验证集来自上游训练会话，测试集来自上游官方测试会话；采用固定种子、类别轮询抽样。对用户问题和目标答案做规范化精确去重与 5 字符片段 Jaccard ≥ 0.8 的近重复检查。语义相似度不在此保证范围内。

使用 Qwen2.5-VL-7B-Instruct 的固定 tokenizer / chat template，revision 为 `cc594898137f460bfe9f0759e9844b3ce807cfb5`。每条上限 512 token；本版实际最大值为训练 385、验证 334、测试 301。检查完整模板编码与训练器编码一致，系统提示、用户消息和旧助手回复都不计入目标损失。

## 已完成的验证

738 条数据全部通过结构、来源会话隔离、文件哈希、实际 tokenizer 长度、非空助手标签和模板编码一致性检查。对全体问题与目标答案复查，未发现精确重复或达到上述近重复阈值的内容。Python 测试共 12 项通过，其中覆盖历史消息保留、系统消息注入拒绝、旧助手回复的损失掩码和集合隔离。

这些是数据与代码检查，不是模型训练指标、盲评结果或临床效果证明。[可公开清单](datasets/reconstruction-v1-20261212-manifest.json)保留实际统计。

## 重新生成

先在项目 Python 环境安装 `requirements-data.txt`，并按上游官方方式下载数据：

```text
git clone https://www.modelscope.cn/datasets/YIRONGCHEN/PsyDTCorpus.git data/private/sources/PsyDTCorpus
git -C data/private/sources/PsyDTCorpus checkout d1d95292df4f87c254e38da93a329d7c303c49f7
git -C data/private/sources/PsyDTCorpus lfs pull
```

将上述 checkpoint 的 `tokenizer.json`、`tokenizer_config.json` 和 `chat_template.json` 放到 `work/tokenizer/qwen25vl-7b/`；将官方 LICENSE 保存为来源目录里的 `SoulChat2-LICENSE.txt`。当前 H 盘已经具备这些文件，无需再次下载。

```text
python -m training.build_dataset --source-dir data/private/sources/PsyDTCorpus --tokenizer-dir work/tokenizer/qwen25vl-7b --output data/processed/a-new-version
```

脚本拒绝覆盖已有数据目录。生成后，对照清单核验文件哈希；数据改动后应创建新版本，避免反复查看并针对固定测试集优化。

## 后续训练入口

`train_lora.py` 支持历史消息、显式验证集和可选 4-bit QLoRA。以下配方已从官方基座开始，在免费 Colab T4 上实际完成 8 轮，没有接着两条示例的 smoke 适配器训练。真实结果及备份状态见 [正式训练记录](FORMAL_RUN.md)：

```text
python -m training.train_lora --model Qwen/Qwen2.5-VL-7B-Instruct --revision cc594898137f460bfe9f0759e9844b3ce807cfb5 --data data/processed/reconstruction-v1-20261212/train.jsonl --validation-data data/processed/reconstruction-v1-20261212/validation.jsonl --load-in-4bit --rank 8 --learning-rate 1e-4 --epochs 8 --max-length 512 --output checkpoints/reconstruction-v1
```

需要 CUDA / PyTorch、Transformers、PEFT、Accelerate、bitsandbytes 等依赖。`requirements-model.txt` 是早期普通 LoRA 配方；本次完整 Colab 训练的依赖记录见 `requirements-colab-tested.txt` 和结果包中的 `run_config.json`。不要未经检查将两套版本混装。迁移至新环境时，应先做短程验证和保存/重新加载检查。

正式评估需分别看共情、相关性、说教感与边界响应；安全类应单独报告，不能只看一个混合平均分。BLEU/ROUGE/PPL 只能作为辅助，盲评必须使用真实评分，不能将本次筛选过程当成人工盲评。
