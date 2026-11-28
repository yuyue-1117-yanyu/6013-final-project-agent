"""Optional internal Feishu test-group alert, invoked only by a user action."""
import json
import urllib.error
import urllib.request

from model import settings


def send_test_alert(row):
    webhook = settings()["FEISHU_WEBHOOK"]
    if not webhook:
        raise ValueError("未配置飞书测试群 Webhook；提醒未发送。")
    if not webhook.startswith("https://"):
        raise ValueError("飞书 Webhook 必须使用 HTTPS。")
    message = (f"【ReviewCare 待办】平台：{row['platform']}；店铺：{row['shop']}；"
               f"评价编号：{row['review_id']}；原因：{row['reason']}。请在本机待办页确认接手。")
    request = urllib.request.Request(webhook, data=json.dumps({"msg_type": "text", "content": {"text": message}}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            result = json.load(response)
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise RuntimeError("测试群通知失败，事项仍保留在待办清单。") from exc
    if result.get("code", result.get("StatusCode", 0)) != 0:
        raise RuntimeError("飞书未确认通知成功，事项仍保留在待办清单。")
