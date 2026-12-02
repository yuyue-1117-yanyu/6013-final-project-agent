"""Deterministic checks before a reply is approved or simulated as sent."""
import re

ISSUE_TERMS = {
    "尺码与版型": ("尺码", "大小", "版型", "腰部"),
    "材质与做工": ("材质", "做工", "掉毛", "破洞", "标签"),
    "穿着不适": ("不适", "瘙痒", "刺挠", "皮肤", "穿着"),
    "包装完整性": ("包装", "外箱", "盒子", "纸箱"),
    "发货与取件": ("发货", "物流", "快递", "取件", "少发", "丰巢"),
    "赠品缺失": ("赠品",),
    "售后跟进": ("售后", "客服", "退款", "补发", "赔偿"),
    "性价比": ("价格", "性价比", "划算", "定价"),
}
PLATFORM_NAMES = {"淘宝/天猫": ("淘宝", "天猫"), "京东": ("京东",),
                  "抖音": ("抖音",), "小红书": ("小红书",)}


def check_reply(row, reply):
    """Return concrete reasons a reply needs manual revision."""
    reply = reply.strip()
    errors = []
    if not reply:
        return ["回复不能为空"]
    missing = [label for label in row["issues"].split("、") if label in ISSUE_TERMS
               and not any(term in reply for term in ISSUE_TERMS[label])]
    if missing:
        errors.append("未回应客户问题：" + "、".join(missing))
    if re.search(r"(?:保证|承诺|一定|立即|马上).{0,12}(?:退款|赔偿|补发)|(?:会|将|给您|为您|安排).{0,4}(?:退款|赔偿|补发)", reply):
        errors.append("包含未经核实的退款、赔偿或补发承诺")
    if re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)|[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}|(?:收货地址|详细地址)[:：]\s*\S{6,}|订单号[:：]?\s*[A-Z0-9-]{6,}", reply, re.I):
        errors.append("包含可能的个人信息或订单信息")
    other_platforms = [name for platform, names in PLATFORM_NAMES.items() if platform != row["platform"]
                       for name in names if name in reply]
    if other_platforms:
        errors.append("提到了其他平台：" + "、".join(sorted(set(other_platforms))))
    return errors
