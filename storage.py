"""SQLite records and platform settings."""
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
    db.commit()
    return db

def save_review(db, platform, shop, review_id, product_id, text, image_names, result):
    if not all((platform.strip(), shop.strip(), review_id.strip())):
        raise ValueError("请补充平台、店铺和评价编号。")
    try:
        db.execute("INSERT INTO reviews(platform,shop,review_id,product_id,text,image_names,sentiment,issues,urgent,needs_human,reason,draft) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (platform, shop.strip(), review_id.strip(), product_id.strip(), text.strip(), image_names, result.sentiment, "、".join(result.issues), int(result.urgent), int(result.needs_human), result.reason, result.draft))
        db.commit()
        return True
    except sqlite3.IntegrityError:
        return False

def update_status(db, row_id, status, resolution):
    if status == "已解决" and not resolution.strip():
        raise ValueError("标记已解决前，请填写人工核实的处理结果。")
    db.execute("UPDATE reviews SET status=?, resolution=? WHERE id=?", (status, resolution.strip(), row_id))
    db.commit()
