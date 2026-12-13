# 550 条重建数据正式训练（2026-12-12）

已在免费 Colab Tesla T4 上完成 **8 epoch / 552 个优化步骤**，使用训练 550 条、验证 76 条，退出码为 0。112 条测试数据未上传、不参与拟合或检查点选择。这是本次重建的新实验，不是丢失的历史实验结果，也不代表临床效果。

[正式训练笔记本](https://colab.research.google.com/drive/1o1VVPdH7L4GkcOyebt7A1SXjTI_45KnZ)保存在用户原 Google 云端硬盘访问权限下，没有公开分享。

## 配方与实际结果

- 官方 `Qwen/Qwen2.5-VL-7B-Instruct`，revision `cc594898137f460bfe9f0759e9844b3ce807cfb5`，从基座重新开始，不加载两条示例的 smoke 适配器。
- NF4 4-bit，rank=8、alpha=8、dropout=0.05，q_proj / v_proj，LR=1e-4。
- batch size=1，梯度累积=8，上限 512 token，FP16，梯度检查点；每轮验证和保存，最后载入验证损失最低的适配器。
- UTC 2026-12-12 09:10:32 提交进程，10:24:24 结束（北京时间 17:10–18:24）。训练器报告耗时 4037.1397 秒，约 67.3 分钟，不含下载和初始化。
- 训练前验证 loss：`2.459559679031372`；最佳验证 loss：`1.9224568605422974`，来自第 6 轮的 `checkpoint-414`。8 轮结束后重新载入该检查点，最终验证得到相同值。
- 训练平均 loss：`1.8512947550718335`；峰值分配显存 `9.41 GiB`。
- 逐轮验证 loss 的界面舍入值：2.021、1.960、1.934、1.926、1.924、1.922、1.929、1.927。完整精度以结果包日志和状态为准。
- Python 12 项回归检查通过。2026-12-13 已完成适配器重新加载和小样本情绪/聊天推理，[完整记录](CAPABILITY_TEST_20261213.md)包含失败案例。112 条独立测试集的全面评估、BLEU/ROUGE/PPL、人工盲评和权重合并尚未另行完成。

## 结果位置

用户最终确认所有本地文件统一放在 `H:\BubbleTreehouse\training-results\formal-550-20261212\`。原 D 盘的三份提交/进度文件已迁回，逐文件 SHA-256 一致后删除 D 盘副本和空目录，迁移凭据为该目录的 `migration-receipt.json`。本次创建的 `D:\BubbleTreehouse` 已不存在。

**备份已完成并校验通过。** 完整 ZIP 已保存在上述 H 盘目录，并解压至 `export/`。ZIP 大小、SHA-256、全部 CRC、完成状态、8 轮/552 步、源数据哈希及 8 条逐轮验证记录均已核对。适配器包含 112 个 FP32 张量、2,523,136 个参数，结构完整，权重哈希与先前的两步 smoke 适配器不同。

`export/adapter_model.safetensors` 是最佳适配器权重，`export/result_summary.json` 是原始结果摘要，`export/events.jsonl` 是实际训练日志。[本地备份校验记录](experiments/formal-550-20261212-backup-verification.json)保留完整校验信息。

`launch-status.json` 标明当前 H 盘路径。原始云端状态及冻结提交包中的 D 盘路径是迁移前标注，保留为历史证据，不篡改运行记录；后续本地脚本默认已改为 H 盘。

云端工作目录为 `/content/bubbletreehouse_formal_20261212/`。训练器在 `results/` 写入 `run_config.json`、`events.jsonl`、`progress.json`、每轮 Trainer checkpoint、最终适配器和 `result_summary.json`。驱动在结束或可捕获的子进程失败后导出 `/content/BubbleTreehouse-formal-550-results.zip`，其中包含顶层适配器、日志、配置、数据清单和状态；不包含检查点中的优化器二进制文件。完整续训需另行备份完整 checkpoint。

Colab 无法直接写入 Windows H 盘。本次普通下载未返回可访问的本地路径，备用 data: 链接被浏览器协议规则拦截后已移除；用户通过 Colab 正常下载完成保存，随后进行了本地校验。备份不再依赖临时运行时继续存活。

结果包大小为 `11,507,298` 字节，SHA-256 为 `4d299498dfaacebe8679c87d46c2ee222c88f7cdddd6bfea41a9ce8009d4719d`，本机与 Colab 完全一致。适配器 SHA-256 为 `4b8a93a3098b63886679b692a8c035a5f10f07170e81b5f2d8a1bf6176b4bf61`。

## 提交包

`outputs/BubbleTreehouse-formal-job-20261212.zip` 的 SHA-256 为 `e6592e9ef52a7d2d863723caeb544038727e94656f30e2c5c59fcf8c57d8a7a8`，已在本机与 Colab 两端比对一致。

[从云端实际输出记录的结果](experiments/formal-550-20261212-observed.json)区分云端完成与本地备份状态。原始 550 条历史数据及旧实验结果仍未恢复。模型权重和整个 `training-results/` 目录已加入 Git 排除。
