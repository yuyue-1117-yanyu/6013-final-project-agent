"""Classroom fixture transcribed from the supplied, anonymized review screenshots."""

import csv
from functools import lru_cache
from pathlib import Path

from analysis_rules import rule_facts
from model import make_result
from storage import replace_analysis, save_enriched

ASSETS = Path(__file__).with_name("demo_reviews")
PLATFORM = "淘宝/天猫"
SHOP = "MINISO名创优品旗舰店"
PRODUCT_ID = "DEMO-MINISO-UNDERWEAR"
PRODUCT_NAME = "MINISO 一次性内裤"
SOURCE = "淘宝评价截图 · 模拟商家导出"


@lru_cache(maxsize=1)
def rows():
    with (ASSETS / "miniso_export.csv").open(encoding="utf-8", newline="") as file:
        return [
            {**row, "images": row["images"].split("|") if row["images"] else []}
            for row in csv.DictReader(file)
        ]


def image_path(name):
    if any(name in row["images"] for row in rows()):
        return ASSETS / name
    return None


def demo_analysis(row):
    notes = {
        "opened-box.jpg": ("佐证", "预设观察：红色外箱可见开口，内包装状态无法从图中确认。"),
        "locker-payment.jpg": ("补充", "预设观察：图中可见丰巢 0.50 元支付记录，无法判断费用原因。"),
        "positive-packaging-front.jpg": ("普通晒图", "预设观察：展示商品包装正面。"),
        "positive-packaging-back.jpg": ("普通晒图", "预设观察：展示商品包装背面。"),
        "positive-product.jpg": ("普通晒图", "预设观察：展示商品外观。"),
    }
    images = [
        {"number": i, "relation": notes[name][0], "observation": notes[name][1]}
        for i, name in enumerate(row["images"], 1)
    ]
    facts = rule_facts(row["text"], len(images), images)
    if row["review_id"] == "MINISO-DEMO-001":
        facts["missing"] = "内包装是否完好、商品是否齐全、外箱开口的原因均待核实。"
        facts["issues"][0]["image_numbers"] = [1]
    return make_result(facts, row["text"], row["platform_label"], "课堂预设分析")


def import_reviews(db):
    prepared = [
        (row, [(name, "image/jpeg", image_path(name).read_bytes()) for name in row["images"]])
        for row in rows()
    ]
    added = updated = 0
    for row, images in prepared:
        result = demo_analysis(row)
        saved = save_enriched(
            db, PLATFORM, SHOP, row["review_id"], PRODUCT_ID, row["text"], images, result,
            sku=row["sku"], platform_label=row["platform_label"],
            import_source=SOURCE, source_note=row["source_note"],
        )
        if saved is not None:
            added += 1
            continue
        existing = db.execute(
            """SELECT id FROM reviews WHERE platform=? AND shop=? AND review_id=?
               AND import_source=? AND analysis_source='演示规则' AND analysis_details=''
               AND approved_reply='' AND send_status!='模拟已发送'""",
            (PLATFORM, SHOP, row["review_id"], SOURCE),
        ).fetchone()
        if existing:
            replace_analysis(db, existing["id"], result)
            updated += 1
    return added, len(prepared) - added - updated, updated
