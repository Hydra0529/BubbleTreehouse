# 面试官如何直观看到项目

准备了两个互补入口：GitHub README 的真实截图与 [3 分钟导览](REVIEWER_GUIDE.md)，以及 `showcase/` 静态交互导览。页面使用已有 Android 实际截图，点击浏览六个功能，并将原始模型失败与后端改进分开显示。没有伪装成在线模型聊天，也没有要求面试官先安装 APK。

当前状态：**本地验证完成，GitHub 仓库和 Pages 尚未公开发布**。GitHub 连接可识别账号，但本机 GitHub CLI 的凭据失效，需要重新登录才能推送。没有创建仓库、推送源代码或公开任何模型、数据库和原始答辩资料。

已准备 `outputs/github-review/BubbleTreehouse-source-review.zip` 与逐文件校验清单。它不含 Git 历史和被排除的私人文件，方便发布前审阅。可运行 `python scripts/prepare_github.py` 重新生成；已知令牌与私钥模式扫描通过不等于全面的隐私审计。

## 本地预览

本机可以双击项目根目录的 `打开项目导览.cmd`。它会重新构建展示材料并在本机打开浏览器，不启动训练或模型服务。

```powershell
python scripts/build_showcase.py
python -m http.server 8767 --bind 127.0.0.1 --directory outputs/showcase
```

然后访问 `http://127.0.0.1:8767`。生成目录只有白名单内的导览文件、六屏截图、公开报告和虚构测试结果，不含项目工作目录。页面不调用任何模型，不含表单、追踪脚本或外部字体；本地预览服务的访问日志仍保存在本机。

## GitHub Pages

GitHub 官方说明：Free 账户可在公开仓库使用 Pages。这里采用自定义 Actions 工作流发布静态文件，不需要 GPU；官方文档见 [Using custom workflows with GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)（2026-12-13 核对）。

恢复 GitHub 登录并完成公开文件审核后，将仓库推送到 `main`；在 Settings → Pages → Build and deployment 选择 GitHub Actions，然后运行 `Publish project tour`。工作流只上传 `outputs/showcase`，不会上传整个项目。

部署成功后使用 Actions 返回的实际网址，再把该网址加入 README、仓库 About 的 Website 与简历。没有部署成功前，不在材料中写一个猜测的可访问网址。

## 展示顺序

1. 六屏真实界面，说明 Kotlin/XML、联网调用、历史与导航流程。
2. 三个工程案例，区分原始适配器输出与固定安全路由、会话事实、隐私处理。
3. 实际训练配置、数据来源与 loss，及完整模型回复记录。
4. 原始项目、重建新增功能与未完成计划的边界。

可把调试 APK 放在未来的 GitHub Release，供愿意运行的人选择下载。APK 需要后端；没有常驻服务时，静态导览作为主要入口。当前没有发布 Release 或 APK 下载网址。
