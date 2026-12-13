# 以后接入 AutoDL

第一版无需服务器。下面是待实际 GPU 环境验证的操作起点。

1. 选择合适的 CUDA/PyTorch 镜像，在服务器克隆仓库并建立独立 Python 环境。
2. 安装 requirements.txt 与 requirements-model.txt。模型是 Qwen2.5-VL，不是纯文本 AutoModelForCausalLM。
3. 下载合法授权的 checkpoint 到数据盘，并记录准确 revision。原始 checkpoint 未恢复。
4. 在服务器启动直接模型后端：
   CHAT_MODE=local MODEL_PATH=/root/autodl-tmp/Qwen2.5-VL-7B-Instruct uvicorn app.main:app --host 127.0.0.1 --port 8000
5. 本地通过 SSH 隧道连接服务器端口。示例：
   ssh -L 8000:127.0.0.1:8000 用户名@服务器 -p SSH端口
   Android 模拟器继续使用 http://10.0.2.2:8000。真机 USB 使用 adb reverse tcp:8000 tcp:8000，再设置 http://127.0.0.1:8000。
6. 如另外部署兼容 /v1/chat/completions 的推理服务器，可让本地 FastAPI 使用 CHAT_MODE=remote。
   MODEL_BASE_URL 指向其 /v1 地址，MODEL_API_KEY 只放后端环境变量。
   用 SSH 隧道或可信 HTTPS 连接，不把模型密钥放进客户端。

## 训练与合并

python -m training.prepare_data source.jsonl work/train.jsonl
python -m training.train_lora --model /root/autodl-tmp/base --data work/train.jsonl --output checkpoints/lora --epochs 8 --rank 8
python -m training.merge_lora --base /root/autodl-tmp/base --adapter checkpoints/lora --output merged_model

原 550 条样本已丢失。仓库仅提供标注为新编写的演示样本，不能用它们复现原效果。
原 4×3090 的具体并行策略不明；当前配方以单 GPU 为起点，不宣称复现多卡训练。
8 epoch 是原历史信息，新实验仍需监控验证损失与人工样例，不能保证最优。

完成 GPU 实测后再记录设备、模型 revision、随机种子、数据许可、数据哈希、日志与评估结果。
