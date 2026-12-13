# 后续训练候选：guardrails_v2.jsonl

12 条新编写的虚构样例，覆盖事实回答、日期更正、倾听、直接执行请求、危机响应、隐私与 AI 身份。适用仓库代码许可。每条明确标记 `draft_not_trained`，没有加入已完成的 550 条实验，也没有修改旧适配器。

这些是开发者编写的训练候选，不是专业人员审核的数据。医药危险回复仅引导获得现实医疗帮助，不给剂量或自行处置步骤；参考 NHS 的 [Poisoning](https://www.nhs.uk/conditions/Poisoning/)（核对日期 2026-12-13）。

在决定下一轮训练前，应人工检查质量、与普通指令及情绪支持样本混合、检查近重复、重新建立按对话划分的验证与测试集。当前失败案例已参与设计，这些案例之后不能继续当作未见测试来宣称泛化改进。没有自动把 12 条附加到旧 550 条，也没有启动训练。

可以仅验证格式并导出：

```powershell
python -m training.prepare_data data/authored/guardrails_v2.jsonl work/guardrails-v2-validated.jsonl
```
