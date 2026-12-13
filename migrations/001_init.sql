-- ============================================================================
-- 001_init.sql — bytedance_jobs 建表基线（结构蓝图）
-- ============================================================================
-- 性质说明（重要）：
-- * 生产表现在由 WorkBuddy 平台托管，只能通过 REST 数据面访问，不接受任意 SQL。
--   因此本文件不是"待执行的迁移"，而是结构的版本化图纸：
--   1) 记录演进历史（新增列时追加 002_xxx.sql，而不是手工改云端）；
--   2) 可在任何 PostgreSQL 实例上重建等价库。
-- * 网关不暴露 OpenAPI 规格（实测 403 Forbidden），故列类型由真实数据反推；
--   可空性按 7238 行观测标注（"观测可空"可能比生产约束更宽松）。
-- ============================================================================

CREATE TABLE IF NOT EXISTS bytedance_jobs (
    -- 内部自增主键（业务幂等键是下面的复合唯一约束，id 仅为物理主键）
    id                          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    -- ===== 业务标识 =====
    job_id                      text        NOT NULL,  -- 官方职位 ID（观测：18 位数字字符串）
    job_type                    text        NOT NULL,  -- 'campus' | 'social'（写入侧分类）
    title                       text,
    sub_title                   text,                  -- 观测：当前全空
    code                        text,                  -- 官方职位编码，如 'A45348A'

    -- ===== 职能分类 =====
    category_id                 text,
    category_name               text,                  -- 二级/自身职能名
    category_en_name            text,
    category_parent_name        text,                  -- 一级职能名（研发/运营/产品…），2026-10 加列回填

    -- ===== 城市 =====
    city_code                   text,
    city_name                   text,
    city_en_name                text,
    city_list                   jsonb,                 -- 多城市数组 [{code,name,en_name}]

    -- ===== 招聘类型 / 项目 =====
    recruit_type_id             text,
    recruit_type_name           text,                  -- 二级类型：实习 | 正式
    recruit_type_parent_id      text,
    recruit_type_parent_name    text,                  -- 一级类型：校招 | 社招
    subject_id                  text,
    subject_name                text,                  -- 项目名：日常实习 / 2027届校园招聘 …

    -- ===== 发布与有效期 =====
    publish_time_ms             bigint,                -- 毫秒时间戳（原始形态）
    publish_time_at             timestamptz,           -- 规范化发布时间
    job_expiry_ms               bigint,                -- 观测：当前全空
    job_expiry_at               timestamptz,           -- 观测：当前全空

    -- ===== 其他官方字段 =====
    recruitment_progress        text,                  -- 观测：当前全空
    job_hot_flag                text,                  -- 观测：当前全空
    department_id               text,                  -- 观测：当前全空
    job_function                text,                  -- 观测：当前全空
    job_process_id              text,
    recommend_id                text,                  -- 观测：当前全空
    recruitment_type_label      text,

    -- ===== 职位详情 =====
    address                     text,
    education                   text,                  -- 观测：当前全空（学历由读侧从文本推断）
    experience                  text,                  -- 观测：当前全空
    min_salary                  numeric,               -- 观测：当前全空（校招 API 不返回薪资）
    max_salary                  numeric,               -- 观测：当前全空
    currency                    text,                  -- 观测：当前全空
    head_count                  integer,               -- 观测：当前全空
    description                 text,
    requirement                 text,
    job_post_info               jsonb,                 -- 官方详情对象
    raw_json                    jsonb,                 -- API 原始响应（字段变更时的最终兜底）

    -- ===== 管线元数据 =====
    first_seen_at               timestamptz,           -- 首次抓到该岗位的时间
    last_seen_at                timestamptz,           -- 最近一次仍在岗的时间
    updated_at                  timestamptz,
    is_active                   boolean DEFAULT true,  -- 抓取周期未见 = 官网已下架

    -- 幂等键：同一类型下 job_id 唯一；upsert 冲突目标 (job_type, job_id)
    CONSTRAINT uq_bytedance_jobs_type_jobid UNIQUE (job_type, job_id)
);

-- ===== 查询索引（与报告/读侧的过滤维度对应）=====
CREATE INDEX IF NOT EXISTS idx_bj_jobs_job_type        ON bytedance_jobs (job_type);
CREATE INDEX IF NOT EXISTS idx_bj_jobs_publish_time    ON bytedance_jobs (publish_time_at DESC NULLS LAST);
CREATE INDEX IF NOT EXISTS idx_bj_jobs_city            ON bytedance_jobs (city_name);
CREATE INDEX IF NOT EXISTS idx_bj_jobs_category        ON bytedance_jobs (category_name);
CREATE INDEX IF NOT EXISTS idx_bj_jobs_category_parent ON bytedance_jobs (category_parent_name);

-- ===== 行级安全（RLS）=====
-- 注意：这是对生产现状的忠实记录，而非推荐配置——anon 可读写意味着密钥一旦泄露
-- 即可任意写脏数据。收紧（只读化）是待办事项，见 DECISIONS.md D-T007。
ALTER TABLE bytedance_jobs ENABLE ROW LEVEL SECURITY;

CREATE POLICY anon_read ON bytedance_jobs
    FOR SELECT TO anon USING (true);
CREATE POLICY anon_write ON bytedance_jobs
    FOR INSERT TO anon WITH CHECK (true);
CREATE POLICY anon_update ON bytedance_jobs
    FOR UPDATE TO anon USING (true) WITH CHECK (true);
