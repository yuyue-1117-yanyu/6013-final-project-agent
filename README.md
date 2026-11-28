# MINISO ReviewCare AI（课堂原型）

参考飞书《名创优品多平台图文评价智能体原型设计》制作的第一版主程序。界面参考 StoreFront AI Customer Review Agent 的功能布局，代码独立编写。

## 当前功能

- 中文 Streamlit 界面：评价处理、待办事项、反馈报告、平台设置。
- 评价录入与 CSV 导入；按平台、店铺、评价编号防重复。
- 规则演示分析：情绪、问题标签、紧急线索与回复草稿。
- 图片上传当前仅记录文件名，**不分析图像**；含图片评价转人工核对。
- SQLite 保存记录、草稿、发送状态和人工处理结果；没有真实平台发送功能。

## 启动

无需安装依赖的版本（推荐，使用 Python 3.9–3.12）：

```bash
python3 main.py
```

浏览器打开 `http://127.0.0.1:8501`。如已有 Streamlit，也可使用增强版界面：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Windows 将激活命令换为 `.venv\\Scripts\\activate`。启动后打开终端显示的本机地址。可用 `sample_reviews.csv` 试运行。记录保存在本地 `data/reviewcare.sqlite3`，不提交到 Git。

下一轮再接入真实图文模型、飞书测试群提醒与回复审核。平台评价的自动读取和发布需要对应授权与可用接口；本原型不会自动抓取或发布。

