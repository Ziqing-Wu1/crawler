-- 分析 04：岗位按发布月份分布 —— date_trunc + to_char
-- 预期输出要点（2026-12-13 实测，n=7238，无缺失）：
--   2026-01: 1293 | 2026-07: 1535 | 2026-08: 826 | 2025-12: 150 | 2023-02 起: 长尾
-- 数据质量注解（能讲出来是加分项）：
-- * 这是"当前仍挂出岗位的发布月分布"，不是招聘节奏——官网不撤旧岗位，
--   最早一条发布于 2019-02，长尾老岗位仍在列表里被爬到；
-- * 2026-01 与 2026-07 两个尖峰对应寒暑假后的集中招聘期。
SELECT to_char(date_trunc('month', publish_time_at), 'YYYY-MM')  AS month,
       count(*)                                                  AS posts
FROM bytedance_jobs
WHERE publish_time_at IS NOT NULL
GROUP BY 1
ORDER BY 1;
