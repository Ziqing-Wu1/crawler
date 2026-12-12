# browser_scraper.py - Playwright 抓取引擎
# 思路：用真实无头 Chromium 打开职位列表页，由站点自身 JS 自动生成 _signature /
# Cookie / CSRF，从根本上绕过字节的反爬。我们拦截 /api/v1/search/job/posts 的
# 响应，按页收集职位。翻页支持两种模式：
#   - PAGINATE_BY_URL=True : 访问 listing_url?page=N（快速、确定性）
#   - PAGINATE_BY_URL=False: 点击“下一页”按钮 / 无限滚动（兼容性更好）
import os
import time
import json

from playwright.sync_api import sync_playwright

API_FRAGMENT = "/api/v1/search/job/posts"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36 Edg/156.0.0.0")


class ByteDanceScraper:
    def __init__(self, site_cfg, max_pages, paginate_by_url=True, headless=True,
                 response_wait=8000, between_wait=0.3, max_no_progress=3,
                 debug=False, debug_dir=None):
        self.cfg = site_cfg
        self.max_pages = max_pages
        self.paginate_by_url = paginate_by_url
        self.headless = headless
        self.response_wait = response_wait
        self.between_wait = between_wait
        self.max_no_progress = max_no_progress
        self.debug = debug
        self.debug_dir = debug_dir
        if self.debug and self.debug_dir:
            os.makedirs(self.debug_dir, exist_ok=True)

    # ---- 浏览器上下文 ----
    def _make_context(self, browser):
        return browser.new_context(
            user_agent=UA,
            locale="zh-CN",
            extra_http_headers={"Accept-Language": "zh-CN,zh;q=0.9"},
        )

    # ---- 响应拦截：收集职位 ----
    def _handle_response(self, collected, seen, resp):
        try:
            if API_FRAGMENT in resp.url and resp.request.method == "POST":
                data = resp.json()
                lst = (data.get("data") or {}).get("job_post_list") or []
                for it in lst:
                    jid = it.get("id")
                    if jid is not None and jid not in seen:
                        seen.add(jid)
                        collected.append(it)
                if self.debug and self.debug_dir:
                    with open(os.path.join(self.debug_dir, f"page_{len(collected)}.json"),
                              "w", encoding="utf-8") as f:
                        json.dump(data, f, ensure_ascii=False)
        except Exception:
            # 非目标响应或解析失败，忽略
            pass

    def _wait_new(self, page, collected, target, timeout_ms):
        deadline = time.time() + timeout_ms / 1000.0
        while len(collected) < target and time.time() < deadline:
            page.wait_for_timeout(400)
        return len(collected) >= target

    def _click_next(self, page):
        # 字节校招站使用自研分页组件：<li title="下一页" class="atsx-pagination-next" aria-disabled="false">
        # “下一页”文字在 title 属性而非按钮文本，且分页器位于页面底部需滚动可见。
        selectors = [
            "li.atsx-pagination-next",
            "li[title='下一页']",
            ".atsx-pagination-next",
            "li[aria-label*='next' i]",
            "a:has-text('下一页')",
            "text=下一页",
        ]
        for sel in selectors:
            try:
                loc = page.locator(sel).first
                if loc.count() == 0:
                    continue
                # 末页判断：aria-disabled="true" 表示已是最后一页，应停止翻页
                dis = loc.get_attribute("aria-disabled")
                if dis and dis.lower() == "true":
                    return False
                try:
                    pdis = loc.locator("xpath=..").get_attribute("aria-disabled")
                    if pdis and pdis.lower() == "true":
                        return False
                except Exception:
                    pass
                loc.scroll_into_view_if_needed()
                # 优先 JS 原生 click：字节自研分页器（atsx-pagination-next）经 Playwright
                # 点击（即便 force=True）常“假成功”而不触发 SPA 翻页处理函数；
                # 已验证 element.click() 可稳定触发（offset 递增）。
                try:
                    page.evaluate(
                        "(s)=>{const el=document.querySelector(s); if(el){el.click(); return true;} return false;}",
                        sel,
                    )
                except Exception:
                    loc.click(force=True, timeout=3000)
                return True
            except Exception:
                continue
        return False

    # ---- 主流程 ----
    def scrape(self):
        collected = []
        seen = set()
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless)
            ctx = self._make_context(browser)
            page = ctx.new_page()
            page.on("response", lambda r: self._handle_response(collected, seen, r))

            # 第 1 页
            page.goto(self.cfg["listing_url"],
                      wait_until="domcontentloaded", timeout=60000)
            self._wait_new(page, collected, 1, self.response_wait)
            # 兜底再等一次（首屏可能较慢）
            if len(collected) == 0:
                self._wait_new(page, collected, 1, self.response_wait)
            if self.debug and self.debug_dir:
                try:
                    with open(os.path.join(self.debug_dir, "page1.html"),
                              "w", encoding="utf-8") as f:
                        f.write(page.content())
                except Exception:
                    pass

            n = 1
            no_progress = 0
            while n < self.max_pages:
                before = len(collected)
                if self.paginate_by_url:
                    url = f"{self.cfg['listing_url']}?page={n + 1}"
                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    except Exception:
                        pass
                    self._wait_new(page, collected, before + 1, self.response_wait)
                    if len(collected) == before:
                        if n == 1:
                            # ?page= 可能不被该站点支持 -> 回退到点击/滚动模式
                            self.paginate_by_url = False
                        else:
                            break  # 真实翻到末页
                if not self.paginate_by_url:
                    clicked = self._click_next(page)
                    if not clicked:
                        try:
                            page.evaluate(
                                "window.scrollTo(0, document.body.scrollHeight)")
                        except Exception:
                            pass
                    self._wait_new(page, collected, before + 1, self.response_wait)
                    if len(collected) == before:
                        no_progress += 1
                        if no_progress >= self.max_no_progress:
                            break
                    else:
                        no_progress = 0
                n += 1
                if self.between_wait:
                    time.sleep(self.between_wait)
            browser.close()
        return collected
