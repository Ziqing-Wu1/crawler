#!/usr/bin/env python3
# smoke_campus.py - 冒烟测试：浏览器实抓校招前 N 页并写入云库，验证全链路。
import os, sys
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import SITES, ENDPOINT, PUBLISHABLE_KEY, ORIGIN, DB_TABLE
from browser_scraper import ByteDanceScraper
from db_client import CloudDB
from models import parse_job

PAGES = int(sys.argv[1]) if len(sys.argv) > 1 else 3
cfg = SITES["campus"]
print(f">>> 冒烟：校招抓 {PAGES} 页 (paginate_by_url={cfg.get('expected_pages')})")
sc = ByteDanceScraper(
    cfg, max_pages=PAGES, paginate_by_url=False, headless=True,
    response_wait=12000, between_wait=1.0, max_no_progress=3,
    debug=True, debug_dir=os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug"),
)
posts = sc.scrape()
print(f">>> 抓到 {len(posts)} 条")
if posts:
    print(">>> 首条示例:", posts[0].get("title"), "| id=", posts[0].get("id"))
    print(">>> 末条示例:", posts[-1].get("title"), "| id=", posts[-1].get("id"))
now = datetime.now(timezone.utc).isoformat()
rows = [parse_job(p, "campus", now) for p in posts]
db = CloudDB(ENDPOINT, PUBLISHABLE_KEY, ORIGIN, DB_TABLE)
n = db.upsert(rows)
print(f">>> 写入云库 {n} 行 (upsert on job_type,job_id)")
print(">>> 云库 campus 当前总行数:", db.count("campus"))
print("SMOKE DONE")
