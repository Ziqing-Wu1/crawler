-- 分析 03：城市 × 职能 交叉表 —— 条件聚合（FILTER 多列透视，无需 crosstab 扩展）
-- 预期输出（2026-12-13 实测，仅列 TOP4 城市）：
--   职能          北京   上海   深圳   杭州   合计
--   研发         1995    962    540    472   4079
--   运营          687    564    110     25   1425
--   产品          592    385     68     43   1103
--   职能 / 支持   171    104     18     10    320
--   设计           62     59     23      7    157
--   销售           25     18      5      5     77
--   市场           32     15      3      3     53
--   游戏策划       10      5      5      4     24
-- 结论：研发岗位区域分布最均衡（杭州 472 仅次于深北沪）；运营/产品高度集中北京。
SELECT COALESCE(category_parent_name, '未分类')              AS category,
       count(*) FILTER (WHERE city_name = '北京')            AS beijing,
       count(*) FILTER (WHERE city_name = '上海')            AS shanghai,
       count(*) FILTER (WHERE city_name = '深圳')            AS shenzhen,
       count(*) FILTER (WHERE city_name = '杭州')            AS hangzhou,
       count(*)                                              AS total
FROM bytedance_jobs
GROUP BY 1
ORDER BY total DESC;
