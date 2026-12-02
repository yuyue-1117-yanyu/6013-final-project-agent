"""Shared presentation for the local ReviewCare prototype."""
import html
from urllib.parse import quote


def h(value):
    return html.escape(str(value or ""), quote=True)


NAV = (("/", "工作台", "▦"), ("/inbox", "评价收件箱", "☰"),
       ("/replies", "回复中心", "✉"), ("/todo", "人工待办", "◷"),
       ("/report", "反馈报告", "▤"), ("/settings", "平台与规则", "⚙"))

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f6f6f6;color:#282828;font:14px system-ui,-apple-system,"PingFang SC",sans-serif}a{color:#ba1424;text-decoration:none}a:hover{text-decoration:underline}
.app{display:grid;grid-template-columns:210px minmax(0,1fr);min-height:100vh}.sidebar{background:#b91327;color:#fff;padding:26px 16px}.brand{font-weight:800;font-size:23px;line-height:1.1;letter-spacing:.02em;padding:0 12px;margin-bottom:34px}.brand span{display:block;font-size:12px;font-weight:500;letter-spacing:0;margin-top:7px;opacity:.84}.nav a{display:flex;gap:12px;align-items:center;color:#fff;border-radius:9px;padding:12px 13px;margin:4px 0;opacity:.85}.nav a:hover{background:#ffffff24;text-decoration:none}.nav a.active{background:#fff;color:#b91327;opacity:1;font-weight:700}.nav .icon{font-size:17px;width:19px;text-align:center}.sidefoot{font-size:12px;line-height:1.7;opacity:.74;padding:24px 12px}.content{padding:30px 36px;max-width:1440px;width:100%;margin:0 auto}.topbar{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:22px}.topbar h1{font-size:25px;margin:0 0 5px}.subtitle{color:#777;margin:0}.mode{background:#fff;border:1px solid #e8e8e8;border-radius:99px;padding:9px 14px;color:#666;font-size:12px}.message{background:#fff7e8;border-left:4px solid #d69420;padding:12px 15px;margin:0 0 18px;border-radius:7px}.note{color:#777;font-size:12px;line-height:1.6}.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:18px}.card,.panel{background:#fff;border:1px solid #e9e9e9;border-radius:12px;padding:19px}.card small{display:block;color:#777;margin-bottom:11px}.card strong{font-size:30px;line-height:1;font-weight:700}.card.urgent strong{color:#b91327}.columns{display:grid;grid-template-columns:1.35fr 1fr;gap:16px}.detail-columns{display:grid;grid-template-columns:1fr 1fr;gap:16px}.stack{display:grid;gap:16px}.panel h2{font-size:17px;margin:0 0 14px}.panel h3{font-size:15px;margin:22px 0 10px}.panel h3:first-child{margin-top:0}.panel p{line-height:1.65}.list-row{display:grid;grid-template-columns:95px minmax(0,1fr) auto;gap:12px;align-items:start;padding:14px 0;border-top:1px solid #eee}.list-row:first-of-type{border-top:0}.list-row .title{font-weight:600;line-height:1.5}.small{color:#888;font-size:12px;line-height:1.6;margin-top:4px}.pill{display:inline-block;background:#f3f3f3;color:#5b5b5b;border-radius:30px;padding:5px 9px;font-size:12px;white-space:nowrap}.pill.red{background:#ffe8eb;color:#af1022}.pill.green{background:#e9f5eb;color:#267c39}.toolbar{display:flex;flex-wrap:wrap;gap:10px;align-items:end;margin-bottom:15px}.toolbar form{display:flex;flex-wrap:wrap;gap:10px;align-items:end}.toolbar label{margin:0}.toolbar select,.toolbar input{width:auto;min-width:140px}.field{border-top:1px solid #eee;padding:13px 0;line-height:1.65}.field:first-of-type{border-top:0}.field b{display:block;color:#777;font-size:12px;margin-bottom:5px}.field .value{white-space:pre-wrap;overflow-wrap:anywhere}.draft{background:#fff6f7;border-radius:9px;padding:14px;white-space:pre-wrap;line-height:1.7}.images{display:flex;flex-wrap:wrap;gap:12px}.images img{display:block;max-width:280px;max-height:240px;border-radius:8px}.images figure{margin:0}.images figcaption{color:#888;font-size:12px;padding-top:5px}.actions{display:flex;flex-wrap:wrap;gap:9px;align-items:center;margin-top:15px}button,.button{background:#bd172b;color:#fff;border:1px solid #bd172b;border-radius:8px;padding:10px 15px;font:inherit;cursor:pointer;display:inline-block}button:hover,.button:hover{background:#a71123;text-decoration:none}.button.secondary,button.secondary{background:#fff;color:#a71123}.button.secondary:hover,button.secondary:hover{background:#fff1f2}.form-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 16px}label{display:block;font-weight:600;margin:12px 0;font-size:13px}input,textarea,select{display:block;width:100%;max-width:100%;margin-top:6px;border:1px solid #d8d8d8;border-radius:8px;background:#fff;color:#222;padding:10px 11px;font:inherit}textarea{min-height:95px;resize:vertical}input[type=file]{border-style:dashed}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}td,th{text-align:left;vertical-align:top;border-bottom:1px solid #eee;padding:12px 9px;line-height:1.5}th{color:#777;font-weight:600}td{overflow-wrap:anywhere}.empty{color:#888;padding:18px 0}.platform-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.platform-card{border:1px solid #ececec;border-radius:10px;padding:15px}.platform-card h3{margin:0 0 12px}.platform-card p{margin:5px 0;font-size:13px}.kicker{color:#777;font-size:12px;margin-bottom:12px}.back{display:inline-block;margin-bottom:16px}.report-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.barrow{display:grid;grid-template-columns:90px 1fr 35px;gap:9px;align-items:center;margin:12px 0}.bar{height:8px;border-radius:10px;background:#f5e7e9;overflow:hidden}.bar span{display:block;height:100%;background:#d32d42;border-radius:10px}
@media(max-width:850px){.app{grid-template-columns:160px minmax(0,1fr)}.sidebar{padding:18px 9px}.brand{font-size:18px}.content{padding:20px}.cards{grid-template-columns:repeat(2,1fr)}.columns,.detail-columns,.report-grid,.platform-grid{grid-template-columns:1fr}}@media(max-width:560px){.app{display:block}.sidebar{padding:12px}.brand{margin:0 0 10px}.nav{display:flex;overflow-x:auto}.nav a{white-space:nowrap;font-size:12px;padding:8px}.sidefoot{display:none}.content{padding:16px}.topbar{align-items:start}.mode{display:none}.form-grid{grid-template-columns:1fr}.list-row{grid-template-columns:75px minmax(0,1fr)}.list-row> :last-child{grid-column:2}}
.image-slot[hidden]{display:none}
"""


def page(title, body, path="/", subtitle="", message="", model_ready=False):
    selected = "/inbox" if path in ("/review", "/add", "/import") else path
    nav = "".join(f'<a href="{url}" class="{"active" if selected == url else ""}"><span class="icon">{icon}</span>{label}</a>' for url, label, icon in NAV)
    notice = f'<div class="message" role="status">{h(message)}</div>' if message else ""
    mode = "图文模型已配置" if model_ready else "演示分析模式"
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{h(title)} · ReviewCare AI</title><style>{STYLE}</style></head><body><div class="app"><aside class="sidebar"><div class="brand">MINISO<span>ReviewCare AI</span></div><nav class="nav" aria-label="功能页面">{nav}</nav><div class="sidefoot">课堂原型<br>平台接口与账号授权待接入</div></aside><main class="content"><header class="topbar"><div><h1>{h(title)}</h1><p class="subtitle">{h(subtitle)}</p></div><span class="mode">{mode}</span></header>{notice}{body}</main></div></body></html>'''


def badge(text, red=False):
    return f'<span class="pill{" red" if red else ""}">{h(text)}</span>'


def review_link(row):
    return f'/review?id={int(row["id"])}'


def review_row(row, *, href=None, department=""):
    body = h((row["text"] or "（仅图片评价）")[:120])
    status = "紧急" if row["urgent"] else row["status"]
    department_label = f'<div class="small">{h(department)}</div>' if department else ""
    href = h(href or review_link(row))
    return f'<div class="list-row"><div>{badge(row["platform"])}{department_label}</div><div><a class="title" href="{href}">{body}</a><div class="small">{h(row["shop"])} · {h(row["review_id"])} · {h(row["sentiment"])} · {h(row["issues"] or "未识别问题")}</div></div><div>{badge(status, bool(row["urgent"]))}</div></div>'


def table(rows, columns):
    rows = list(rows)
    if not rows:
        return '<div class="empty">暂无记录</div>'
    head = "".join("<th>" + h(label) + "</th>" for _, label in columns)
    body = "".join("<tr>" + "".join("<td>" + h(row[key]) + "</td>" for key, _ in columns) + "</tr>" for row in rows)
    return f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'

