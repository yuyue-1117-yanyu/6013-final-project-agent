"""Read-only page builders for the six-page ReviewCare prototype."""
from datetime import date, timedelta
from urllib.parse import quote

import demo_import
from analysis_rules import OWNERS, TOPICS
from reply_checks import check_reply
from storage import PLATFORMS, analysis_details, find_cached_reply
from ui import badge, h, review_link, review_row, table


def dashboard(db):
    counts = db.execute("""SELECT count(*) total,
        sum(CASE WHEN date(created_at)=date('now','localtime') THEN 1 ELSE 0 END) today,
        sum(CASE WHEN needs_human=1 AND status!='已解决' THEN 1 ELSE 0 END) pending,
        sum(CASE WHEN urgent=1 AND status!='已解决' THEN 1 ELSE 0 END) urgent,
        sum(CASE WHEN draft!='' AND approved_reply='' THEN 1 ELSE 0 END) replies
        FROM reviews""").fetchone()
    metrics = (("今日新评价", counts["today"] or 0), ("待人工处理", counts["pending"] or 0),
               ("紧急投诉", counts["urgent"] or 0), ("回复待确认", counts["replies"] or 0))
    cards = "".join(f'<div class="card{" urgent" if label == "紧急投诉" else ""}"><small>{label}</small><strong>{value}</strong></div>' for label, value in metrics)
    rows = db.execute("SELECT * FROM reviews ORDER BY id DESC LIMIT 5").fetchall()
    issues = db.execute("SELECT issues,count(*) n FROM reviews WHERE issues!='' GROUP BY issues ORDER BY n DESC LIMIT 5").fetchall()
    maximum = max((row["n"] for row in issues), default=1)
    bars = "".join(f'<div class="barrow"><span>{h(row["issues"][:8])}</span><div class="bar"><span style="width:{round(row["n"]/maximum*100)}%"></span></div><b>{row["n"]}</b></div>' for row in issues)
    return f'<div class="cards">{cards}</div><div class="columns"><section class="panel"><h2>最新评价</h2>{"".join(review_row(row) for row in rows) or "<div class=empty>还没有评价。前往评价收件箱导入。</div>"}<div class="actions"><a class="button secondary" href="/inbox">查看全部评价</a></div></section><section class="panel"><h2>问题概览</h2>{bars or "<div class=empty>导入评价后显示问题分布。</div>"}<p class="note">统计来自本地记录；回复发送与问题解决分开跟踪。</p></section></div>'


def demo_export_panel(query):
    records = demo_import.rows()
    sample_rows = []
    for row in records:
        photos = "".join(
            f'<a href="/demo-image?name={quote(name)}" target="_blank" rel="noopener">'
            f'<img src="/demo-image?name={quote(name)}" alt="评价附件 {i}" '
            'width="56" height="56" loading="lazy" style="object-fit:contain"></a> '
            for i, name in enumerate(row["images"], 1)
        ) or "—"
        note = f'<div class="small">{h(row["source_note"])}</div>' if row["source_note"] else ""
        sample_rows.append(
            f'<tr><td>{h(row["review_id"])}</td><td>{h(row["sku"])}</td>'
            f'<td>{h(row["platform_label"]) or "—"}</td><td>{h(row["text"])}{note}</td>'
            f'<td>{photos}</td></tr>'
        )
    added = query.get("demo_added", [""])[0]
    duplicates = query.get("demo_duplicates", [""])[0]
    notice = ""
    if added.isdecimal() and duplicates.isdecimal():
        updated = query.get("demo_updated", ["0"])[0]
        refresh = f"，更新旧版分析 {h(updated)} 条" if updated.isdecimal() and int(updated) else ""
        notice = f'<p class="message" role="status">导入完成：新增 {h(added)} 条，跳过重复 {h(duplicates)} 条{refresh}。</p>' 
    return f'''<section class="panel"><h2>导入淘宝演示评价</h2>
{notice}
<p>{h(demo_import.SHOP)} · {h(demo_import.PRODUCT_NAME)} · {len(records)} 条</p>
<p class="note">根据淘宝评价截图整理，模拟商家后台导出。含低星样本和一条带图好评对照。导入使用课堂预设分析，配置模型后可在详情页单独触发真实图文分析。</p>
<form method="post" action="/import-demo"><button>一键导入演示评价</button></form>
<details style="margin-top:16px"><summary>查看导出预览（{len(records)} 条）</summary>
<div style="overflow-x:auto"><table><thead><tr><th>演示编号</th><th>商品规格</th>
<th>平台标签</th><th>评价文字</th><th>对应图片</th></tr></thead>
<tbody>{"".join(sample_rows)}</tbody></table></div></details></section>'''


def inbox(db, query):
    platform = query.get("platform", [""])[0]
    sentiment = query.get("sentiment", [""])[0]
    where, args = [], []
    if platform in PLATFORMS:
        where.append("platform=?"); args.append(platform)
    if sentiment in ("好评", "差评", "中性", "褒贬混合", "无法判断"):
        where.append("sentiment=?"); args.append(sentiment)
    sql = "SELECT * FROM reviews" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC LIMIT 100"
    rows = db.execute(sql, args).fetchall()
    platform_options = '<option value="">全部平台</option>' + "".join(f'<option value="{h(p)}" {"selected" if p == platform else ""}>{h(p)}</option>' for p in PLATFORMS)
    sentiment_options = '<option value="">全部情绪</option>' + "".join(f'<option {"selected" if s == sentiment else ""}>{s}</option>' for s in ("好评", "差评", "中性", "褒贬混合", "无法判断"))
    filters = f'<div class="toolbar"><form method="get" action="/inbox"><label>平台<select name="platform">{platform_options}</select></label><label>情绪<select name="sentiment">{sentiment_options}</select></label><button>筛选</button></form></div>'
    options = "".join(f'<option>{h(p)}</option>' for p in PLATFORMS)
    image_fields = ''.join(f'<label class="image-slot" {"hidden" if number > 1 else ""}>图片 {number}（可选）<input name="images" type="file" accept=".jpg,.jpeg,.png"></label>' for number in range(1, 5))
    add = f'''<section class="panel"><h2>录入评价</h2><p class="note">平台接口尚未接入。逐条录入先查同一评价及有效的已确认模板；没有匹配时才调用已配置的 AI。</p><form method="post" action="/add" enctype="multipart/form-data"><div class="form-grid"><label>平台<select name="platform">{options}</select></label><label>店铺或账号<input name="shop" value="课堂模拟店铺" required></label><label>评价编号<input name="review_id" required></label><label>商品编号<input name="product_id"></label></div><label>评价文字<textarea name="text" rows="3"></textarea></label><div class="form-grid" id="review-images">{image_fields}</div><p class="note">选好图片后会显示下一张，最多 4 张；单张不超过 5 MB。</p><button>分析并保存</button></form><h3>批量导入 CSV</h3><p class="note">需包含 platform、shop、review_id、text 列；批量导入使用演示规则，不会批量调用 AI。</p><form method="post" action="/import" enctype="multipart/form-data"><div class="actions"><input type="file" name="csv" accept=".csv" required><button>导入</button></div></form></section><script>(function(){{const slots=[...document.querySelectorAll('#review-images .image-slot')];slots.forEach((slot,index)=>{{const input=slot.querySelector('input');input.addEventListener('change',()=>{{if(input.files.length&&index+1<slots.length)slots[index+1].hidden=false;if(!input.files.length)for(let next=index+1;next<slots.length;next++){{slots[next].querySelector('input').value='';slots[next].hidden=true}}}})}})}})();</script>'''
    return f'<div class="stack">{demo_export_panel(query)}<section class="panel"><h2>评价列表</h2>{filters}{"".join(review_row(row) for row in rows) or "<div class=empty>当前筛选条件下暂无评价。</div>"}</section>{add}</div>'


def replies(db):
    rows = db.execute("SELECT * FROM reviews WHERE draft!='' OR approved_reply!='' ORDER BY urgent DESC,id DESC").fetchall()
    groups = {
        "常规回复候选": [], "疑似误选 · 发布前确认": [],
        "人工确认与跟进": [], "已审核，待人工发布": [], "已模拟发送": [],
    }
    for row in rows:
        details = analysis_details(row)
        route = details.get("route", "")
        template = (find_cached_reply(db, row["platform"], row["shop"], row["product_id"], row["text"])
                    if not row["image_names"] else "")
        template_badge = badge("已确认模板") if template and template == (row["approved_reply"] or row["draft"]) else ""
        if row["send_status"] == "模拟已发送":
            group = "已模拟发送"
        elif row["approved_reply"]:
            group = "已审核，待人工发布"
        elif route.startswith("疑似误选"):
            group = "疑似误选 · 发布前确认"
        elif row["needs_human"]:
            group = "人工确认与跟进"
        else:
            group = "常规回复候选"
        groups[group].append(
            f'<article class="field"><div class="detail-columns"><div><b>原评价</b>'
            f'<p>{h(row["text"]) or "（仅图片评价）"}</p><span class="small">{h(row["review_id"])} · '
            f'{h(row["platform_label"] or row["sentiment"])}</span></div><div><b>回复草稿</b>'
            f'<div class="draft">{h(row["approved_reply"] or row["draft"])}</div></div></div>'
            f'<div class="actions">{badge(route or group, bool(row["urgent"]))} {template_badge} '
            f'<span class="note">{h(row["reason"])}</span> '
            f'<a href="/review?id={row["id"]}#reply-audit">查看并审核</a></div></article>'
        )
    sections = "".join(
        f'<section class="panel"><h2>{h(title)} · {len(cards)}</h2>'
        f'{ "".join(cards) if cards else "<div class=empty>暂无记录。</div>"}</section>'
        for title, cards in groups.items()
    )
    rules = ("<details class='panel'><summary>查看回复与分流规则</summary><ul>"
             "<li>正文正向且无投诉 → 生成具体致谢草稿。</li>"
             "<li>平台标签偏低但正文明确正向 → 生成疑似误选话术，发布前人工确认。</li>"
             "<li>具体投诉、售后请求或图文冲突 → 生成核实草稿并进入人工待办。</li>"
             "<li>安全线索或反复未解决 → 优先人工待办。</li>"
             "<li>仅表达笼统不满 → 生成询问具体体验的草稿。</li></ul></details>")
    return '<p class="note">可审核保存草稿，实际回复由客服在原平台发布。</p><div class="stack">' + rules + sections + '</div>' 


def assignment_panel(row, routing, context_fields=""):
    department = row["assigned_department"] or routing.get("department", "客服")
    owner = row["assigned_owner"] or routing.get("owner", OWNERS[department])
    hours = row["first_response_hours"] or routing.get("hours", 4)
    departments = "".join(
        f'<option value="{h(name)}" data-owner="{h(OWNERS[name])}" '
        f'{"selected" if name == department else ""}>{h(name)}</option>' for name in OWNERS
    )
    deadlines = "".join(f'<option value="{n}" {"selected" if n == hours else ""}>{n} 小时内</option>' for n in (2, 4, 8, 24))
    collaborators = "、".join(routing.get("collaborators", [])) or "按需协同"
    saved = (f'<p class="message">已保存模拟分派：{h(department)} / {h(owner)} / {hours} 小时内首次处理</p>'
             if row["assigned_at"] else "")
    return f'''<details data-assignment>
<summary class="button" style="list-style:none">分派处理</summary>
<form method="post" action="/assign" class="field" style="margin-top:12px">
<input type="hidden" name="id" value="{row["id"]}">{context_fields}
{saved}<p class="note">课堂模拟分派；保存后刷新页面仍可查看。时限指首次接手或给出进展。</p>
<p class="note">{h(routing.get("reason") or row["reason"])}。协同建议：{h(collaborators)}。</p>
<div class="form-grid"><label>建议部门<select name="assigned_department">{departments}</select></label>
<label>演示负责人<input name="assigned_owner" value="{h(owner)}" required></label>
<label>首次处理时限<select name="first_response_hours">{deadlines}</select></label></div>
<button>确认模拟分派</button></form></details>'''


def todo_url(department=""):
    return "/todo" + ("?department=" + quote(department) if department in OWNERS else "")


def todo_context(query):
    query = query or {}
    from_todo = query.get("from", [""])[0] == "todo"
    department = query.get("department", [""])[0]
    return from_todo, department if department in OWNERS else ""


def detail_url(row_id, from_todo=False, department=""):
    suffix = "&from=todo" if from_todo else ""
    if from_todo and department in OWNERS:
        suffix += "&department=" + quote(department)
    return f"/review?id={int(row_id)}{suffix}"


def todo(db, query=None):
    rows = db.execute("SELECT * FROM reviews WHERE needs_human=1 AND status!='已解决' ORDER BY urgent DESC,id DESC LIMIT 100").fetchall()
    auto_alerts = sum(row["urgent"] and row["alert_status"] == "已生成" for row in rows)
    selected = (query or {}).get("department", [""])[0]
    if selected not in OWNERS:
        selected = ""
    categories = [("", "全部"), *((name, name) for name in OWNERS)]
    tabs = "".join(
        f'<a class="button secondary" href="{todo_url(name)}"'
        f'{" aria-current=page" if name == selected else ""}>{h(label)}</a>' for name, label in categories
    )
    items = []
    for row in rows:
        routing = analysis_details(row)
        assigned_department = row["assigned_department"] or routing.get("department", "客服")
        if selected and assigned_department != selected:
            continue
        items.append(review_row(row, href=detail_url(row["id"], True, selected),
                                department=assigned_department))
    actionable = [row for row in rows if row["status"] in ("已分派", "已接手", "待客户补充")]
    options = "".join(f'<option value="{r["id"]}" data-status="{h(r["status"])}">#{r["id"]} · {h(r["platform"])} · {h(r["review_id"])} · {h(r["status"])}</option>' for r in actionable)
    form = f'''<section class="panel"><h2>更新处理进度</h2><p class="note">先分派，再确认接手；接手后可等待客户补充或结案。</p><form method="post" action="/status"><div class="form-grid"><label>评价<select name="id" id="status-review" required>{options}</select></label><label>下一状态<select name="status" id="status-next" required></select></label></div><label>人工核实结果<textarea name="resolution"></textarea></label><button {"disabled" if not actionable else ""}>保存处理进度</button></form></section><script>(function(){{const review=document.querySelector('#status-review'),next=document.querySelector('#status-next');const allowed={{'已分派':['已接手'],'已接手':['待客户补充','已解决'],'待客户补充':['已接手','已解决']}};function refresh(){{next.replaceChildren(...(allowed[review.selectedOptions[0]?.dataset.status]||[]).map(name=>new Option(name,name)))}}review.addEventListener('change',refresh);refresh()}})();</script>'''
    rules = '<details><summary>查看分派规则</summary><ul>' + "".join(
        f'<li>{h(topic)} → {h(dept)}，{hours} 小时内</li>' for topic, ((dept, hours), _) in TOPICS.items()
    ) + ('<li>安全线索 → 产品／质量负责人，2 小时内，客服协同</li>'
         '<li>反复未解决 → 客服主管，2 小时内</li><li>多标签选择首次处理时限最短的主责部门，其余作为协同建议。</li></ul></details>')
    alert_note = (f'<p class="message">已自动记录 {auto_alerts} 条紧急提醒（本地演示，未向外部发送）。</p>'
                  if auto_alerts else "")
    return (f'<div class="stack"><section class="panel"><h2>待办清单 · {len(items)}</h2>{alert_note}'
            f'<p class="note">点击评价可查看详情并分派。</p>'
            f'<div class="actions">{tabs}</div>{rules}'
            + ("".join(items) or '<div class="empty">当前分类暂无待办。</div>')
            + f'</section>{form}</div>')


def detail(db, row, query=None):
    row_id = row["id"]
    from_todo, department = todo_context(query)
    back_url = todo_url(department) if from_todo else "/inbox"
    back_text = "返回人工待办" if from_todo else "返回评价收件箱"
    context_fields = (
        f'<input type="hidden" name="from" value="todo"><input type="hidden" name="department" value="{h(department)}">'
        if from_todo else ""
    )
    details = analysis_details(row)
    images = db.execute("SELECT id,filename FROM review_images WHERE review_pk=? ORDER BY id", (row_id,)).fetchall()
    events = db.execute("SELECT action,detail,created_at FROM review_events WHERE review_pk=? ORDER BY id DESC", (row_id,)).fetchall()
    photos = "".join(f'<figure><img src="/image?id={x["id"]}" alt="{h(x["filename"])}"><figcaption>{h(x["filename"])}</figcaption></figure>' for x in images)
    left = f'''<section class="panel"><h2>客户原评价</h2><div class="field"><b>评价文字</b><div class="value">{h(row['text']) or '（仅图片评价）'}</div></div><div class="field"><b>原图</b><div class="images">{photos or '无图片'}</div></div><div class="field"><b>来源信息</b>{h(row['platform'])} · {h(row['shop'])}<br>评价编号：{h(row['review_id'])}<br>商品编号：{h(row['product_id']) or '未提供'}</div></section>'''
    if row["import_source"]:
        source = f'''<div class="field"><b>导入信息</b>{h(row['import_source'])}<br>
商品规格：{h(row['sku']) or '未显示'}<br>平台标签：{h(row['platform_label']) or '未显示'}
<div class="small">{h(row['source_note'])}</div></div>'''
        left = left.removesuffix("</section>") + source + "</section>"
    evidence = "".join(
        f'<li><strong>{h(item["label"])}</strong> {h(item["evidence"])}'
        + (f'（图 {h("、".join(map(str, item["image_numbers"])))}）' if item["image_numbers"] else "") + '</li>'
        for item in details.get("issues", [])
    )
    evidence = f'<ul>{evidence}</ul>' if evidence else ""
    action = f'<div class="field"><b>建议动作与原因</b>{h(details.get("route"))}<br>{h(row["reason"])}</div>' if details else ""
    request = f'<div class="field"><b>客户明确诉求</b>{h(details.get("request")) or "未明确提出售后要求"}</div>' if details else ""
    right = f'''<section class="panel"><h2>Agent 分析与回复</h2><div class="field"><b>判断结果</b>{badge(row['sentiment'])} {badge(row['issues'] or '未识别问题', bool(row['urgent']))} {badge('紧急' if row['urgent'] else '普通')}<div class="small">分析来源：{h(row['analysis_source'])}</div></div><div class="field"><b>原文依据与问题标签</b><div class="value">{h(row['evidence'] or row['reason'])}</div>{evidence}</div>{request}{action}<div class="field"><b>图片观察</b><div class="value">{h(row['observations']) or '无'}</div></div><div class="field"><b>缺少的信息</b><div class="value">{h(row['missing_info']) or '无'}</div></div><div class="field"><b>建议回复</b><div class="draft">{h(row['draft']) or '等待人工拟定'}</div></div><div class="field"><b>审核后回复</b><div class="value">{h(row['approved_reply']) or '尚未审核'}</div></div><div class="field"><b>处理状态</b>回复：{h(row['send_status'])}<br>问题：{h(row['status'])}<br>本地提醒：{h(row['alert_status'])}<br>测试群：{h(row['test_group_status'])}<br>负责人接手：{h(row['ack_status'])}</div></section>'''
    preview_errors = check_reply(row, row["approved_reply"] or row["draft"])
    preview = ('<p class="message">发布前检查：' + h("；".join(preview_errors)) + '。请先修改回复。</p>'
               if preview_errors else '<p class="note">发布前检查通过：问题、承诺、平台和隐私规则。</p>')
    template_option = (f'<label><input type="checkbox" name="save_template" value="yes">将审核后的回复保存为已确认模板</label>'
                       f'<label>模板有效期<input type="date" name="valid_until" value="{(date.today()+timedelta(days=90)).isoformat()}"></label>'
                       '<p class="note">只匹配同平台、同店铺、同商品编号及完全相同的文字；过期后不复用。</p>'
                       if row["product_id"] and not row["image_names"] else
                       '<p class="note">图片评价或缺少商品编号时，不能保存为可复用模板。</p>')
    form = f'''<section class="panel"><h2>人工审核回复</h2>{preview}<form method="post" action="/approve"><input type="hidden" name="id" value="{row_id}">{context_fields}<label>审核人<input name="reviewer" required></label><label>确认后的回复<textarea name="reply" rows="4" required>{h(row['approved_reply'] or row['draft'])}</textarea></label>{template_option}<button>检查并保存待发布回复</button></form><p class="note">保存后由人员在原平台发布；不会自动发送。</p></section>'''
    can_reanalyze = row["analysis_source"] in {"课堂预设分析", "演示规则"} and not row["approved_reply"] and row["send_status"] != "模拟已发送"
    reanalysis = f'<section class="panel"><h2>重新分析</h2><p class="note">已配置模型时可单独分析这条评价。点击会发送一次模型请求。</p><form method="post" action="/reanalyze"><input type="hidden" name="id" value="{row_id}">{context_fields}<button>用模型重新分析</button></form></section>' if can_reanalyze else ""
    template_reply = find_cached_reply(db, row["platform"], row["shop"], row["product_id"], row["text"]) if not row["image_names"] else ""
    can_simulate = (not row["needs_human"] and row["draft"] and row["send_status"] != "模拟已发送"
                    and (row["approved_reply"] or template_reply == row["draft"] and template_reply)
                    and not preview_errors)
    simulation = f'<section class="panel"><h2>课堂模拟自动回复</h2><p class="note">仅使用已审核回复或有效模板；不向平台发送。</p><form method="post" action="/simulate"><input type="hidden" name="id" value="{row_id}">{context_fields}<button>模拟发送常规回复</button></form></section>' if can_simulate else ""
    notice = f'<section class="panel"><h2>紧急事项提醒</h2><p class="note">本地提醒、测试群发送和负责人接手分别记录。测试群通知需手动点击，且同一评价只发送一次。</p><form method="post" action="/notify"><input type="hidden" name="id" value="{row_id}">{context_fields}<button {"disabled" if row["test_group_status"] == "已发送" else ""}>发送测试群提醒</button></form></section>' if row["urgent"] else ""
    history = f'<section class="panel"><h2>处理记录</h2>{table(events, [("created_at","时间"),("action","动作"),("detail","说明")])}</section>'
    script = """
<script>
document.querySelectorAll('[data-assignment]').forEach(panel => {
    const department = panel.querySelector('select[name="assigned_department"]');
    const owner = panel.querySelector('[name="assigned_owner"]');
    department.addEventListener('change', () => {
        owner.value = department.selectedOptions[0].dataset.owner;
    });
});
</script>"""
    assignment = (
        '<section class="panel" aria-label="分派处理" style="margin-bottom:16px">'
        + assignment_panel(row, details, context_fields) + '</section>' + script
        if from_todo and row["needs_human"] and row["status"] != "已解决" else ""
    )
    return f'<a class="back" href="{h(back_url)}">← {back_text}</a><p class="kicker">{h(row["platform"])} · {h(row["shop"])} · 评价 #{h(row["review_id"])}</p>{assignment}<div class="detail-columns">{left}{right}</div><div class="stack" style="margin-top:16px"><div id="reply-audit">{form}</div>{reanalysis}{simulation}{notice}{history}</div>'


def complaint_summary(db):
    rows = db.execute("SELECT id,review_id,text,sku,sentiment,issues,analysis_details FROM reviews ORDER BY id").fetchall()
    grouped = {}
    complaint_count = 0
    for row in rows:
        result = analysis_details(row)
        if not result.get("complaint", not result and row["sentiment"] in {"差评", "褒贬混合"}):
            continue
        complaint_count += 1
        labels = dict.fromkeys(row["issues"].split("、")) if row["issues"] else ("具体问题未明确",)
        for label in labels:
            grouped.setdefault(label, []).append(row)
    sections = []
    for label, reviews in sorted(grouped.items(), key=lambda item: (-len(item[1]), item[0])):
        references = "".join(
            f'<li><a href="/review?id={row["id"]}">{h(row["review_id"])}</a> '
            f'{h(row["text"]) or "（仅图片评价）"}'
            f'<div class="small">{h(row["sku"])}</div></li>' for row in reviews
        )
        sections.append(f'<details class="field"><summary>{h(label)} · {len(reviews)} 条</summary><ul>{references}</ul></details>')
    return (f'<section class="panel"><h2>差评总结</h2><p>本次记录中有 <strong>{complaint_count}</strong> 条评价含明确负向反馈或待核实投诉。</p>'
            '<p class="note">仅统计已导入样本。一条评价可涉及多个问题，点击问题可回查原评价。'
            '疑似误选且正文正向的评价不计入投诉。</p>'
            + ("".join(sections) or '<p class="empty">暂无可汇总的投诉。</p>') + '</section>')


def report(db):
    total = db.execute("SELECT count(*) FROM reviews").fetchone()[0]
    urgent = db.execute("SELECT count(*) FROM reviews WHERE urgent=1").fetchone()[0]
    pending = db.execute("SELECT count(*) FROM reviews WHERE needs_human=1 AND status!='已解决'").fetchone()[0]
    by_platform = db.execute("SELECT platform,count(*) n FROM reviews GROUP BY platform ORDER BY n DESC").fetchall()
    by_sentiment = db.execute("SELECT sentiment,count(*) n FROM reviews GROUP BY sentiment ORDER BY n DESC").fetchall()
    cards = f'<div class="cards"><div class="card"><small>评价总数</small><strong>{total}</strong></div><div class="card urgent"><small>紧急评价</small><strong>{urgent}</strong></div><div class="card"><small>未解决待办</small><strong>{pending}</strong></div></div>'
    return (cards + f'<div class="stack">{complaint_summary(db)}<div class="report-grid">'
            f'<section class="panel"><h2>平台分布</h2>{table(by_platform,[("platform","平台"),("n","数量")])}</section>'
            f'<section class="panel"><h2>情绪分布</h2>{table(by_sentiment,[("sentiment","情绪"),("n","数量")])}</section></div></div>')


def settings(db):
    rows = db.execute("SELECT * FROM settings").fetchall()
    cards = "".join(f'<div class="platform-card"><h3>{h(row["platform"])} {badge("未连接")}</h3><p>店铺：{h(row["shop"])}</p><p>负责人：{h(row["owner"])}</p><p class="note">评价读取接口：待接入<br>回复发布接口：待接入<br>账号授权：待配置</p></div>' for row in rows)
    options = "".join(f'<option>{h(p)}</option>' for p in PLATFORMS)
    form = f'''<section class="panel"><h2>平台资料与回复规则</h2><p class="note">按平台维护售后联系路径和经核实的 FAQ；当前所有平台均不启用自动发布。</p><form method="post" action="/settings"><div class="form-grid"><label>平台<select name="platform">{options}</select></label><label>默认店铺<input name="shop" required></label><label>原平台联系路径<input name="contact" required></label><label>负责人<input name="owner"></label></div><label>已核实政策 / FAQ<textarea name="policy"></textarea></label><label>资料说明<textarea name="notes"></textarea></label><button>保存平台资料</button></form><h3>现有资料</h3>{table(rows,[("platform","平台"),("contact","联系路径"),("policy","已核实政策 / FAQ"),("owner","负责人")])}</section>'''
    return f'<div class="stack"><section class="panel"><h2>平台接口与账号授权</h2><p class="note">这里预留每个平台的读取、发送及授权状态。接入前仍使用人工导入和人工发布。</p><div class="platform-grid">{cards}</div></section>{form}</div>'

