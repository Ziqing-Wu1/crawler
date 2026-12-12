#!/usr/bin/env python3
# backfill_categories.py - 从已入库的 raw_json.job_category 重新计算分类字段，
# 并 merge-upsert 回 bytedance_jobs（只更新分类相关列，不动其它字段）。
# 用途：修复历史上因 models.py 提取字段名错误导致 category_name 为空的问题。
# 用法： python backfill_categories.py
import json, sys, os, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import ENDPOINT, PUBLISHABLE_KEY, ORIGIN, DB_TABLE

EP = ENDPOINT.rstrip("/")
KEY = PUBLISHABLE_KEY
RHEAD = {"x-wb-webapp-access-key": KEY, "Origin": ORIGIN, "Accept": "application/json"}
WHEAD = {"x-wb-webapp-access-key": KEY, "Origin": ORIGIN,
         "Content-Type": "application/json", "Prefer": "resolution=merge-duplicates"}
BASE = f"{EP}/.cloud/database/rest/{DB_TABLE}"


def fetch_all():
    rows, off, lim = [], 0, 1000
    while True:
        url = f"{BASE}?select=job_id,job_type,raw_json&limit={lim}&offset={off}"
        with urllib.request.urlopen(urllib.request.Request(url, headers=RHEAD), timeout=60) as r:
            data = json.loads(r.read().decode())
        if not data:
            break
        rows.extend(data)
        if len(data) < lim:
            break
        off += lim
    return rows


def compute(row):
    raw = row.get("raw_json") or {}
    cat = raw.get("job_category") or {}
    if not isinstance(cat, dict):
        cat = {}
    parent = cat.get("parent") or {}
    if not isinstance(parent, dict):
        parent = {}
    pname = parent.get("name")
    name = cat.get("name")
    if not pname:  # 顶级分类（depth=1，无 parent）自身即一级分类
        pname = name
    full = (f"{pname} / {name}") if (pname and pname != name) else name
    return {
        "job_id": row["job_id"],
        "job_type": row["job_type"],
        "category_id": str(cat["id"]) if cat.get("id") is not None else None,
        "category_parent_name": pname,
        "category_name": full,
        "category_en_name": cat.get("en_name"),
    }


def upsert(batch):
    url = f"{BASE}?on_conflict=job_type,job_id"
    req = urllib.request.Request(url, data=json.dumps(batch).encode(),
                                 method="POST", headers=WHEAD)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status
    except urllib.error.HTTPError as e:
        print("  upsert HTTP", e.code, e.read().decode()[:300])
        return None


def main():
    rows = fetch_all()
    print(f">>> 读取 {len(rows)} 行，开始回填分类 ...")
    updated = 0
    batch = []
    for row in rows:
        batch.append(compute(row))
        if len(batch) >= 500:
            upsert(batch)
            updated += len(batch)
            print(f"    已处理 {updated}/{len(rows)}")
            batch = []
    if batch:
        upsert(batch)
        updated += len(batch)
        print(f"    已处理 {updated}/{len(rows)}")
    print(f">>> 完成，共更新 {updated} 行")


if __name__ == "__main__":
    main()
