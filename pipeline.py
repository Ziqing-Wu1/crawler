# pipeline.py - 抓取 + 入库主流程（校招/社招共用）
#
# 设计要点：
#  1) 首次运行 / 状态文件不存在 -> 直接全量抓取（满足“首次全量”要求）。
#  2) 后续运行 -> 先探测首页（轻量）：若首页职位集合与数据库总数都未变化，则
#     整轮跳过（满足“没有新记录就跳过本次抓取”要求），避免无谓的 1700+ 页请求。
#  3) 发现变化 -> 全量抓取，幂等 upsert（按 job_type+job_id 冲突合并）。
#  4) 失效标记：全量抓取前先把该类型全部 is_active=false，upsert 时把见到的
#     重新置 true，从而自动识别“已下架/已删除”的职位。
from datetime import datetime, timezone

from config import (
    ENDPOINT, PUBLISHABLE_KEY, ORIGIN, DB_TABLE, SITES,
    PAGINATE_BY_URL, HEADLESS, RESPONSE_WAIT, BETWEEN_PAGE_WAIT,
    MAX_NO_PROGRESS, DEBUG, DEBUG_DIR,
)
from db_client import CloudDB, CloudDBError
from models import parse_job
from browser_scraper import ByteDanceScraper
from state_store import load_state, save_state


def _now_iso():
    return datetime.now(timezone.utc).isoformat()


def run_site(site_key):
    cfg = SITES.get(site_key)
    if not cfg or not cfg.get("enabled"):
        print(f"[{site_key}] 未启用，跳过")
        return None

    job_type = cfg["job_type"]
    print(f"\n===== 开始处理 {site_key} (type={job_type}) =====")
    db = CloudDB(ENDPOINT, PUBLISHABLE_KEY, ORIGIN, DB_TABLE)

    # 1) 探测首页（仅 1 页，轻量）
    state = load_state(site_key)
    site_paginate = cfg.get("paginate_by_url", PAGINATE_BY_URL)
    probe = ByteDanceScraper(
        cfg, max_pages=1, paginate_by_url=site_paginate, headless=HEADLESS,
        response_wait=RESPONSE_WAIT, between_wait=0, max_no_progress=1,
        debug=DEBUG, debug_dir=DEBUG_DIR,
    )
    print(f"[{site_key}] 探测首页 ...")
    page1 = probe.scrape()
    page1_ids = [str(p.get("id")) for p in page1]
    db_count_before = db.count(job_type)

    skip = False
    if state and state.get("page1_ids") == page1_ids and \
            state.get("db_count") == db_count_before:
        skip = True
    if skip:
        print(f"[{job_type}] 首页职位集合与总数均无变化（首页 {len(page1_ids)} 条 / "
              f"DB {db_count_before} 条），跳过本次全量抓取")
        return {"site": site_key, "skipped": True, "db_count": db_count_before}

    # 2) 全量抓取
    print(f"[{site_key}] 检测到变化，开始全量抓取（上限 {cfg['expected_pages']} 页）...")
    full = ByteDanceScraper(
        cfg, max_pages=cfg["expected_pages"], paginate_by_url=site_paginate,
        headless=HEADLESS, response_wait=RESPONSE_WAIT,
        between_wait=BETWEEN_PAGE_WAIT, max_no_progress=MAX_NO_PROGRESS,
        debug=DEBUG, debug_dir=DEBUG_DIR,
    )
    posts = full.scrape()
    print(f"[{site_key}] 共抓取 {len(posts)} 条职位")

    # 3) 入库（幂等 upsert + 失效标记）
    now_iso = _now_iso()
    rows = [parse_job(p, job_type, now_iso) for p in posts]
    existing = db.existing_ids(job_type)
    new_count = sum(1 for r in rows if r["job_id"] not in existing)
    updated_count = len(rows) - new_count
    prev_active = db.count_active(job_type)
    db.deactivate_all(job_type)
    db.upsert(rows)
    active_after = len(rows)
    removed = max(0, prev_active - active_after)

    # 4) 保存状态
    save_state(site_key, {
        "page1_ids": page1_ids,
        "db_count": db.count(job_type),
    })
    print(f"[{site_key}] 写入完成：新增 {new_count}，更新 {updated_count}，"
          f"失效(下架) {removed}，当前有效 {active_after}")
    return {
        "site": site_key, "skipped": False, "total": len(posts),
        "new": new_count, "updated": updated_count,
        "removed": removed, "active": active_after,
    }
