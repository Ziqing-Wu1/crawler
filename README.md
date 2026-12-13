# bytedance-jobs-crawler · 字节跳动招聘数据管线

抓取字节跳动招聘官网（jobs.bytedance.com）校招职位，幂等写入 WorkBuddy 云数据库，并生成交互式 HTML 报告。当前规模：**7200+ 岗位、46 列结构、13 个单元测试**。

> 仅用于个人学习与技术练习，抓取对象为公开列表页数据，请勿用于商业用途。

## 架构一览

```
字节官网 ──> browser_scraper.py（搬运工：Playwright 真浏览器，拦截 API 响应）
                │
                v
            models.py（翻译官：API JSON -> 数据库行，含分类/学历推断）
                │
                v
            db_client.py（仓库管理员：REST upsert，幂等入库）
                ^
                │（pipeline.py 车间主任：探测 -> 增量判断 -> 全量 -> 下架标记）
                │
            view_jobs.py（打印店：云库数据 -> 交互式 HTML 报告）

config.py = 通讯录（站点参数/引擎参数/密钥）  state_store.py = 交接便签（抓取状态）
```

底座（db_client / pipeline / state_store / view_jobs）与具体站点无关；换新公司只需新增"适配器三件套"：API 路径片段、翻页选择器、字段映射（见 `config.py` 的 SITES）。

## 快速开始

```bash
# 1. Python 3.11+，安装依赖
python -m pip install -r requirements.txt
python -m playwright install chromium

# 2. 配置密钥：复制 .env.example 为 .env，填入你的 WB_PUBLISHABLE_KEY
#    （代码不保留明文密钥：环境变量优先，其次读 .env，都没有则启动即报错）

# 3. 抓取（校招全量约 700 页，增量探测时只抓第 1 页）
python scrape_campus.py        # 或 python run_all.py

# 4. 生成报告
python view_jobs.py --open

# 5. 运行测试（离线，不打真网络）
python -m unittest discover -s tests -v
```

## 关键设计

### 1. 反爬：为什么用 Playwright 而不是 requests

招聘接口请求带 `_signature` 时效签名（前端 JS 实时计算）+ WAF（直接复放请求被 405 拒绝）。两条路：逆向混淆 JS 算法 —— 快但改版即死；Playwright 开真 Chromium，让官网自己的 JS 生成签名/Cookie，只拦截浏览器发出的 `/api/v1/search/job/posts` 响应 —— 慢但抗改版。本项目选后者。

踩坑记录：校招站是 SPA，`?page=N` 不被识别（重载后重置回第 1 页），必须点击分页组件 `li.atsx-pagination-next`，且要用原生 `element.click()`（Playwright 默认点击会"假成功"不触发翻页）；停止条件为连续 3 页无新增。

### 2. 云库鉴权（逆向得出）

按 Supabase 惯例带 `apikey`/`Bearer` 全部 401。观察官方前端应用的实际请求，发现它用的是非标准头组合：`x-wb-webapp-access-key` + 与发布域名一致的 `Origin`，模仿后读/写/删全通。注意：Origin 可伪造，这套鉴权是网关路由策略而非安全边界。

### 3. 幂等入库

复合唯一键 `(job_type, job_id)` + `POST ?on_conflict=job_type,job_id` + `Prefer: resolution=merge-duplicates`，冲突时原子更新。下架识别：先把全部岗位置 `is_active=false`，upsert 把本轮见到的恢复 `true`，抓完仍为 `false` 的即官网已删除。已知风险：抓取中途崩溃会让全部岗位停留在下架状态。

### 4. 增量探测与 count 精确计数

每次触发先抓第 1 页，比对首页职位 id 集合与库内总数，均未变化则整轮跳过。库内计数曾因 PostgREST 单页 1000 行静默截断而恒返回 1000（实测 count=1000 vs 库内 7238），修复为 `Prefer: count=exact` 读响应头 `Content-Range`（O(1)），翻页数行做兜底（O(n)），两者都保证返回正确值。详见 `DECISIONS.md` D-T004。

## 数据库结构与分析查询

- `migrations/001_init.sql`：46 列表结构的版本化图纸（列类型由 7238 行真实数据反推——网关不暴露 schema 规格）。新增列时追加 `002_xxx.sql`，不手工改云端。
- `analytics/`：4 个 PostgreSQL 分析查询（城市分布/职能汇总/FILTER 交叉表/发布月趋势），每个文件头部附 7238 条真实数据的预期输出。生产云库走 REST 不接受任意 SQL，查询可在任何 PostgreSQL 实例复现。
- 数据质量注记：`min_salary/max_salary/education/experience` 等 8 列在当前数据中全空（校招 API 不返回），读侧已做推断/兜底。

## 已知坑

- **双 Python 环境**：本机若同时存在多个 Python，`pip` 与 `python` 可能指向不同环境。一律用 `python -m pip install`。
- **单页 1000 行截断**：PostgREST 风格网关默认单页上限，客户端 `len(response.json())` 拿到的只是第一页。判"总数"必须用 `count=exact`，拉"全量 id"必须翻页。
- **Origin 网关校验**：云库请求必须带与发布域名一致的 `Origin` 头，否则 403。

## 决策记录

所有架构与技术决策（含取舍与面试讲法）见 [DECISIONS.md](DECISIONS.md)。
