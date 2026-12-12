#!/usr/bin/env python3
# run_all.py - 依次执行校招 + 社招，供 WorkBuddy 定时任务每小时调用
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pipeline import run_site

if __name__ == "__main__":
    results = []
    for site in ["campus", "social"]:
        try:
            results.append(run_site(site))
        except Exception as e:
            print(f"[ERROR] {site} 执行失败: {e}")
            traceback.print_exc()
            results.append({"site": site, "error": str(e)})
    print("ALL DONE:", results)
    # 抓取完成后自动刷新可查看的 HTML 报告（jobs_report.html）
    try:
        import view_jobs
        rows = view_jobs.fetch_all()
        with open(view_jobs.OUT_HTML, "w", encoding="utf-8") as f:
            f.write(view_jobs.build_html(rows))
        print(f"[report] 已刷新报告: {view_jobs.OUT_HTML}（{len(rows)} 条）")
    except Exception as e:
        print(f"[report] 报告生成失败: {e}")
