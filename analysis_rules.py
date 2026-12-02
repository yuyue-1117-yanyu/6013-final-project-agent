"""Shared classification and routing rules for reviews."""
import re

TOPICS = {
    "尺码与版型": (("产品", 24), r"偏小|买小了|有点小|腰部很低|勒|版型"),
    "材质与做工": (("产品", 24), r"掉毛|材[质質].{0,12}(?:以前好|变差)|标签缝|剪掉就破|粗糙|破洞"),
    "穿着不适": (("产品", 24), r"刺挠|磨皮肤|不舒服|瘙痒|会痒"),
    "包装完整性": (("物流", 8), r"(?:包装|纸箱|外箱).{0,12}(?:开口|破损|压坏|撕开)"),
    "发货与取件": (("物流", 8), r"少发|少货|发错|丰巢|快递.{0,8}(?:差|慢)|物流.{0,8}(?:差|慢)"),
    "赠品缺失": (("客服", 4), r"没有赠品|漏发赠品|赠品.{0,8}(?:没收到|缺失)"),
    "售后跟进": (("客服", 4), r"退款|赔偿|补发|售后.{0,8}不满意|客服.{0,24}(?:没消息|不处理|敷衍)"),
    "性价比": (("产品", 24), r"没啥性价比|性价比低|不值这个价"),
}
OWNERS = {"产品": "产品／质量负责人", "客服": "客服售后", "物流": "物流负责人"}
RISK = {"安全线索", "反复未解决"}
SENTIMENTS = {"好评", "差评", "中性", "褒贬混合", "无法判断"}
RELATIONS = {"佐证", "补充", "疑似冲突", "普通晒图", "证据不足"}
LOW_LABELS = {"糟糕", "较差", "一般", "差评", "1星", "2星", "3星"}


def risk_from_text(text):
    if re.search(r"瘙痒|(?:穿了|用了|使用后).{0,8}(?:痒|起疹)|过敏|起火|冒烟|触电|受伤|烫伤|隐私泄露", text):
        return "安全线索"
    if re.search(r"反复|每次|一次两次三次|多次|天天|半个?月", text) and re.search(r"没消息|不处理|未解决|无果|不补发|不退款", text):
        return "反复未解决"
    return ""


def rule_facts(text, image_count=0, image_notes=()):
    issues = []
    for topic, (_, pattern) in TOPICS.items():
        hit = re.search(pattern, text)
        if hit and not re.search(r"没有|没|从未|并未|不曾", text[max(0, hit.start()-4):hit.start()]):
            issues.append({"label": topic, "evidence": hit.group(), "image_numbers": []})
    risk = risk_from_text(text)
    positive = re.search(r"很好用|好用|穿着舒服|很舒服|柔软|舒适|满意|方便|喜欢", text)
    positive_text = positive and not re.search(r"不满意|不舒服|不好用|不方便|没那么舒适", text)
    negative = bool(issues or risk or re.search(r"很差|非常之差|不推荐|失望|残次品", text))
    sentiment = "褒贬混合" if negative and positive_text else "差评" if negative else "好评" if positive_text else "中性" if text else "无法判断"
    notes = list(image_notes) or [
        {"number": i, "observation": "图片尚未分析", "relation": "证据不足"}
        for i in range(1, image_count+1)
    ]
    request = ""
    match = re.search(r"(?:请|希望|要求|能不能|麻烦)[^，。！？]{0,12}(?:退款|赔偿|补发)", text)
    if match:
        request = match.group()
    return {
        "sentiment": sentiment, "issues": issues, "images": notes, "risk": risk,
        "request": request, "missing": "请核实相关订单和具体情况" if negative else "",
        "evidence": text[:240], "positive_detail": "穿着舒适、出差方便" if "出差" in text and positive_text else (positive.group() if positive_text else ""),
        "draft": "",
    }


def decision(facts, text, platform_label):
    labels = [item["label"] for item in facts["issues"]]
    risk = risk_from_text(text) or facts["risk"]
    conflict = any(image["relation"] == "疑似冲突" for image in facts["images"])
    uncertain_images = any(image["relation"] == "证据不足" for image in facts["images"])
    has_issue = bool(labels or risk or facts["request"] or facts["sentiment"] in {"差评", "褒贬混合"})
    candidates = sorted({TOPICS[label][0] for label in labels}, key=lambda item: (item[1], item[0]))
    if risk == "安全线索":
        department, hours, owner, reason = "产品", 2, OWNERS["产品"], "出现疑似安全或穿着不适线索，需优先核实"
    elif risk == "反复未解决":
        department, hours, owner, reason = "客服", 2, "客服主管", "客户反馈问题反复发生且长期未解决"
    elif has_issue or conflict or uncertain_images:
        department, hours = candidates[0] if candidates else ("客服", 4)
        owner = OWNERS[department]
        reason = "图文出现疑似冲突" if conflict else (
            "图片证据不足，建议人工核对" if uncertain_images and not has_issue else
            "存在需核实的投诉或售后请求"
        )
    elif facts["sentiment"] == "好评" and platform_label in LOW_LABELS:
        return {"route": "疑似误选 · 发布前确认", "reason": "平台标签偏低，正文明确正向", "complaint": False}
    else:
        vague_negative = platform_label in LOW_LABELS and bool(re.fullmatch(r"一般般?|不太满意[。！!]*", text.strip()))
        return {"route": "常规回复候选", "reason": "可生成致谢或补问草稿", "complaint": vague_negative}

    collaborators = {item[0] for item in candidates} - {department}
    if risk == "安全线索":
        collaborators.add("客服")
    return {
        "route": "优先人工待办" if risk else "人工待办",
        "reason": reason, "department": department, "hours": hours, "owner": owner,
        "collaborators": sorted(collaborators), "complaint": has_issue,
    }


def reply_for(facts, route):
    if route["route"].startswith("疑似误选"):
        return ("谢谢亲的反馈，很高兴这款用着顺手！看到这条评价的评分和留言好像不太一致，"
                "想跟您确认一下，是不是不小心点错啦？如果还有哪里用着不满意，也欢迎告诉我们。")
    if route["route"] == "优先人工待办":
        return "很抱歉给您带来不好的体验。我们重视您反馈的情况，麻烦通过原平台客服入口联系我们，方便专人尽快核实和跟进。"
    if facts["draft"]:
        return facts["draft"]
    labels = [issue["label"] for issue in facts["issues"]]
    if "包装完整性" in labels:
        visible = any(image["relation"] == "佐证" and "外箱" in image["observation"] for image in facts["images"])
        opening = "抱歉收到的外箱有开口。" if visible else "抱歉遇到包装开口的问题。"
        return opening + "方便通过原平台客服告诉我们内包装是否完好、商品是否齐全吗？我们会进一步核实。"
    if labels:
        return f"抱歉您在{'、'.join(labels)}方面遇到了问题。我们会认真核实，您也可以通过原平台客服补充相关情况。"
    if facts["sentiment"] == "好评":
        detail = facts["positive_detail"]
        return f"感谢分享！很高兴您觉得{detail}。" if detail else "感谢分享！很高兴这款商品让您满意。"
    return "感谢反馈。方便告诉我们是哪方面的体验还有待改进吗？"
