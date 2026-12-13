# Colab 免费 GPU 验证记录

2026-12-11 使用免费 Colab Tesla T4 实际执行了 Qwen2.5-VL-7B 的纯文本 4-bit QLoRA 最小训练验证，没有开通付费服务。

[已执行的云端笔记本](https://colab.research.google.com/drive/19stAn5mrKunTU0yUoUvq3sdYuP3S7CCo)保留真实输出，沿用用户 Google 云端硬盘的访问权限，没有公开分享。

## 实际通过

- CUDA 前向与反向计算。
- 官方 `Qwen/Qwen2.5-VL-7B-Instruct` 权重下载及 NF4 4-bit 加载。
- 两条新编写的非私人示例，各执行一个优化步骤；rank=8、alpha=8、dropout=0.05、LR=1e-4，目标模块 q_proj / v_proj。
- 两步损失分别为 3.5264408588409424、3.5468149185180664；仅为有限数值检查，不代表效果提升。
- 训练后的贪心生成与适配器保存，适配器压缩包完整性校验。
- 峰值分配显存 8.58 GiB；含下载、加载、训练及生成的单元执行时间 248.5 秒。不是正式训练耗时估计。

机器显存 14.56 GiB，实际环境及 checkpoint revision 见 [原始数值记录](colab/2026-12-11-smoke-report.json)。

## 产物与限制

云端生成 `/content/BubbleTreehouse_Colab_smoke.zip`，包含适配器、processor 与报告，更新报告后的大小为 11,365,834 字节。2026-12-12 用户完成浏览器下载后，已在 H 盘验证 ZIP CRC、报告内容及两个适配器文件的 SHA-256，均与 Colab 实际记录一致。

- 压缩包：`outputs/BubbleTreehouse_Colab_smoke.zip`
- 已校验解压目录：`outputs/colab-smoke-20261211/adapter/`
- 压缩包 SHA-256：`7cff5ecd191011c7d07e0baa1868181230d5ac26d9feff032dadcc8f6809a155`
- [本地备份校验记录](colab/2026-12-12-backup-verification.json)

以上文件是新的两步验证适配器，不能作为正式训练完成的模型发布。云端运行时和内嵌下载链接的保留状态不作为备份依据。

本地 `training/colab_smoke.py` 根据实际执行代码整理，便于重跑；`training/colab_smoke.ipynb` 是同配方的便携笔记本，不是云端笔记本的原始导出，也不伪造执行输出。它默认仅执行两步示例验证。

这不是丢失的 550 条样本 / 8 epoch 实验复现，不是应用云端部署，没有完成适配器重新加载、权重合并、BLEU/ROUGE/PPL 或人工盲评。现有 `train_lora.py` 的普通 LoRA 配方仍未做完整 GPU 实测。本次使用 4-bit QLoRA 以适配免费 T4，不能等同于原来的 4×3090 普通 LoRA 训练。

## 再次运行

在 Colab 上传 `training/colab_smoke.ipynb`，选择 T4 GPU 后按顺序执行。免费 GPU 的分配与可用时长不保证固定。脚本仅从官方模型仓库下载公开权重，不需要 HF Token，不挂载个人云盘。

代码会安装缺失的 bitsandbytes；其他依赖沿用 Colab 环境。已经通过的版本记录在报告中，后续 Colab 更新若不兼容，应参考该记录调整，不能假定未来运行结果相同。

正式训练前，需要另行准备有来源与使用许可的数据，划分独立验证集和测试集，再运行较长训练与评估。两条示例不用于宣称心理咨询效果。

2026-12-12 已完成首版数据准备、编码检查和 550 条数据的 8 轮 QLoRA，见 [数据说明](DATASET.md)与 [正式训练记录](FORMAL_RUN.md)。独立测试与人工盲评尚未执行，正式结果的本地备份以运行记录标注的状态为准。
