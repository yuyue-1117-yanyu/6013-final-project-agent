"""Dependency-free local web UI for the ReviewCare classroom prototype."""
import csv
import html
import io
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from agent import analyze
from model import run as analyze_review, settings as model_settings
from notifications import send_test_alert
from storage import PLATFORMS, DB_PATH, approve_reply, connect, save_review, save_enriched, update_status


def h(value):
    return html.escape(str(value or ""), quote=True)


def table(rows, columns):
    head = "".join("<th>" + h(label) + "</th>" for _, label in columns)
    body = "".join("<tr>" + "".join("<td>" + h(row[key]) + "</td>" for key, _ in columns) + "</tr>" for row in rows)
    return "<table><tr>" + head + "</tr>" + body + "</table>" if body else "<p>暂无记录</p>"


def page(title, body, message=""):
    nav = "".join(f'<a href="{path}">{label}</a>' for path, label in (("/", "评价处理"), ("/todo", "待办事项"), ("/report", "反馈报告"), ("/settings", "平台设置")))
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>ReviewCare AI</title>
<style>body{{font:16px system-ui,sans-serif;background:#f5f7fa;color:#243042;max-width:1100px;margin:auto;padding:28px}}nav{{display:flex;gap:18px;margin:20px 0}}a{{color:#2864bb}}main{{background:white;padding:26px;border-radius:14px;box-shadow:0 2px 10px #ddd}}label{{display:block;margin:14px 0}}input,textarea,select{{display:block;width:100%;max-width:650px;padding:9px;margin-top:5px;box-sizing:border-box}}button{{background:#245eb7;color:white;border:0;padding:10px 18px;border-radius:7px;cursor:pointer}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{border-bottom:1px solid #ddd;padding:9px;text-align:left;vertical-align:top}}.note{{background:#fff5cf;padding:12px;border-radius:8px}}.message{{background:#e7f4e9;padding:12px;border-radius:8px}}section{{overflow:auto}}</style>
<h1>MINISO ReviewCare AI</h1><p class="note">课堂原型：{('图文模型已配置' if (model_settings()['DEEPSEEK_API_KEY'] or model_settings()['OPENAI_API_KEY']) else '未配置模型，使用规则演示分析')}。评价通过人工导入；不会自动发布到平台。</p><nav>{nav}</nav><main><h2>{h(title)}</h2>{'<p class="message">'+h(message)+'</p>' if message else ''}{body}</main></html>'''


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed_url = urlparse(self.path)
        path = parsed_url.path
        db = connect()
        try:
            if path == "/":
                options = "".join(f'<option>{h(p)}</option>' for p in PLATFORMS)
                rows = db.execute("SELECT id,platform,shop,review_id,text,sentiment,urgent,status,analysis_source FROM reviews ORDER BY id DESC LIMIT 30").fetchall()
                body = f'''<form method="post" action="/add" enctype="multipart/form-data"><label>平台<select name="platform">{options}</select></label><label>店铺或账号<input name="shop" value="课堂模拟店铺" required></label><label>评价编号<input name="review_id" required></label><label>商品编号<input name="product_id"></label><label>评价文字<textarea name="text" rows="4"></textarea></label><label>图片（可多选，单张不超过 5 MB）<input name="images" type="file" accept=".jpg,.jpeg,.png" multiple></label><button>分析并保存</button></form>
                <h3>批量导入 CSV</h3><p>上传包含 platform、shop、review_id、text 列的 UTF-8 CSV 文件。批量导入使用演示规则。</p><form method="post" action="/import" enctype="multipart/form-data"><input type="file" name="csv" accept=".csv" required><button>导入</button></form><h3>最近记录</h3><section>{table(rows, [('id','编号'),('platform','平台'),('shop','店铺'),('review_id','评价编号'),('text','评价'),('sentiment','情绪'),('urgent','紧急'),('status','状态'),('analysis_source','分析来源')])}</section><p>点击待办页选择评价，可查看完整分析和原图。</p>'''
                self.reply(page("评价处理", body))
            elif path == "/todo":
                rows = db.execute("SELECT id,platform,review_id,text,reason,status FROM reviews WHERE needs_human=1 AND status!='已解决' ORDER BY urgent DESC,id DESC").fetchall()
                options = "".join(f'<option value="{r["id"]}">#{r["id"]} · {h(r["platform"])} · {h(r["review_id"])}</option>' for r in db.execute("SELECT id,platform,review_id FROM reviews ORDER BY id DESC"))
                body = table(rows, [('id','编号'),('platform','平台'),('review_id','评价编号'),('text','原评价'),('reason','判断说明'),('status','状态')])
                body += '<h3>查看评价详情</h3>' + ''.join(f'<p><a href="/review?id={r["id"]}">#{r["id"]} · {h(r["platform"])} · {h(r["review_id"])}</a></p>' for r in rows)
                body += f'''<h3>更新人工处理进度</h3><form method="post" action="/status"><label>评价<select name="id">{options}</select></label><label>状态<select name="status"><option>待分派</option><option>处理中</option><option>待客户补充</option><option>已解决</option></select></label><label>人工核实结果<textarea name="resolution"></textarea></label><button>保存</button></form>'''
                self.reply(page("人工待办", body))
            elif path == "/review":
                row_id = int(parse_qs(parsed_url.query).get("id", ["0"])[0])
                row = db.execute("SELECT * FROM reviews WHERE id=?", (row_id,)).fetchone()
                if row is None:
                    self.send_error(404)
                    return
                images = db.execute("SELECT id,filename FROM review_images WHERE review_pk=?", (row_id,)).fetchall()
                events = db.execute("SELECT action,detail,created_at FROM review_events WHERE review_pk=? ORDER BY id", (row_id,)).fetchall()
                body = f'''<p><b>来源：</b>{h(row['platform'])} / {h(row['shop'])} / {h(row['review_id'])}　<b>商品：</b>{h(row['product_id'])}</p>
                <p><b>原评价：</b>{h(row['text']) or '（仅图片）'}</p><p><b>分析来源：</b>{h(row['analysis_source'])}　<b>情绪：</b>{h(row['sentiment'])}　<b>紧急：</b>{'是' if row['urgent'] else '否'}</p>
                <p><b>问题标签：</b>{h(row['issues']) or '未识别'}</p><p><b>判断依据：</b>{h(row['evidence']) or h(row['reason'])}</p><p><b>图片观察：</b>{h(row['observations']) or '无'}</p><p><b>缺少的信息：</b>{h(row['missing_info']) or '无'}</p>
                <p><b>AI/演示草稿：</b>{h(row['draft']) or '待人工拟定'}</p><p><b>发送状态：</b>{h(row['send_status'])}　<b>通知状态：</b>{h(row['notification_status'])}</p>'''
                body += '<h3>原图（保存在本机）</h3>' + (''.join(f'<div><img src="/image?id={x["id"]}" alt="{h(x["filename"])}" style="max-width:360px;max-height:360px"><p>{h(x["filename"])}</p></div>' for x in images) or '<p>无</p>')
                body += f'''<h3>人工审核回复</h3><form method="post" action="/approve"><input type="hidden" name="id" value="{row_id}"><label>审核人<input name="reviewer" required></label><label>确认后的回复<textarea name="reply" rows="4">{h(row['approved_reply'] or row['draft'])}</textarea></label><button>保存待发布回复</button></form><p>保存后仍需人工在原平台发布，不会自动发送。</p>'''
                if row["urgent"]:
                    body += f'<h3>测试群提醒</h3><form method="post" action="/notify"><input type="hidden" name="id" value="{row_id}"><button>发送到已配置的飞书测试群</button></form>'
                body += '<h3>处理记录</h3>' + table(events, [('created_at','时间'),('action','动作'),('detail','说明')])
                self.reply(page("评价详情 #" + str(row_id), body))
            elif path == "/image":
                image_id = int(parse_qs(parsed_url.query).get("id", ["0"])[0])
                image = db.execute("SELECT mime,local_name FROM review_images WHERE id=?", (image_id,)).fetchone()
                if image is None:
                    self.send_error(404)
                    return
                image_path = DB_PATH.parent / "uploads" / image["local_name"]
                if not image_path.is_file():
                    self.send_error(404)
                    return
                data = image_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", image["mime"])
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
            elif path == "/report":
                total = db.execute("SELECT count(*) FROM reviews").fetchone()[0]
                urgent = db.execute("SELECT count(*) FROM reviews WHERE urgent=1").fetchone()[0]
                pending = db.execute("SELECT count(*) FROM reviews WHERE needs_human=1 AND status!='已解决'").fetchone()[0]
                by_platform = db.execute("SELECT platform,count(*) AS n FROM reviews GROUP BY platform").fetchall()
                by_sentiment = db.execute("SELECT sentiment,count(*) AS n FROM reviews GROUP BY sentiment").fetchall()
                body = f'<p>评价总数：<b>{total}</b>　优先处理：<b>{urgent}</b>　未解决待办：<b>{pending}</b></p><h3>平台分布</h3>'
                by_issue = db.execute("SELECT issues,count(*) AS n FROM reviews WHERE issues!='' GROUP BY issues ORDER BY n DESC LIMIT 10").fetchall()
                body += table(by_platform, [('platform','平台'),('n','数量')]) + '<h3>情绪分布</h3>' + table(by_sentiment, [('sentiment','情绪'),('n','数量')]) + '<h3>常见问题组合</h3>' + table(by_issue, [('issues','问题'),('n','数量')])
                body += '<p>统计来自本地演示记录，不能推断真实商品缺陷率。</p>'
                self.reply(page("反馈报告", body))
            elif path == "/settings":
                rows = db.execute("SELECT * FROM settings").fetchall()
                options = "".join(f'<option>{h(p)}</option>' for p in PLATFORMS)
                body = table(rows, [('platform','平台'),('shop','默认店铺'),('contact','联系路径'),('owner','负责人'),('policy','已核实政策/FAQ'),('notes','说明')])
                body += f'''<h3>修改平台资料</h3><form method="post" action="/settings"><label>平台<select name="platform">{options}</select></label><label>默认店铺<input name="shop" required></label><label>原平台联系路径<input name="contact" required></label><label>负责人<input name="owner"></label><label>已核实政策/FAQ<textarea name="policy"></textarea></label><label>资料说明<textarea name="notes"></textarea></label><button>保存</button></form><p>资料仅供课堂模拟；不要填写未经核实的企业政策。</p>'''
                self.reply(page("平台设置", body))
            else:
                self.send_error(404)
        finally:
            db.close()

    def do_POST(self):
        import cgi
        fields = cgi.FieldStorage(fp=self.rfile, headers=self.headers, environ={"REQUEST_METHOD": "POST", "CONTENT_TYPE": self.headers.get("Content-Type", "")})
        def value(name):
            field = fields[name] if name in fields else None
            return field.value if field is not None and isinstance(field.value, str) else ""
        path = urlparse(self.path).path
        db = connect()
        try:
            if path == "/add":
                platform = value("platform")
                text = value("text")
                images = fields["images"] if "images" in fields else []
                images = images if isinstance(images, list) else [images]
                images = [x for x in images if getattr(x, "filename", None)]
                if platform not in PLATFORMS or not (text.strip() or images):
                    raise ValueError("请选择有效平台并填写评价文字或图片。")
                if len(images) > 4:
                    raise ValueError("每条评价最多上传 4 张图片。")
                image_data = []
                for item in images:
                    data = item.file.read(5 * 1024 * 1024 + 1)
                    if len(data) > 5 * 1024 * 1024:
                        raise ValueError("单张图片不能超过 5 MB。")
                    mime = "image/png" if data.startswith(b"\x89PNG\r\n\x1a\n") else "image/jpeg" if data.startswith(b"\xff\xd8\xff") else ""
                    if not mime:
                        raise ValueError("仅支持 PNG 或 JPEG 图片。")
                    image_data.append((item.filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1], mime, data))
                setting = db.execute("SELECT contact,policy FROM settings WHERE platform=?", (platform,)).fetchone()
                result = analyze_review(text, platform, value("shop"), value("product_id"), setting["contact"], setting["policy"], image_data)
                row_id = save_enriched(db, platform, value("shop"), value("review_id"), value("product_id"), text, image_data, result)
                link = f'<p><a href="/review?id={row_id}">查看分析与审核</a></p>' if row_id else ''
                self.reply(page("评价处理结果", link + '<p><a href="/">返回评价处理</a></p>', "已保存。" if row_id else "记录已存在，未重复导入。"))
            elif path == "/import":
                file = fields["csv"] if "csv" in fields else None
                if file is None or not getattr(file, "filename", None):
                    raise ValueError("请选择 CSV 文件。")
                reader = csv.DictReader(io.StringIO(file.file.read().decode("utf-8-sig")))
                if not {"platform", "shop", "review_id", "text"}.issubset(reader.fieldnames or []):
                    raise ValueError("CSV 缺少必要列。")
                added = duplicate = invalid = 0
                for item in reader:
                    platform, text = (item.get("platform") or "").strip(), (item.get("text") or "").strip()
                    if platform not in PLATFORMS or not text:
                        invalid += 1
                        continue
                    contact = db.execute("SELECT contact FROM settings WHERE platform=?", (platform,)).fetchone()[0]
                    try:
                        ok = save_review(db, platform, item.get("shop") or "", item.get("review_id") or "", item.get("product_id") or "", text, "", analyze(text, contact))
                        added += int(ok)
                        duplicate += int(not ok)
                    except ValueError:
                        invalid += 1
                self.reply(page("导入结果", '<p><a href="/">返回评价处理</a></p>', f"新增 {added} 条；重复 {duplicate} 条；无效 {invalid} 条。"))
            elif path == "/status":
                update_status(db, int(value("id")), value("status"), value("resolution"))
                self.reply(page("处理进度", '<p><a href="/todo">返回待办事项</a></p>', "已保存人工处理进度。"))
            elif path == "/approve":
                row_id = int(value("id"))
                approve_reply(db, row_id, value("reply"), value("reviewer"))
                self.reply(page("人工审核", f'<p><a href="/review?id={row_id}">返回评价详情</a></p>', "已保存待人工发布的回复。"))
            elif path == "/notify":
                row_id = int(value("id"))
                row = db.execute("SELECT * FROM reviews WHERE id=? AND urgent=1", (row_id,)).fetchone()
                if row is None:
                    raise ValueError("仅紧急评价可发送测试群提醒。")
                send_test_alert(row)
                db.execute("UPDATE reviews SET notification_status='已通知测试群' WHERE id=?", (row_id,))
                db.execute("INSERT INTO review_events(review_pk,action,detail) VALUES (?,?,?)", (row_id, "测试群通知", "飞书 Webhook 已确认"))
                db.commit()
                self.reply(page("测试群通知", f'<p><a href="/review?id={row_id}">返回评价详情</a></p>', "测试群通知已发送。"))
            elif path == "/settings":
                if value("platform") not in PLATFORMS or not value("shop").strip() or not value("contact").strip():
                    raise ValueError("请选择有效平台并填写店铺与联系路径。")
                db.execute("UPDATE settings SET shop=?,contact=?,owner=?,notes=?,policy=? WHERE platform=?", (value("shop").strip(), value("contact").strip(), value("owner").strip(), value("notes").strip(), value("policy").strip(), value("platform")))
                db.commit()
                self.reply(page("平台设置", '<p><a href="/settings">返回平台设置</a></p>', "已保存。"))
            else:
                self.send_error(404)
        except (ValueError, UnicodeDecodeError, RuntimeError) as exc:
            self.reply(page("操作未完成", '<p><a href="/">返回首页</a></p>', str(exc)), status=400)
        finally:
            db.close()

    def reply(self, content, status=200):
        data = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    connect().close()
    print("打开 http://127.0.0.1:8501")
    HTTPServer(("127.0.0.1", 8501), Handler).serve_forever()
