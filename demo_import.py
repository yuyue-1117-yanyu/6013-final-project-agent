"""Classroom fixture transcribed from the supplied, anonymized review screenshots."""

import csv
from functools import lru_cache
from pathlib import Path

from agent import analyze
from model import Result
from storage import save_enriched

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


def import_reviews(db):
    contact = db.execute(
        "SELECT contact FROM settings WHERE platform=?", (PLATFORM,)
    ).fetchone()["contact"]
    prepared = [
        (row, [(name, "image/jpeg", image_path(name).read_bytes()) for name in row["images"]])
        for row in rows()
    ]
    added = 0
    for row, images in prepared:
        basic = analyze(row["text"], contact)
        result = Result(
            sentiment=basic.sentiment,
            issues=basic.issues,
            urgent=basic.urgent,
            needs_human=basic.needs_human or bool(images),
            reason=basic.reason,
            draft=basic.draft,
            source="演示规则",
            evidence=row["text"],
            observations="图片尚未分析，待人工核对或用模型重新分析。" if images else "",
        )
        saved = save_enriched(
            db, PLATFORM, SHOP, row["review_id"], PRODUCT_ID, row["text"], images, result,
            sku=row["sku"], platform_label=row["platform_label"],
            import_source=SOURCE, source_note=row["source_note"],
        )
        added += saved is not None
    return added, len(prepared) - added
