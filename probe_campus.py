#!/usr/bin/env python3
# probe_campus.py - 一次性侦察脚本：看清字节校招站点的真实结构与翻页方式。
# 用法：python probe_campus.py
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright

API = "/api/v1/search/job/posts"
URL = "https://jobs.bytedance.com/campus/position"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36 Edg/156.0.0.0")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug")
os.makedirs(OUT, exist_ok=True)

captured = []
def on_response(resp):
    try:
        if API in resp.url and resp.request.method == "POST":
            data = resp.json()
            captured.append(data)
            print(f"[API] url={resp.url[:120]}")
            d = data.get("data") or {}
            print(f"     keys={list(data.keys())} | data.keys={list(d.keys())}")
            print(f"     job_post_list len={len(d.get('job_post_list') or [])}")
            if "total" in d: print(f"     total={d.get('total')}")
            if "count" in d: print(f"     count={d.get('count')}")
    except Exception as e:
        print("[API] parse fail:", e)

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    ctx = b.new_context(user_agent=UA, locale="zh-CN", accept_language="zh-CN,zh;q=0.9")
    page = ctx.new_page()
    page.on("response", on_response)
    print(">>> goto", URL)
    page.goto(URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(6000)
    # 存 HTML 与截图
    with open(os.path.join(OUT, "probe_page.html"), "w", encoding="utf-8") as f:
        f.write(page.content())
    page.screenshot(path=os.path.join(OUT, "probe_page.png"), full_page=False)
    print(">>> saved probe_page.html / probe_page.png")
    # 找翻页控件
    for txt in ["下一页", "下一頁", "Next", "加载更多", "查看更多"]:
        n = page.locator(f"text={txt}").count()
        if n: print(f"[pager] found text '{txt}': {n}")
    # 常见分页 class
    for sel in [".pagination", ".ant-pagination", "[class*='pagination']",
                "[class*='Pagination']", "[class*='page-next']", "[class*='next']"]:
        n = page.locator(sel).count()
        if n: print(f"[pager] selector '{sel}': {n}")
    # 滚动探测无限滚动
    before = len(captured)
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(4000)
    after = len(captured)
    print(f"[scroll] captured before={before} after={after} (增长={after-before} -> "
          f"{'疑似无限滚动' if after>before else '非无限滚动'})")
    # 存第一页响应
    if captured:
        with open(os.path.join(OUT, "probe_api1.json"), "w", encoding="utf-8") as f:
            json.dump(captured[0], f, ensure_ascii=False)
        print(">>> saved probe_api1.json (first API response)")
        # 打印第一条职位结构
        lst = (captured[0].get("data") or {}).get("job_post_list") or []
        if lst:
            print(">>> first job keys:", list(lst[0].keys()))
    b.close()
print("DONE")
