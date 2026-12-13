# 泡泡树屋 · Bubble Treehouse

基于 **Kotlin + XML / FastAPI / Qwen2.5-VL-7B / PEFT LoRA** 的情绪支持应用重建版。

> 根据原项目答辩材料与负责人回忆重新实现。原始代码、550 条训练样本及模型权重已经丢失。本仓库不包含原权重或历史实验结果。默认运行明确标注的规则演示；重建后的 550 条数据适配器已在免费 Colab 完成训练和推理检查，持续部署待 AutoDL 环境验证。

**[打开在线项目导览 →](https://hydra0529.github.io/BubbleTreehouse/)**　无需安装，直接浏览真实界面、训练记录和工程改进。

**继续了解：** [3 分钟导览](docs/REVIEWER_GUIDE.md) · [真实 App 界面](#应用界面) · [训练记录](docs/FORMAL_RUN.md) · [模型实测原文](docs/CAPABILITY_TEST_20261213.md) · [后端保护实现](docs/CONVERSATION_GUARDS.md)

原始适配器的 30 条提示词分类中正确 29 条，旧 App 规则为 13 条；[情绪标签修复](docs/EMOTION_LABELS.md)后两组各 30 条回归用例通过。随后增加[会话事实、安全与隐私保护](docs/CONVERSATION_GUARDS.md)，保留模型失败原文并区分后端回答来源。小样本与调试结果不代表临床效果或总体准确率，原适配器没有再次训练。

## 应用界面

保留实际截图的白底、紫色按钮和原泡泡树 Logo，以最新确认的左侧菜单为导航。
登录形式为无需密码的匿名演示入口。订阅入口显示未开放。

| 进入树屋 | 对话 | 导航 |
|---|---|---|
| ![演示入口](docs/screenshots/01-login.png) | ![多轮对话](docs/screenshots/02-chat.png) | ![侧边导航](docs/screenshots/03-menu.png) |

| 历史记录 | 个人中心 | 订阅规划 |
|---|---|---|
| ![后端历史](docs/screenshots/04-history.png) | ![个人中心](docs/screenshots/05-profile.png) | ![订阅规划](docs/screenshots/06-subscription.png) |

截图来自本重建版实际运行。默认演示回复不代表原模型效果。

## 第一版能做什么

- 进入后直接聊天，支持新建会话和多轮往返。
- 后端保存历史，按最近完整对话对拼接上下文，并设置长度预算。
- 提取当前会话中显式的岗位、日期与倾听偏好；直接回答事实回忆，支持日期更正。
- 支持语境规则的离线情绪参考、真实模型的独立情绪分类，以及危机语句优先响应。
- 历史记录可打开、继续与删除，服务重启后仍保留。
- 匿名设备令牌隔离演示会话，失败重试使用请求标识避免重复保存。
- Kotlin Coroutines 在后台执行网络请求，提供等待与失败提示。
- 可配置后端地址，预留直接模型及兼容接口两种接入方式。
- 风险优先路由、隐私边界固定说明，常见联系方式与证件信息先脱敏再写入新消息和模型输入。

真实账号、付费、日记、社区、多模态输入、临床测评和真人咨询转接均不属于当前已实现范围。

## 5 分钟运行后端

需要 Python 3.12 或 3.13，不需要 GPU、模型文件或第三方 API 密钥。

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
~~~

Linux/macOS 激活命令为 source .venv/bin/activate。默认数据库写到 work/treehouse.sqlite3，仅保存在本地。

## 安装或构建 Android App

在 Android Studio 打开 android/，选择 JDK 17 或 21、Android SDK 35。
也可使用随仓库提供的 Gradle Wrapper：

~~~powershell
cd android
.\gradlew.bat assembleDebug
~~~

APK 位于 android/app/build/outputs/apk/debug/app-debug.apk。
GitHub Actions 在代码更新时构建并上传 APK artifact。[重建演示版 Release](https://github.com/Hydra0529/BubbleTreehouse/releases/tag/v1.0.0-reconstructed)提供调试 APK 和校验文件。APK 需要自行连接后端，不是离线模型应用。
Linux/macOS 使用 bash ./gradlew assembleDebug。

连接本机服务：

- Android 模拟器：登录页填 http://10.0.2.2:8000。
- 安卓真机 USB：开启 USB 调试，执行 adb reverse tcp:8000 tcp:8000，登录页填 http://127.0.0.1:8000。
- 远程部署：使用 HTTPS 或 SSH 隧道。第一版允许明文 HTTP 便于本地联调，不应直接暴露到公网。

App 依赖后端，不是离线模型应用。面试官可先阅读截图、源码和构建流程，无需下载 7B 权重。

## 架构

~~~mermaid
flowchart LR
    A["Kotlin + XML Android"] --> B["FastAPI"]
    B --> C["SQLite 会话与历史"]
    B --> D["情绪分类 / 安全规则"]
    B --> E{"推理模式"}
    E --> F["mock 规则演示"]
    E --> G["Qwen2.5-VL 直接推理"]
    E --> H["远程兼容接口"]
~~~

SQLite、匿名令牌、去重及自动化测试是本次重建新增工程实现，不代表原项目已经具备数据库账号系统。

目录：

~~~text
android/       Kotlin + XML App、Gradle Wrapper、设备流程测试
app/           FastAPI、会话存储、情绪/安全、模型适配
training/      数据验证、8 epoch LoRA 配方、权重合并
evaluation/    BLEU / ROUGE / PPL、盲评数据包
tests/         HTTP 流程、隔离、恢复、数据与训练标签测试
docs/          重建边界、AutoDL 指南、真实界面截图
scripts/       本机 H 盘启动、构建和环境脚本
~~~

## 训练与评估

负责人确认：原训练使用 Qwen2.5-VL-7B，Transformers + PEFT LoRA，
550 条开源及自构样本，阿里云 4×3090，8 epoch，rank 约 8–16，LR 约 1e-4–2e-4。
具体 checkpoint/revision、target modules、多卡策略与原始指标未恢复。

新配置以官方 Qwen/Qwen2.5-VL-7B-Instruct 为接入起点。VL 基座不意味着本 App 已实现图片理解。
训练脚本为单 GPU、纯文本、助手回答损失配方，有验证划分与日志配置。4-bit QLoRA 路径已在 Colab T4 完整实测，普通未量化 LoRA 路径仍待验证。

2026-12-11 已在免费 Colab T4 上另行通过 Qwen2.5-VL-7B 的两步 **4-bit QLoRA 最小验证**，峰值显存 8.58 GiB。仅使用两条新编示例，不能视为原项目训练复现或效果评估；普通 LoRA 完整配方仍待验证。实际记录与可重跑笔记本见 [Colab 验证](docs/COLAB.md)。

2026-12-12 已在免费 Colab T4 完成重建版 550 条数据的 8 轮 QLoRA，使用 76 条验证数据选择最佳检查点，112 条测试数据保持独立。最佳验证 loss 为 1.92246。数据来自 PsyDTCorpus 和明确标注的新编边界样本；来源与限制见 [数据说明](docs/DATASET.md)。所有本地文件统一保存在 H 盘；云端结果与本地备份状态见 [正式训练记录](docs/FORMAL_RUN.md)。

~~~powershell
python -m training.prepare_data data/samples/demo.jsonl work/validated-demo.jsonl
python -m evaluation.evaluate data/samples/evaluation_demo.jsonl
python -m pytest -q
~~~

示例数据只有两条新编写的格式演示，训练脚本会拒绝将它们当成正式训练数据。
自动评估采用中文字符/英文词 tokenization，输出 corpus BLEU-4、ROUGE-1、ROUGE-L。
BLEU/ROUGE 是文本重合度指标，不能证明共情、治疗效果或安全性。
PPL 的 GPU 计算与人工盲评工具参见 evaluation/ 和 [AutoDL 指南](docs/AUTODL.md)。

[官方模型卡](https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct)说明模型加载方式；
训练配置与重建选择见 [历史边界](docs/RECONSTRUCTION.md)。

## 安全与隐私边界

提供一般情绪支持，不替代心理诊断、治疗或紧急服务。
风险规则与脱敏仍可能漏判或误判，未经临床验证，不承诺识别完整性。读取旧历史会脱敏，但旧数据库原始行、WAL 与备份未被本次改写。
若有即时危险，应联系当地急救服务或可信赖的人，尽快获得现实中的陪伴。

消息保存在所连接的后端，演示身份令牌保存在 App 私有设置中。
没有账户恢复功能，卸载 App 或清理其数据可能失去访问旧历史的身份。
不要发送真实敏感咨询记录。数据库、模型权重、密钥和原始报告均不提交仓库。
公开部署前还需完整身份认证、限流、备份和隐私设计。

## 发布状态

已公开发布：[源码仓库](https://github.com/Hydra0529/BubbleTreehouse) · [在线项目导览](https://hydra0529.github.io/BubbleTreehouse/) · [调试 APK](https://github.com/Hydra0529/BubbleTreehouse/releases/tag/v1.0.0-reconstructed)。
面试官可直接查看真实截图、原模型失败及后端改进，不依赖常驻 GPU。在线导览是静态展示，真实模型常驻服务仍待部署。页面由 GitHub Pages 工作流从白名单目录构建，发布流程见 [GitHub 展示说明](docs/GITHUB_SHOWCASE.md)。
MIT 许可仅适用于仓库代码；原 Logo 属于原项目素材，外部模型与数据遵循各自许可。
