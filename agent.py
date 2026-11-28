"""Rule-based classroom demo. This module makes no model or platform calls."""
from dataclasses import dataclass

ISSUES = {"包装": ("包装", "破损", "压坏", "盒子"), "质量": ("质量", "坏了", "裂开", "掉色", "瑕疵"), "物流": ("物流", "快递", "发货", "延迟"), "描述差异": ("描述不符", "不一样", "色差"), "服务": ("客服", "态度", "不回复")}
URGENT = ("受伤", "烫伤", "起火", "冒烟", "触电", "过敏", "隐私泄露", "个人信息泄露")
NEGATIVE = ("差", "坏", "破", "不满", "失望", "退款", "投诉", "问题", "瑕疵", "延迟")
POSITIVE = ("喜欢", "满意", "很好", "不错", "可爱", "舒服", "好看", "推荐")

@dataclass
class Analysis:
    sentiment: str
    issues: list
    urgent: bool
    needs_human: bool
    reason: str
    draft: str

def analyze(text, contact_path):
    text = text.strip()
    urgent_hits = [x for x in URGENT if x in text]
    issues = [name for name, words in ISSUES.items() if any(x in text for x in words)]
    pos = any(x in text for x in POSITIVE)
    neg = any(x in text for x in NEGATIVE) or bool(urgent_hits)
    sentiment = "褒贬混合" if pos and neg else "差评" if neg else "好评" if pos else "无法判断"
    if urgent_hits:
        return Analysis(sentiment, issues, True, True, "需优先核实：" + "、".join(urgent_hits), "很抱歉看到您的反馈。我们已将情况交给专人优先核实，请通过" + contact_path + "补充必要信息。")
    if neg:
        topic = "、".join(issues) or "使用体验"
        return Analysis(sentiment, issues, False, True, "负面体验需人工核实责任和售后决定。", "很抱歉您在" + topic + "方面遇到问题。请通过" + contact_path + "提供相关信息，我们会进一步核实。")
    if pos:
        return Analysis(sentiment, issues, False, False, "正面体验；可由客服确认后回复。", "感谢您分享使用感受！很高兴这次购物让您满意，期待再次为您服务。")
    return Analysis(sentiment, issues, False, True, "诉求不清，需要补充说明。", "感谢您的反馈。方便说明您希望反馈商品的哪方面问题吗？")
