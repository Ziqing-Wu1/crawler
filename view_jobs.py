#!/usr/bin/env python3
# view_jobs.py - 从 WorkBuddy 云数据库读取 bytedance_jobs，生成可查看的 HTML 报告。
# 特性：城市 / 学历 / 类型 / 状态筛选；左侧"招聘项目"两级树形复选框筛选（实习/正式 -> 项目）；
#       顶部岗位职能分类 chip 多选 + 汇总视图；薪资为空显示"面议"；点击岗位弹出完整详情
#       （职位介绍、任职要求全文、地点、城市、招聘类型等）。
# 用法： python view_jobs.py            # 生成 jobs_report.html + 终端统计
#       python view_jobs.py --open      # 生成并尝试用默认浏览器打开
import os, sys, re, json, argparse, webbrowser, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import ENDPOINT, PUBLISHABLE_KEY, ORIGIN, DB_TABLE

OUT_HTML = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs_report.html")

# 只拉报告需要的列（不拉 raw_json，减小体积、加快生成）
SELECT_COLS = (
    "job_id,title,job_type,city_name,category_name,category_parent_name,education,experience,"
    "min_salary,max_salary,currency,address,head_count,job_function,subject_name,"
    "description,requirement,recruit_type_name,recruit_type_parent_name,"
    "publish_time_at,is_active,city_list"
)

# 学历推断规则（校招 API 不返回结构化学历，从要求/介绍文本里提取）
EDU_RULES = [
    ("博士", re.compile(r"博士")),
    ("硕士", re.compile(r"硕士")),
    ("本科", re.compile(r"本科")),
    ("大专", re.compile(r"大专|专科")),
    ("学历不限", re.compile(r"学历不限|专业不限")),
]


def guess_edu(row):
    text = " ".join([
        row.get("requirement") or "",
        row.get("description") or "",
        row.get("education") or "",
    ])
    for label, pat in EDU_RULES:
        if pat.search(text):
            return label
    return ""


def fetch_all():
    """分页拉取全部行（PostgREST 默认单页上限 1000）。"""
    base = f"{ENDPOINT.rstrip('/')}/.cloud/database/rest/{DB_TABLE}"
    headers = {
        "x-wb-webapp-access-key": PUBLISHABLE_KEY,
        "Origin": ORIGIN,
        "Accept": "application/json",
    }
    rows, offset, limit = [], 0, 1000
    while True:
        url = (f"{base}?select={SELECT_COLS}"
               f"&order=publish_time_at.desc.nullslast"
               f"&limit={limit}&offset={offset}")
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            print("云库读取失败 HTTP", e.code, e.read().decode()[:300])
            break
        if not data:
            break
        for r in data:
            r["edu_guess"] = guess_edu(r)
        rows.extend(data)
        if len(data) < limit:
            break
        offset += limit
    return rows


def build_html(rows):
    safe = json.dumps(rows, ensure_ascii=False)
    html = r"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>字节招聘职位 - 抓取结果</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
         margin: 0; background: #f5f6f8; color: #222; }
  header { background: #1f2229; color: #fff; padding: 14px 20px; }
  header h1 { margin: 0; font-size: 18px; }
  header .sub { font-size: 12px; color: #b9bdc7; margin-top: 3px; }
  .layout { display: flex; align-items: flex-start; }
  /* 左侧招聘项目树 */
  .sidebar { width: 250px; flex: none; background: #fff; border-right: 1px solid #e5e7eb;
             position: sticky; top: 0; align-self: flex-start; max-height: 100vh; overflow-y: auto;
             padding: 14px 14px 30px; }
  .sideTitle { font-size: 14px; font-weight: 700; color: #1f2229; margin-bottom: 10px;
               display: flex; justify-content: space-between; align-items: center; }
  .sideTitle .clearTree { font-size: 12px; color: #cf1322; cursor: pointer; font-weight: 400; }
  .tnode { margin: 4px 0; }
  .pnode { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: 13.5px; cursor: pointer; user-select: none; }
  .pcaret { width: 14px; display: inline-block; transition: transform .15s; color: #888; font-size: 11px; }
  .pnode.collapsed .pcaret { transform: rotate(-90deg); }
  .ckids { margin: 3px 0 5px; }
  .ckids.hide { display: none; }
  .cnode { display: flex; align-items: center; gap: 6px; font-weight: 400; font-size: 13px;
           margin: 3px 0 3px 22px; cursor: pointer; user-select: none; }
  .ccount { color: #aaa; font-size: 11px; }
  .treeEmpty { color: #999; font-size: 12px; padding: 6px 0; }
  .main { flex: 1; min-width: 0; }
  .bar { padding: 12px 20px; display: flex; gap: 10px; flex-wrap: wrap;
         background: #fff; border-bottom: 1px solid #e5e7eb; position: sticky; top: 0; z-index: 5; }
  .bar input, .bar select { padding: 7px 10px; border: 1px solid #d1d5db; border-radius: 6px; font-size: 14px; }
  .bar input[type=text] { flex: 1; min-width: 200px; }
  .stat { padding: 10px 20px; color: #555; font-size: 13px; line-height: 1.8; }
  .stat b { color: #1f2229; }
  table { width: 100%; border-collapse: collapse; background: #fff; }
  th, td { padding: 9px 12px; border-bottom: 1px solid #eee; text-align: left; font-size: 13px; vertical-align: top; }
  th { background: #fafafa; position: sticky; top: 64px; cursor: pointer; user-select: none; white-space: nowrap; }
  tr.row { cursor: pointer; }
  tr.row:hover { background: #f0f7ff; }
  .tag { display: inline-block; padding: 1px 7px; border-radius: 10px; font-size: 11px; }
  .campus { background: #e6f4ff; color: #0958d9; }
  .social { background: #fff1f0; color: #cf1322; }
  .off { background: #f0f0f0; color: #999; }
  .on  { background: #e6fffb; color: #08979c; }
  .cnt { align-self: center; color: #888; font-size: 13px; }
  a { color: #0958d9; text-decoration: none; }
  .desc { color: #666; max-width: 420px; }
  /* 抽屉 */
  .mask { position: fixed; inset: 0; background: rgba(0,0,0,.35); display: none; z-index: 20; }
  .drawer { position: fixed; top: 0; right: 0; height: 100%; width: min(560px, 92vw);
            background: #fff; box-shadow: -4px 0 24px rgba(0,0,0,.18); transform: translateX(100%);
            transition: transform .25s ease; z-index: 21; display: flex; flex-direction: column; }
  .drawer.show { transform: translateX(0); }
  .drawer .dhead { padding: 16px 20px; border-bottom: 1px solid #eee; display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
  .drawer .dhead h2 { margin: 0; font-size: 17px; line-height: 1.4; }
  .drawer .close { border: none; background: #f0f0f0; border-radius: 50%; width: 30px; height: 30px; cursor: pointer; font-size: 16px; flex: none; }
  .drawer .dbody { padding: 16px 20px; overflow-y: auto; flex: 1; }
  .kv { display: flex; flex-wrap: wrap; gap: 8px 18px; margin: 0 0 14px; }
  .kv .item { font-size: 13px; }
  .kv .item .k { color: #999; margin-right: 4px; }
  .kv .item .v { color: #222; font-weight: 500; }
  .sec { margin: 18px 0 6px; font-size: 14px; font-weight: 600; color: #1f2229; border-left: 3px solid #0958d9; padding-left: 8px; }
  .txt { white-space: pre-wrap; word-break: break-word; font-size: 13.5px; line-height: 1.85; color: #333; background: #fafafa; border: 1px solid #eee; border-radius: 8px; padding: 12px 14px; }
  .loading { padding: 40px; text-align: center; color: #999; }
  .chip { cursor: pointer; display: inline-block; padding: 2px 9px; margin: 2px 5px 2px 0;
          background: #eef2ff; border: 1px solid #dbe4ff; border-radius: 11px; font-size: 12px; color: #364fc7; }
  .chip:hover { background: #dbe4ff; }
  .chip.clear { background: #fff1f0; border-color: #ffccc7; color: #cf1322; }
  .chip.active { background: #cf1322; color: #fff; border-color: #cf1322; }
  .btn { padding: 7px 14px; border: 1px solid #d1d5db; border-radius: 6px; background: #fff; cursor: pointer; font-size: 14px; }
  .btn:hover { background: #f0f7ff; }
  .hint { padding: 10px 20px; color: #999; font-size: 12px; }
  /* 自定义复选框观感 */
  .pnode input[type=checkbox], .cnode input[type=checkbox] { width: 15px; height: 15px; accent-color: #0958d9; cursor: pointer; }
</style></head><body>
<header><h1>字节跳动招聘职位抓取结果</h1>
  <div class="sub">数据来源：WorkBuddy 云数据库 bytedance_jobs · 点击任意岗位查看完整职位介绍与任职要求</div></header>
<div class="layout">
  <aside class="sidebar">
    <div class="sideTitle">招聘项目<span class="clearTree" id="clearTree">清除</span></div>
    <div id="tree"></div>
  </aside>
  <div class="main">
    <div class="bar">
      <input type="text" id="q" placeholder="搜索职位名 / 城市 / 类别 / 描述...">
      <select id="type"><option value="">全部类型</option><option value="campus">校招</option><option value="social">社招</option></select>
      <select id="city"><option value="">全部城市</option></select>
      <select id="edu"><option value="">全部学历</option></select>
      <select id="active"><option value="">全部状态</option><option value="true">在招</option><option value="false">已下架</option></select>
      <button id="toggleView" class="btn">📊 汇总视图</button>
      <span class="cnt" id="cnt"></span>
    </div>
    <div class="stat" id="stat"></div>
    <div id="listWrap"><table><thead><tr>
      <th data-k="title">职位</th><th data-k="job_type">类型</th><th data-k="city_name">城市</th>
      <th data-k="subject_name">项目</th><th data-k="category_name">类别</th><th data-k="edu_guess">学历</th>
      <th data-k="experience">经验</th><th data-k="salary">薪资</th>
      <th data-k="publish_time_at">发布时间</th><th data-k="is_active">状态</th>
    </tr></thead><tbody id="tb"></tbody></table></div>
    <div id="sumWrap" style="display:none"><table><thead><tr>
      <th>分类</th><th>岗位数</th><th>在招</th><th>城市分布(Top5)</th><th>示例岗位</th>
    </tr></thead><tbody id="sumTb"></tbody></table>
    <div class="hint">点击某一行可筛选该分类并返回列表视图</div></div>
  </div>
</div>

<div class="mask" id="mask"></div>
<aside class="drawer" id="drawer"><div class="dhead">
  <h2 id="d-title"></h2>
  <button class="close" id="d-close" aria-label="关闭">×</button>
</div><div class="dbody" id="d-body"></div></aside>

<script>
const ROWS = __ROWS__;
const tb = document.getElementById('tb');
const q = document.getElementById('q');
const type = document.getElementById('type');
const city = document.getElementById('city');
const edu = document.getElementById('edu');
const active = document.getElementById('active');
const cnt = document.getElementById('cnt');
const stat = document.getElementById('stat');
const listWrap = document.getElementById('listWrap');
const sumWrap = document.getElementById('sumWrap');
const sumTb = document.getElementById('sumTb');
const toggleView = document.getElementById('toggleView');
const treeEl = document.getElementById('tree');
const selectedCats = new Set();  // 岗位职能分类多选

function esc(s){ return (s==null?'':String(s)).replace(/[&<>"']/g, c => (
  {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

function salary(r){ const a=r.min_salary, b=r.max_salary, c=r.currency||'';
  if(a==null && b==null) return '面议/不公开';
  if(a!=null && b!=null) return a+' ~ '+b+(c?(' '+c):'');
  return (a!=null?a:b)+(c?(' '+c):''); }

// ---------- 招聘项目树（实习/正式 -> 项目）----------
// 数据结构：TREE[parent] = [child,...]；childCount["p\u0001c"] = n
const TREE = {};
const childCount = {};
const parentCount = {};
function keyOf(p,c){ return JSON.stringify([p,c]); }
ROWS.forEach(r=>{
  const p = r.recruit_type_name || '未分类';
  const c = r.subject_name || '未指定项目';
  if(!TREE[p]) TREE[p] = [];
  if(!TREE[p].includes(c)) TREE[p].push(c);
  const k = p + '\u0001' + c;
  childCount[k] = (childCount[k]||0)+1;
  parentCount[p] = (parentCount[p]||0)+1;
});
const treeSel = new Set(); // 存 keyOf(p,c)

function buildTree(){
  const parents = Object.keys(TREE).sort((a,b)=>a.localeCompare(b,'zh'));
  if(!parents.length){ treeEl.innerHTML = '<div class="treeEmpty">暂无项目数据</div>'; return; }
  let html = '';
  parents.forEach(p=>{
    const kids = TREE[p].slice().sort((a,b)=>(childCount[p+'\u0001'+b]||0)-(childCount[p+'\u0001'+a]||0));
    html += '<div class="tnode" data-p="'+esc(p)+'">'
      + '<div class="pnode" data-toggle="'+esc(p)+'"><span class="pcaret">&#9662;</span>'
      + '<input type="checkbox" data-pcheck="'+esc(p)+'">'
      + '<b>'+esc(p)+'</b> <span class="ccount">'+parentCount[p]+'</span></div>'
      + '<div class="ckids">'
      + kids.map(c=>'<div class="cnode" data-togglec="'+esc(p)+'"><input type="checkbox" data-c="'+esc(keyOf(p,c))+'">'
        + '<span>'+esc(c)+'</span> <span class="ccount">'+childCount[p+'\u0001'+c]+'</span></div>').join('')
      + '</div></div>';
  });
  treeEl.innerHTML = html;
  // 父级：点击文字/箭头展开折叠；勾选 = 全选/取消子项
  treeEl.querySelectorAll('.pnode').forEach(pn=>{
    const p = pn.dataset.toggle;
    pn.querySelector('.pcaret').onclick = (e)=>{ e.stopPropagation(); toggleKids(pn); };
    pn.querySelector('input[type=checkbox]').onclick = (e)=>{ e.stopPropagation(); syncParent(p); applyTree(); };
    pn.querySelector('b').onclick = (e)=>{ e.stopPropagation(); toggleKids(pn); };
  });
  treeEl.querySelectorAll('.cnode').forEach(cn=>{
    cn.querySelector('input[type=checkbox]').onclick = (e)=>{ e.stopPropagation(); syncParentAfterChild(cn); applyTree(); };
    cn.querySelector('span').onclick = (e)=>{ e.stopPropagation(); const cb=cn.querySelector('input'); cb.checked=!cb.checked; syncParentAfterChild(cn); applyTree(); };
  });
}
function toggleKids(pn){
  const tn = pn.closest('.tnode');
  const kids = tn.querySelector('.ckids');
  const hidden = kids.classList.toggle('hide');
  pn.classList.toggle('collapsed', hidden);
}
function syncParent(p){
  const tn = treeEl.querySelector('.tnode[data-p="'+CSS.escape(p)+'"]');
  if(!tn) return;
  const pcb = tn.querySelector('input[data-pcheck]');
  const cbs = [...tn.querySelectorAll('input[data-c]')];
  if(pcb.checked){ cbs.forEach(cb=>{ treeSel.add(cb.value); cb.checked=true; }); }
  else { cbs.forEach(cb=>{ treeSel.delete(cb.value); cb.checked=false; }); }
}
function syncParentAfterChild(cn){
  const tn = cn.closest('.tnode');
  const p = tn.dataset.p;
  const pcb = tn.querySelector('input[data-pcheck]');
  const cbs = [...tn.querySelectorAll('input[data-c]')];
  const checked = cbs.filter(cb=>cb.checked).length;
  cbs.forEach(cb=>{ if(cb.checked) treeSel.add(cb.value); else treeSel.delete(cb.value); });
  pcb.checked = (checked === cbs.length);
  pcb.indeterminate = (checked > 0 && checked < cbs.length);
}
function clearTree(){
  treeSel.clear();
  treeEl.querySelectorAll('input[type=checkbox]').forEach(cb=>{ cb.checked=false; cb.indeterminate=false; });
  applyTree();
}
function applyTree(){ render(); }
document.getElementById('clearTree').onclick = clearTree;

// 动态填充城市 / 学历下拉
(function(){
  const cities = {}, edus = {};
  ROWS.forEach(r=>{ if(r.city_name) cities[r.city_name]=1; if(r.edu_guess) edus[r.edu_guess]=1; });
  Object.keys(cities).sort((a,b)=>a.localeCompare(b,'zh')).forEach(c=>{
    const o=document.createElement('option'); o.value=c; o.textContent=c; city.appendChild(o); });
  Object.keys(edus).forEach(e=>{
    const o=document.createElement('option'); o.value=e; o.textContent=e; edu.appendChild(o); });
})();

let sortKey='publish_time_at', sortDesc=true;
document.querySelectorAll('th[data-k]').forEach(th=>{
  th.onclick=()=>{ const k=th.dataset.k;
    if(sortKey===k) sortDesc=!sortDesc; else { sortKey=k; sortDesc=true; }
    render(); }; });

function render(){
  const kv=q.value.trim().toLowerCase(), kt=type.value, kc=city.value, ke=edu.value, ka=active.value;
  let list=ROWS.filter(r=>{
    if(kt && r.job_type!==kt) return false;
    if(selectedCats.size && !selectedCats.has(r.category_parent_name||'未分类')) return false;
    if(treeSel.size){
      const k = keyOf(r.recruit_type_name||'未分类', r.subject_name||'未指定项目');
      if(!treeSel.has(k)) return false;
    }
    if(kc && r.city_name!==kc) return false;
    if(ke && r.edu_guess!==ke) return false;
    if(ka && String(r.is_active)!==ka) return false;
    if(kv){ const hay=((r.title||'')+(r.city_name||'')+(r.category_name||'')+(r.subject_name||'')+(r.description||'')+(r.requirement||'')).toLowerCase();
      if(!hay.includes(kv)) return false; }
    return true;
  });
  list.sort((a,b)=>{
    let x=a[sortKey], y=b[sortKey];
    if(x==null) x=''; if(y==null) y='';
    if(typeof x==='string') return sortDesc ? String(y).localeCompare(String(x),'zh') : String(x).localeCompare(String(y),'zh');
    return sortDesc ? (y-x) : (x-y);
  });
  tb.innerHTML = list.map((r,i)=>`<tr class="row" data-i="${i}">
    <td><b>${esc(r.title)}</b>${r.code?(' <span style="color:#999">'+esc(r.code)+'</span>'):''}</td>
    <td><span class="tag ${r.job_type}">${r.job_type==='campus'?'校招':'社招'}</span></td>
    <td>${esc(r.city_name)}</td>
    <td>${esc(r.subject_name)||'<span style="color:#aaa">—</span>'}</td>
    <td>${esc(r.category_name)||'<span style="color:#aaa">未分类</span>'}</td>
    <td>${esc(r.edu_guess)||'<span style="color:#aaa">—</span>'}</td>
    <td>${esc(r.experience)||'<span style="color:#aaa">—</span>'}</td>
    <td>${salary(r)}</td>
    <td>${esc(r.publish_time_at)}</td>
    <td><span class="tag ${r.is_active?'on':'off'}">${r.is_active?'在招':'下架'}</span></td>
  </tr>`).join('');
  cnt.textContent = '筛选结果 '+list.length+' 条（全量 '+ROWS.length+'）';
  updateStat(list);
  tb.querySelectorAll('tr.row').forEach(tr=>{
    tr.onclick=()=>openDetail(list[+tr.dataset.i]);
  });
}

// 详情抽屉
const mask=document.getElementById('mask'), drawer=document.getElementById('drawer');
const dTitle=document.getElementById('d-title'), dBody=document.getElementById('d-body');
function openDetail(r){
  dTitle.innerHTML = esc(r.title) + ' <span class="tag '+(r.job_type||'')+'">'+(r.job_type==='campus'?'校招':'社招')+'</span>';
  const cityList = Array.isArray(r.city_list) ? r.city_list.map(c=>(c&&c.name)||'').filter(Boolean).join('、') : '';
  const kv = [
    ['城市', r.city_name],
    ['城市列表', cityList||null],
    ['招聘项目', r.subject_name||null],
    ['类别', r.category_name],
    ['招聘类型', [r.recruit_type_parent_name, r.recruit_type_name].filter(Boolean).join(' / ')||null],
    ['学历(推断)', r.edu_guess||null],
    ['经验', r.experience||null],
    ['薪资', salary(r)],
    ['招聘人数', r.head_count!=null ? r.head_count : null],
    ['职能', r.job_function||null],
    ['工作地点', r.address||null],
    ['发布时间', r.publish_time_at||null],
    ['状态', r.is_active?'在招':'已下架'],
    ['职位编码', r.code||null],
    ['job_id', r.job_id||null],
  ].filter(([k,v])=>v!==null && v!=='' && v!==undefined);
  let html = '<div class="kv">' + kv.map(([k,v])=>`<div class="item"><span class="k">${esc(k)}</span><span class="v">${esc(v)}</span></div>`).join('') + '</div>';
  if(r.description){ html += '<div class="sec">职位介绍</div><div class="txt">'+esc(r.description)+'</div>'; }
  if(r.requirement){ html += '<div class="sec">任职要求</div><div class="txt">'+esc(r.requirement)+'</div>'; }
  if(!r.description && !r.requirement){ html += '<div class="loading">该岗位无结构化介绍/要求文本</div>'; }
  dBody.innerHTML = html;
  mask.style.display='block'; drawer.classList.add('show');
}
function closeDetail(){ mask.style.display='none'; drawer.classList.remove('show'); }
document.getElementById('d-close').onclick=closeDetail;
mask.onclick=closeDetail;
document.addEventListener('keydown', e=>{ if(e.key==='Escape') closeDetail(); });

// 统计（随筛选动态刷新）
function updateStat(list){
  const total=list.length, byType={}, cities={}, edus={}, cats={}, projs={}; let on=0;
  list.forEach(r=>{ byType[r.job_type]=(byType[r.job_type]||0)+1;
    if(r.city_name) cities[r.city_name]=(cities[r.city_name]||0)+1;
    if(r.edu_guess) edus[r.edu_guess]=(edus[r.edu_guess]||0)+1;
    if(r.category_parent_name) cats[r.category_parent_name]=(cats[r.category_parent_name]||0)+1;
    if(r.recruit_type_name||r.subject_name){ const k=keyOf(r.recruit_type_name||'未分类', r.subject_name||'未指定项目'); projs[k]=(projs[k]||0)+1; }
    if(r.is_active) on++; });
  const topCities=Object.entries(cities).sort((a,b)=>b[1]-a[1]).slice(0,10)
    .map(([c,n])=>'<span class="chip" data-f="city" data-v="'+esc(c)+'">'+esc(c)+'('+n+')</span>').join(' ');
  const eduDist=Object.entries(edus).sort((a,b)=>b[1]-a[1])
    .map(([e,n])=>'<span class="chip" data-f="edu" data-v="'+esc(e)+'">'+esc(e)+'('+n+')</span>').join(' ');
  const catDist=Object.entries(cats).sort((a,b)=>b[1]-a[1])
    .map(([c,n])=>'<span class="chip'+(selectedCats.has(c)?' active':'')+'" data-f="cat" data-v="'+esc(c)+'">'+esc(c)+'('+n+')</span>').join(' ');
  const projDist=Object.entries(projs).sort((a,b)=>b[1]-a[1]).slice(0,12)
    .map(([k,n])=>{ const [p,c]=JSON.parse(k); return '<span class="chip'+(treeSel.has(k)?' active':'')+'" data-f="proj" data-k="'+esc(k)+'">'+esc((p!=='未分类'?p+' / ':'')+c)+'('+n+')</span>'; }).join(' ');
  stat.innerHTML='当前筛选：共 <b>'+total+'</b> 条｜在招 '+on+'｜校招 '+(byType.campus||0)+' / 社招 '+(byType.social||0)
    +'<br>岗位职能分布: '+(catDist||'—')
    +' <span class="chip clear" data-clear="1">清除筛选</span>'
    +'<br>招聘项目分布: '+(projDist||'—')+(treeSel.size?' <span class="chip clear" data-clear="2">清项目</span>':'')
    +'<br>城市 TOP: '+(topCities||'—')
    +'<br>学历分布(推断): '+(eduDist||'无');
}

// 筛选控件事件绑定
q.oninput=render;
type.onchange=render;
city.onchange=render;
edu.onchange=render;
active.onchange=render;
// 顶部统计里的城市 / 学历 / 职能 / 项目 chip 快捷筛选
function resetFilters(){ q.value=''; type.value=''; city.value=''; edu.value=''; active.value=''; selectedCats.clear(); clearTree(); render(); }
stat.addEventListener('click', e=>{
  const el=e.target.closest('.chip'); if(!el) return;
  if(el.dataset.clear==='1'){ resetFilters(); return; }
  if(el.dataset.clear==='2'){ clearTree(); return; }
  if(el.dataset.f==='cat'){ if(selectedCats.has(el.dataset.v)) selectedCats.delete(el.dataset.v); else selectedCats.add(el.dataset.v); render(); return; }
  if(el.dataset.f==='proj'){ const k=el.dataset.k; treeSel.clear(); treeSel.add(k); syncTreeChecks(); render(); return; }
  if(el.dataset.f==='city') city.value=el.dataset.v;
  else if(el.dataset.f==='edu') edu.value=el.dataset.v;
  render();
});
function syncTreeChecks(){
  treeEl.querySelectorAll('.tnode').forEach(tn=>{
    const cbs=[...tn.querySelectorAll('input[data-c]')];
    cbs.forEach(cb=>{ cb.checked = treeSel.has(cb.value); });
    const pcb=tn.querySelector('input[data-pcheck]');
    const n=cbs.filter(cb=>cb.checked).length;
    pcb.checked = (n===cbs.length && n>0);
    pcb.indeterminate = (n>0 && n<cbs.length);
  });
}

// 汇总视图：按一级分类聚合（岗位数 / 在招 / 城市分布 Top5 / 示例岗位）
function renderSummary(){
  const map = {};
  ROWS.forEach(r=>{
    const c = r.category_parent_name || '未分类';
    if(!map[c]) map[c]={count:0,on:0,cities:{},sample:[]};
    map[c].count++; if(r.is_active) map[c].on++;
    if(r.city_name) map[c].cities[r.city_name]=(map[c].cities[r.city_name]||0)+1;
    if(map[c].sample.length<3) map[c].sample.push(r.title);
  });
  const rows = Object.entries(map).sort((a,b)=>b[1].count-a[1].count);
  sumTb.innerHTML = rows.map(([c,o])=>{
    const topCities = Object.entries(o.cities).sort((a,b)=>b[1]-a[1]).slice(0,5).map(([cc,n])=>cc+'('+n+')').join('、');
    return '<tr class="row" data-cat="'+esc(c)+'"><td><b>'+esc(c)+'</b></td><td>'+o.count+'</td><td>'+o.on+'</td><td class="desc">'+esc(topCities)+'</td><td class="desc">'+o.sample.map(esc).join('、')+'</td></tr>';
  }).join('');
  sumTb.querySelectorAll('tr.row').forEach(tr=>{
    tr.onclick=()=>{ selectedCats.clear(); selectedCats.add(tr.dataset.cat); showListView(); render(); };
  });
}
function showSummary(){ listWrap.style.display='none'; sumWrap.style.display=''; renderSummary(); toggleView.textContent='📋 返回列表'; }
function showListView(){ sumWrap.style.display='none'; listWrap.style.display=''; toggleView.textContent='📊 汇总视图'; }
toggleView.onclick=()=>{ if(sumWrap.style.display==='none') showSummary(); else showListView(); };

buildTree();
render();
</script></body></html>"""
    return html.replace("__ROWS__", safe)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--open", action="store_true", help="生成后用默认浏览器打开")
    args = ap.parse_args()
    print(">>> 从云库读取 bytedance_jobs ...")
    rows = fetch_all()
    print(f">>> 共读取 {len(rows)} 条")
    if not rows:
        print("（云库为空 —— 还没抓到数据。先跑 python scrape_campus.py 或等定时任务执行）")
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(build_html(rows))
    print(f">>> 已生成报告: {OUT_HTML}")
    if args.open:
        webbrowser.open("file://" + os.path.abspath(OUT_HTML))


if __name__ == "__main__":
    main()
