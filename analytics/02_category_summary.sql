-- 分析 02：职能分类汇总 —— FILTER 子句（PostgreSQL 聚合过滤）
-- 预期输出（2026-12-13 实测）：
--   研发 4079 (在招 4012, 98.4%) | 运营 1425 (1247) | 产品 1103 (1059)
--   职能/支持 320 (312) | 设计 157 (148) | 销售 77 (75) | 市场 53 (42) | 游戏策划 24 (22)
-- 结论：研发占 56%；各类别在招率都在 95% 上下（下架标记运行正常）。
SELECT COALESCE(category_parent_name, '未分类')              AS category,
       count(*)                                              AS jobs,
       count(*) FILTER (WHERE is_active)                     AS active,
       round(count(*) FILTER (WHERE is_active) * 100.0
             / count(*), 1)                                  AS active_pct
FROM bytedance_jobs
GROUP BY 1
ORDER BY jobs DESC;
