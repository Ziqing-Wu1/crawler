-- 分析 01：城市分布（含占比）—— 窗口函数版本
-- 在 PostgreSQL 上执行；本目录查询不接受于生产云库（REST 无任意 SQL），
-- 但预期输出由 7238 条真实数据用等价计算核验（2026-12-13）。
--
-- 预期输出：
--   北京 3574 (49.4%) | 上海 2112 (29.2%) | 深圳 772 (10.7%) | 杭州 569 (7.9%)
--   成都 84 (1.2%) | 广州 70 (1.0%) | 西安 15 | 珠海 9 | 武汉 9 | 南京 5
-- 结论：字节校招岗位近 80% 集中在北上深杭四城。
SELECT city_name,
       count(*)                                                    AS jobs,
       round(count(*) * 100.0 / sum(count(*)) OVER (), 1)          AS pct
FROM bytedance_jobs
WHERE city_name IS NOT NULL
GROUP BY city_name
ORDER BY jobs DESC;
