"""SQLite records and platform settings."""
import json
import sqlite3
from pathlib import Path

PLATFORMS = ("淘宝/天猫", "京东", "抖音", "小红书")
DB_PATH = Path(__file__).parent / "data" / "reviewcare.sqlite3"

def connect(path=DB_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path))
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS settings(platform TEXT PRIMARY KEY, shop TEXT NOT NULL DEFAULT '课堂模拟店铺', contact TEXT NOT NULL DEFAULT '原平台客服入口', owner TEXT NOT NULL DEFAULT '待分派', notes TEXT NOT NULL DEFAULT '');
    CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY, platform TEXT NOT NULL, shop TEXT NOT NULL, review_id TEXT NOT NULL, product_id TEXT NOT NULL DEFAULT '', text TEXT NOT NULL DEFAULT '', image_names TEXT NOT NULL DEFAULT '', sentiment TEXT NOT NULL, issues TEXT NOT NULL DEFAULT '', urgent INTEGER NOT NULL DEFAULT 0, needs_human INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL, draft TEXT NOT NULL, status TEXT NOT NULL DEFAULT '待分派', resolution TEXT NOT NULL DEFAULT '', send_status TEXT NOT NULL DEFAULT '未发送（演示）', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(platform,shop,review_id));
    """)
    for p in PLATFORMS:
        db.execute("INSERT OR IGNORE INTO settings(platform) VALUES (?)", (p,))
    db.executescript("""
    CREATE TABLE IF NOT EXISTS review_images(id INTEGER PRIMARY KEY, review_pk INTEGER NOT NULL, filename TEXT NOT NULL, mime TEXT NOT NULL, local_name TEXT NOT NULL, FOREIGN KEY(review_pk) REFERENCES reviews(id));
    CREATE TABLE IF NOT EXISTS review_events(id INTEGER PRIMARY KEY, review_pk INTEGER NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    """)
    additions = {
        "reviews": {"analysis_source": "TEXT NOT NULL DEFAULT '演示规则'", "evidence": "TEXT NOT NULL DEFAULT ''", "observations": "TEXT NOT NULL DEFAULT ''", "missing_info": "TEXT NOT NULL DEFAULT ''", "approved_reply": "TEXT NOT NULL DEFAULT ''", "notification_status": "TEXT NOT NULL DEFAULT '未通知'", "assigned_department": "TEXT NOT NULL DEFAULT ''", "assigned_owner": "TEXT NOT NULL DEFAULT ''", "first_response_hours": "INTEGER", "assigned_at": "TEXT NOT NULL DEFAULT ''"},
        "settings": {"policy": "TEXT NOT NULL DEFAULT ''"},
    }
    additions["reviews"].update({
        field: "TEXT NOT NULL DEFAULT ''"
        for field in ("sku", "platform_label", "import_source", "source_note", "analysis_details")
    })
    for table, columns in additions.items():
        existing = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
        for name, definition in columns.items():
            if name not in existing:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
    auto_alert_urgent(db)
    db.commit()
    return db


def auto_alert_urgent(db):
    """Record each urgent classroom alert once, without contacting an external service."""
    rows = db.execute("SELECT id FROM reviews WHERE urgent=1 AND notification_status='未通知'").fetchall()
    for row in rows:
        db.execute("UPDATE reviews SET notification_status='已自动提醒（演示）' WHERE id=?", (row["id"],))
        db.execute("INSERT INTO review_events(review_pk,action,detail) VALUES (?,?,?)",
                   (row["id"], "自动紧急提醒", "已加入本地优先待办；未向外部群发送"))
    return len(rows)


def save_assignment(db, row_id, department, owner, hours):
    """Persist a classroom assignment and its audit event."""
    from analysis_rules import OWNERS
    row = db.execute("SELECT needs_human,status FROM reviews WHERE id=?", (row_id,)).fetchone()
    if row is None or not row["needs_human"] or row["status"] == "已解决":
        raise ValueError("只有未解决的人工待办可以分派。")
    if department not in OWNERS or not owner.strip() or hours not in (2, 4, 8, 24):
        raise ValueError("请填写有效的部门、负责人和首次处理时限。")
    db.execute("""UPDATE reviews SET assigned_department=?,assigned_owner=?,first_response_hours=?,
        assigned_at=CURRENT_TIMESTAMP,status='处理中' WHERE id=?""",
        (department, owner.strip(), hours, row_id))
    db.execute("INSERT INTO review_events(review_pk,action,detail) VALUES (?,?,?)",
               (row_id, "模拟确认分派", f"{department} / {owner.strip()} / {hours} 小时内首次处理"))
    db.commit()


def find_cached_reply(db, platform, shop, product_id, text):
    """Reuse only an exact text match for the same product, shop and platform."""
    row = db.execute("""SELECT approved_reply,draft FROM reviews
        WHERE platform=? AND shop=? AND product_id=? AND text=? AND image_names=''
          AND (approved_reply!='' OR draft!='')
        ORDER BY (approved_reply!='') DESC,id DESC LIMIT 1""",
        (platform, shop.strip(), product_id.strip(), text.strip()),
    ).fetchone()
    return (row["approved_reply"] or row["draft"]) if row else ""

def save_review(db, platform, shop, review_id, product_id, text, image_names, result):
    if not all((platform.strip(), shop.strip(), review_id.strip())):
        raise ValueError("请补充平台、店铺和评价编号。")
    try:
        db.execute("INSERT INTO reviews(platform,shop,review_id,product_id,text,image_names,sentiment,issues,urgent,needs_human,reason,draft) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (platform, shop.strip(), review_id.strip(), product_id.strip(), text.strip(), image_names, result.sentiment, "、".join(result.issues), int(result.urgent), int(result.needs_human), result.reason, result.draft))
        auto_alert_urgent(db)
        db.commit()
        return True
    except sqlite3.IntegrityError:
        return False

def update_status(db, row_id, status, resolution):
    if status not in ("待分派", "处理中", "待客户补充", "已解决"):
        raise ValueError("请选择有效的处理状态。")
    if status == "已解决" and not resolution.strip():
        raise ValueError("标记已解决前，请填写人工核实的处理结果。")
    db.execute("UPDATE reviews SET status=?, resolution=? WHERE id=?", (status, resolution.strip(), row_id))
    db.commit()


def save_enriched(db, platform, shop, review_id, product_id, text, images, result,
                  *, sku="", platform_label="", import_source="", source_note=""):
    """Save analysis and image bytes atomically; return new row ID or None."""
    import uuid
    from pathlib import Path
    if not all((platform.strip(), shop.strip(), review_id.strip())):
        raise ValueError("请补充平台、店铺和评价编号。")
    if db.execute("SELECT 1 FROM reviews WHERE platform=? AND shop=? AND review_id=?", (platform, shop.strip(), review_id.strip())).fetchone():
        return None
    upload_dir = DB_PATH.parent / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    files = []
    try:
        for filename, mime, data in images:
            local_name = uuid.uuid4().hex + (".png" if mime == "image/png" else ".jpg")
            (upload_dir / local_name).write_bytes(data)
            files.append((filename, mime, local_name))
        cursor = db.execute("""INSERT INTO reviews(platform,shop,review_id,product_id,text,image_names,sentiment,issues,urgent,needs_human,reason,draft,analysis_source,evidence,observations,missing_info,sku,platform_label,import_source,source_note,analysis_details)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (platform, shop.strip(), review_id.strip(), product_id.strip(), text.strip(), "、".join(x[0] for x in files),
             result.sentiment, "、".join(result.issues), int(result.urgent), int(result.needs_human), result.reason,
             result.draft, result.source, result.evidence, result.observations, result.missing_info,
             sku, platform_label, import_source, source_note, json.dumps(result.details, ensure_ascii=False)))
        row_id = cursor.lastrowid
        for filename, mime, local_name in files:
            db.execute("INSERT INTO review_images(review_pk,filename,mime,local_name) VALUES (?,?,?,?)", (row_id, filename, mime, local_name))
        db.execute("INSERT INTO review_events(review_pk,action,detail) VALUES (?,?,?)", (row_id, "导入并分析", result.source))
        auto_alert_urgent(db)
        db.commit()
        return row_id
    except Exception:
        db.rollback()
        for _, _, local_name in files:
            (upload_dir / local_name).unlink(missing_ok=True)
        raise


def approve_reply(db, row_id, reply, reviewer):
    if not reply.strip() or not reviewer.strip():
        raise ValueError("请填写审核人和确认后的回复。")
    db.execute("UPDATE reviews SET approved_reply=?,send_status='待人工复制发布' WHERE id=?", (reply.strip(), row_id))
    db.execute("INSERT INTO review_events(review_pk,action,detail) VALUES (?,?,?)", (row_id, "人工审核", reviewer.strip()))
    db.commit()


def simulate_reply(db, row_id):
    """Classroom-only demonstration; never transmits a platform reply."""
    row = db.execute("SELECT needs_human,urgent,draft,send_status,analysis_details,approved_reply FROM reviews WHERE id=?", (row_id,)).fetchone()
    if row is None or row["needs_human"] or row["urgent"] or not row["draft"]:
        raise ValueError("这条评价不适合模拟自动回复，请先人工审核。")
    if analysis_details(row).get("route", "").startswith("疑似误选") and not row["approved_reply"]:
        raise ValueError("疑似误选评价须先确认草稿。")
    if row["send_status"] == "模拟已发送":
        raise ValueError("这条评价已模拟处理，请勿重复操作。")
    db.execute("UPDATE reviews SET send_status='模拟已发送' WHERE id=?", (row_id,))
    db.execute("INSERT INTO review_events(review_pk,action,detail) VALUES (?,?,?)", (row_id, "模拟自动回复", "仅课堂演示，未向平台发送"))
    db.commit()


def analysis_details(row):
    return json.loads(row["analysis_details"] or "{}")


def check_reanalysis(db, row_id):
    row = db.execute("SELECT approved_reply,send_status FROM reviews WHERE id=?", (row_id,)).fetchone()
    if row is None or row["approved_reply"] or row["send_status"] == "模拟已发送":
        raise ValueError("已审核或已模拟发送的评价不能重新分析。")


def replace_analysis(db, row_id, result):
    check_reanalysis(db, row_id)
    db.execute("""UPDATE reviews SET sentiment=?,issues=?,urgent=?,needs_human=?,reason=?,draft=?,
        analysis_source=?,evidence=?,observations=?,missing_info=?,analysis_details=? WHERE id=?""",
        (result.sentiment, "、".join(result.issues), int(result.urgent), int(result.needs_human),
         result.reason, result.draft, result.source, result.evidence, result.observations,
         result.missing_info, json.dumps(result.details, ensure_ascii=False), row_id))
    db.execute("INSERT INTO review_events(review_pk,action,detail) VALUES (?,?,?)",
               (row_id, "重新分析", result.source))
    auto_alert_urgent(db)
    db.commit()

