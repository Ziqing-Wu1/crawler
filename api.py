# api.py - 读侧服务（项目二升级第 ④ 步）
# 作用：让浏览器"现问现取"云库数据，替代 20MB 的静态快照 jobs_report.html。
# 两个路由服务两种客人：
#   GET /      -> 给人看的 HTML 页面（菜单）
#   GET /jobs  -> 给程序用的 JSON 数据（菜）
#   GET /ping  -> 健康检查（服务活着的证据）
# 跑法：python -m uvicorn api:app --port 8000
# 验证：浏览器打开 http://127.0.0.1:8000/ ；接口调试页 http://127.0.0.1:8000/docs
# 安全：key 只活在进程内存（经 config 读取 .env/环境变量），从不进 HTTP 响应；
#       只开 GET——云库匿名权限可写，写接口不暴露（见 DECISIONS.md D-T007）。
import json
import os
import sys
import urllib.parse
import urllib.request

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import ENDPOINT, PUBLISHABLE_KEY, ORIGIN, DB_TABLE

app = FastAPI(title="字节招聘读侧服务", version="0.1")

# 云库 REST 数据面（复用 fetch_all() 验证过的鉴权头组合）
BASE = f"{ENDPOINT.rstrip('/')}/.cloud/database/rest/{DB_TABLE}"
HEADERS = {
    "x-wb-webapp-access-key": PUBLISHABLE_KEY,
    "Origin": ORIGIN,
    "Accept": "application/json",
}

# 报告页需要的列（不拉 description/requirement 等大字段，控制响应体积）
SELECT_COLS = (
    "job_id,title,job_type,city_name,category_parent_name,subject_name,"
    "recruit_type_name,education,experience,min_salary,max_salary,"
    "publish_time_at,is_active"
)


@app.get("/ping")
def ping():
    """健康检查：第一次实验——证明有个进程一直在等门铃。"""
    return {"ok": True}


@app.get("/jobs")
def jobs(city: str = "", category: str = "", limit: int = 20, offset: int = 0):
    """岗位列表：分页 + 可选过滤（城市 / 一级职能）。

    浏览器每次点击筛选 = 一次这里的请求 = 云库一次查询 = 数据是活的。
    """
    params = [
        f"select={SELECT_COLS}",
        f"limit={min(limit, 100)}",          # 服务端也限页：不替云库打破它的规矩
        f"offset={offset}",
        "order=publish_time_at.desc.nullslast",
    ]
    if city:
        params.append(f"city_name=eq.{urllib.parse.quote(city)}")
    if category:
        params.append(f"category_parent_name=eq.{urllib.parse.quote(category)}")

    req = urllib.request.Request(f"{BASE}?{'&'.join(params)}", headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        rows = json.loads(resp.read().decode())
    # 薪资字段全空（见 analytics 数据质量审计），读侧给"面议"兜底
    for r in rows:
        if r.get("min_salary") is None and r.get("max_salary") is None:
            r["salary"] = "面议"
    return rows


@app.get("/", response_class=HTMLResponse)
def index():
    """页面（第一次请求）：骨架 + fetch 指令。数据来自第二次请求 /jobs。

    HTML 写成字符串是教学用最简形态；真实项目会拆成独立前端文件。
    页面与数据同端口 -> 同源 -> CORS 不出场。
    """
    return """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>字节招聘 · 在线版</title>
<style>
 body { font-family: -apple-system, "Microsoft YaHei", sans-serif; max-width: 900px;
        margin: 24px auto; padding: 0 16px; color: #222; }
 h1 { font-size: 20px; } .bar { display: flex; gap: 8px; margin: 14px 0; }
 select, button { padding: 7px 12px; font-size: 14px; border-radius: 6px;
                  border: 1px solid #ccc; }
 .meta { color: #888; font-size: 13px; }
 table { width: 100%; border-collapse: collapse; margin-top: 10px; }
 th, td { text-align: left; padding: 7px 10px; border-bottom: 1px solid #eee;
          font-size: 13px; }
 th { background: #fafafa; }
 .tag { padding: 1px 8px; border-radius: 10px; font-size: 11px; background: #e6f4ff; color: #0958d9; }
</style></head><body>
<h1>字节跳动校招岗位 · 在线查询</h1>
<div class="bar">
  <select id="city"><option value="">全部城市</option></select>
  <select id="cat"><option value="">全部职能</option></select>
  <button onclick="load(0)">查询</button>
  <span class="meta" id="meta"></span>
</div>
<table><thead><tr>
  <th>职位</th><th>城市</th><th>职能</th><th>项目</th><th>薪资</th><th>发布</th>
</tr></thead><tbody id="tb"><tr><td colspan="6">加载中...</td></tr></tbody></table>
<script>
// 第二次请求：浏览器里的 JS 向自己的服务喊话要数据
async function load(offset) {
  const city = document.getElementById('city').value;
  const cat  = document.getElementById('cat').value;
  const q = new URLSearchParams({ city, category: cat, limit: 20, offset });
  const r = await fetch('/jobs?' + q.toString());   // 同源，无需担心 CORS
  const rows = await r.json();
  document.getElementById('tb').innerHTML = rows.map(x => '<tr>'
    + '<td><b>' + esc(x.title) + '</b></td>'
    + '<td>' + esc(x.city_name || '') + '</td>'
    + '<td>' + esc(x.category_parent_name || '未分类') + '</td>'
    + '<td>' + esc(x.subject_name || '—') + '</td>'
    + '<td>' + (x.salary || '面议') + '</td>'
    + '<td>' + esc((x.publish_time_at || '').slice(0, 10)) + '</td>'
    + '</tr>').join('') || '<tr><td colspan="6">无结果</td></tr>';
  document.getElementById('meta').textContent = '本次返回 ' + rows.length + ' 条（分页每页 20）';
}
function esc(s) { return (s == null ? '' : String(s))
  .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

// 初始化：第一次请求拿到页面后，先取筛选项可选值，再加载第一页
(async function init() {
  const all = await (await fetch('/jobs?limit=100&offset=0')).json();
  // 简化实现：从首页 100 条里取城市/职能去重（教学版足够；正式版应有 /facets 接口）
  const cities = [...new Set(all.map(x => x.city_name).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'zh'));
  const cats   = [...new Set(all.map(x => x.category_parent_name).filter(Boolean))];
  const cs = document.getElementById('city'), ct = document.getElementById('cat');
  cities.forEach(c => cs.insertAdjacentHTML('beforeend', '<option>' + c + '</option>'));
  cats.forEach(c => ct.insertAdjacentHTML('beforeend', '<option>' + c + '</option>'));
  load(0);
})();
</script></body></html>"""
