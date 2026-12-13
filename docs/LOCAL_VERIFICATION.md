# 第一版本地验证记录

日期：2026-11-30（Asia/Shanghai）

- 开发工具、独立 Python 环境、SDK、JDK、Gradle、IDE 及缓存位于 H 盘。
- Python：3.13（使用原有 H 盘 Anaconda 创建项目独立 venv）。
- Android：Gradle 8.9，AGP 8.7.3，Kotlin 2.0.21，compileSdk 35，targetSdk 34。
- targetSdk 34 用于独立安装的原型展示，不宣称满足 Google Play 当前上架要求。
- Android SDK 35 及测试镜像 Android 11 / API 30。
- 模拟器通过 AEHD 加速，使用软件图形渲染。

本地执行的构建与检查：
- assembleDebug
- lintDebug（无阻断错误）
- connectedDebugAndroidTest（1 个完整流程测试通过）
- python -m pytest -q（8 项通过）
- 数据导入与指标示例 CLI

截图来自实际测试设备。APK 为调试签名构建，仅用于源码展示和联调。
原始模型训练、GPU 推理、AutoDL、Docker 与远程 GitHub Actions 尚未在本版环境实测。
