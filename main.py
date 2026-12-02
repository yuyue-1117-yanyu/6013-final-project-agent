"""Dependency-free local web UI for the ReviewCare classroom prototype."""
import csv
import io
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from demo_import import image_path as demo_image_path, import_reviews
from model import run as analyze_review, settings as model_settings
from notifications import send_test_alert
from storage import PLATFORMS, DB_PATH, approve_reply, check_reanalysis, connect, find_cached_reply, replace_analysis, save_assignment, save_enriched, simulate_reply, update_status
from ui import h, page as render_page
import views


def page(title, body, message="", path="/", subtitle=""):
    config = model_settings()
    return render_page(title, body, path=path, subtitle=subtitle, message=message,
                       model_ready=bool(config["DEEPSEEK_API_KEY"] or config["OPENAI_API_KEY"]))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        db = connect()
        try:
            if path == "/":
                body = views.dashboard(db)
                self.reply(page("工作台", body, path=path, subtitle="从评价到回复与服务补救，一处查看"))
            elif path == "/inbox":
                body = views.inbox(db, parse_qs(parsed.query))
                self.reply(page("评价收件箱", body, path=path, subtitle="按平台查看、导入和分析客户评价"))
            elif path == "/replies":
                self.reply(page("回复中心", views.replies(db), path=path, subtitle="区分常规候选、人工确认和待发布回复"))
            elif path == "/todo":
                self.reply(page("人工待办", views.todo(db, parse_qs(parsed.query)), path=path, subtitle="优先处理投诉和判断不清的评价"))
            elif path == "/report":
                self.reply(page("反馈报告", views.report(db), path=path, subtitle="汇总多平台反馈与处理进度"))
            elif path == "/settings":
                self.reply(page("平台与规则", views.settings(db), path=path, subtitle="维护各平台资料，预留接口和授权入口"))
            elif path == "/review":
                try:
                    row_id = int(parse_qs(parsed.query).get("id", ["0"])[0])
                except ValueError:
                    self.send_error(400)
                    return
                row = db.execute("SELECT * FROM reviews WHERE id=?", (row_id,)).fetchone()
                if row is None:
                    self.send_error(404)
                    return
                query = parse_qs(parsed.query)
                from_todo, _ = views.todo_context(query)
                self.reply(page("评价详情", views.detail(db, row, query), path="/todo" if from_todo else path,
                                subtitle="核对原文、图片、分析依据和回复"))
            elif path == "/demo-image":
                image = demo_image_path(parse_qs(parsed.query).get("name", [""])[0])
                if image is None or not image.is_file():
                    self.send_error(404)
                    return
                data = image.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif path == "/image":
                try:
                    image_id = int(parse_qs(parsed.query).get("id", ["0"])[0])
                except ValueError:
                    self.send_error(400)
                    return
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
        def detail_return_url(row_id):
            return views.detail_url(row_id, value("from") == "todo", value("department"))

        path = urlparse(self.path).path
        db = connect()
        try:
            if path == "/add":
                platform = value("platform")
                text = value("text")
                shop, review_id = value("shop").strip(), value("review_id").strip()
                images = fields["images"] if "images" in fields else []
                images = images if isinstance(images, list) else [images]
                images = [x for x in images if getattr(x, "filename", None)]
                if platform not in PLATFORMS or not (text.strip() or images):
                    raise ValueError("请选择有效平台并填写评价文字或图片。")
                if not shop or not review_id:
                    raise ValueError("请补充店铺和评价编号。")
                existing = db.execute(
                    "SELECT * FROM reviews WHERE platform=? AND shop=? AND review_id=?",
                    (platform, shop, review_id),
                ).fetchone()
                if existing and (existing["approved_reply"] or existing["draft"]):
                    self.reply(page("评价处理结果", f'<p><a href="/review?id={existing["id"]}">查看数据库中的回复</a></p>',
                                    "已从数据库读取现有回复，未调用 AI。"))
                    return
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
                config = model_settings()
                provider = config["MODEL_PROVIDER"].lower() or ("deepseek" if config["DEEPSEEK_API_KEY"] else "openai")
                use_ai = bool(config["DEEPSEEK_API_KEY"] if provider == "deepseek" else config["OPENAI_API_KEY"])
                if existing:
                    saved_images = [
                        (item["filename"], item["mime"], (DB_PATH.parent / "uploads" / item["local_name"]).read_bytes())
                        for item in db.execute("SELECT filename,mime,local_name FROM review_images WHERE review_pk=? ORDER BY id", (existing["id"],))
                    ]
                    result = analyze_review(existing["text"], platform, shop, existing["product_id"],
                                            setting["contact"], setting["policy"], saved_images, live=use_ai)
                    replace_analysis(db, existing["id"], result)
                    row_id = existing["id"]
                else:
                    cached_reply = find_cached_reply(db, platform, shop, value("product_id"), text) if not image_data else ""
                    result = analyze_review(text, platform, shop, value("product_id"), setting["contact"],
                                            setting["policy"], image_data, live=use_ai and not cached_reply)
                    if cached_reply:
                        result.draft = cached_reply
                        result.source = "演示规则 · 已确认模板"
                    row_id = save_enriched(db, platform, shop, review_id, value("product_id"), text, image_data, result)
                link = f'<p><a href="/review?id={row_id}">查看分析与审核</a></p>' if row_id else ''
                self.reply(page("评价处理结果", link + '<p><a href="/inbox">返回评价收件箱</a></p>', "已保存。" if row_id else "记录已存在，未重复导入。"))
            elif path == "/import-demo":
                added, duplicates, updated = import_reviews(db)
                self.send_response(303)
                self.send_header("Location", f"/inbox?demo_added={added}&demo_duplicates={duplicates}&demo_updated={updated}")
                self.end_headers()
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
                        shop, review_id, product_id = (item.get(key) or "" for key in ("shop", "review_id", "product_id"))
                        label, sku = (item.get(key) or "" for key in ("platform_label", "sku"))
                        result = analyze_review(text, platform, shop, product_id, contact, "", platform_label=label, sku=sku)
                        ok = save_enriched(db, platform, shop, review_id, product_id, text, (), result,
                                           sku=sku, platform_label=label) is not None
                        added += int(ok)
                        duplicate += int(not ok)
                    except ValueError:
                        invalid += 1
                self.reply(page("导入结果", '<p><a href="/inbox">返回评价收件箱</a></p>', f"新增 {added} 条；重复 {duplicate} 条；无效 {invalid} 条。"))
            elif path == "/status":
                update_status(db, int(value("id")), value("status"), value("resolution"))
                self.reply(page("处理进度", '<p><a href="/todo">返回待办事项</a></p>', "已保存人工处理进度。"))
            elif path == "/assign":
                row_id = int(value("id"))
                save_assignment(db, row_id, value("assigned_department"), value("assigned_owner"), int(value("first_response_hours")))
                self.send_response(303)
                self.send_header("Location", detail_return_url(row_id) + "&assigned=1")
                self.end_headers()
            elif path == "/approve":
                row_id = int(value("id"))
                approve_reply(db, row_id, value("reply"), value("reviewer"),
                              save_template=value("save_template") == "yes", valid_until=value("valid_until"))
                self.reply(page("人工审核", f'<p><a href="{h(detail_return_url(row_id))}">返回评价详情</a></p>', "已保存待人工发布的回复。"))
            elif path == "/simulate":
                row_id = int(value("id"))
                simulate_reply(db, row_id)
                self.reply(page("模拟自动回复", f'<p><a href="{h(detail_return_url(row_id))}">返回评价详情</a></p>', "已模拟处理；没有向平台发送。"))
            elif path == "/reanalyze":
                row_id = int(value("id"))
                row = db.execute("SELECT * FROM reviews WHERE id=?", (row_id,)).fetchone()
                if row is None:
                    raise ValueError("评价不存在。")
                check_reanalysis(db, row_id)
                if row["analysis_source"].startswith("真实模型"):
                    raise ValueError("这条评价已有真实模型结果，请在详情页查看。")
                config = model_settings()
                if not (config["DEEPSEEK_API_KEY"] or config["OPENAI_API_KEY"]):
                    raise ValueError("图文模型尚未配置。")
                setting = db.execute("SELECT contact,policy FROM settings WHERE platform=?", (row["platform"],)).fetchone()
                images = []
                for item in db.execute("SELECT filename,mime,local_name FROM review_images WHERE review_pk=? ORDER BY id", (row_id,)):
                    data = (DB_PATH.parent / "uploads" / item["local_name"]).read_bytes()
                    images.append((item["filename"], item["mime"], data))
                result = analyze_review(row["text"], row["platform"], row["shop"], row["product_id"],
                                        setting["contact"], setting["policy"], images, platform_label=row["platform_label"],
                                        sku=row["sku"], live=True)
                replace_analysis(db, row_id, result)
                self.send_response(303)
                self.send_header("Location", detail_return_url(row_id))
                self.end_headers()
            elif path == "/notify":
                row_id = int(value("id"))
                row = db.execute("SELECT * FROM reviews WHERE id=? AND urgent=1", (row_id,)).fetchone()
                if row is None:
                    raise ValueError("仅紧急评价可发送测试群提醒。")
                if row["test_group_status"] == "已发送":
                    raise ValueError("这条评价已通知测试群，请勿重复发送。")
                send_test_alert(row)
                db.execute("UPDATE reviews SET test_group_status='已发送',notification_status='已通知测试群' WHERE id=?", (row_id,))
                db.execute("INSERT INTO review_events(review_pk,action,detail) VALUES (?,?,?)", (row_id, "测试群通知", "飞书 Webhook 已确认"))
                db.commit()
                self.reply(page("测试群通知", f'<p><a href="{h(detail_return_url(row_id))}">返回评价详情</a></p>', "测试群通知已发送。"))
            elif path == "/settings":
                if value("platform") not in PLATFORMS or not value("shop").strip() or not value("contact").strip():
                    raise ValueError("请选择有效平台并填写店铺与联系路径。")
                db.execute("UPDATE settings SET shop=?,contact=?,owner=?,notes=?,policy=? WHERE platform=?", (value("shop").strip(), value("contact").strip(), value("owner").strip(), value("notes").strip(), value("policy").strip(), value("platform")))
                db.commit()
                self.reply(page("平台设置", '<p><a href="/settings">返回平台设置</a></p>', "已保存。"))
            else:
                self.send_error(404)
        except (ValueError, UnicodeDecodeError, RuntimeError) as exc:
            back = '<p><a href="/inbox">返回评价收件箱</a></p>'
            if value("from") == "todo" and value("id").isascii() and value("id").isdigit():
                back = f'<p><a href="{h(detail_return_url(value("id")))}">返回评价详情</a></p>'
            self.reply(page("操作未完成", back, str(exc)), status=400)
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

