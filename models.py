# models.py - 将 API 返回的职位 JSON 解析为数据库行（尽量全面地提取字段）
from datetime import datetime, timezone


def _to_str(v):
    return None if v is None else str(v)


def _ms_to_ts(ms):
    """毫秒时间戳 -> ISO8601 字符串（UTC）。"""
    if ms is None:
        return None
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat()
    except Exception:
        return None


def _to_num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except Exception:
        return None


def _to_int(v):
    if v is None or v == "":
        return None
    try:
        return int(v)
    except Exception:
        return None


def parse_job(post, job_type, now_iso):
    """把一个 job_post 解析为 bytedance_jobs 的一行（不含自增 id / first_seen_at）。"""
    jpi = post.get("job_post_info") or {}
    if not isinstance(jpi, dict):
        jpi = {}

    rt = post.get("recruit_type") or {}
    if not isinstance(rt, dict):
        rt = {}
    parent = rt.get("parent") or {}
    if not isinstance(parent, dict):
        parent = {}

    cat = post.get("job_category") or {}
    if not isinstance(cat, dict):
        cat = {}
    cat_parent = cat.get("parent") or {}
    if not isinstance(cat_parent, dict):
        cat_parent = {}
    city = post.get("city_info") or {}
    if not isinstance(city, dict):
        city = {}
    subject = post.get("job_subject") or {}
    if not isinstance(subject, dict):
        subject = {}
    subj_name = subject.get("name")
    if isinstance(subj_name, dict):
        subj_name = subj_name.get("zh_cn") or subj_name.get("en_us")

    rt_info = jpi.get("recruitment_type") or {}
    if not isinstance(rt_info, dict):
        rt_info = {}
    rprog = jpi.get("progress")

    job_function = post.get("job_function")
    if isinstance(job_function, dict):
        job_function = job_function.get("name")

    return {
        "job_id": _to_str(post.get("id")),
        "job_type": job_type,
        "title": post.get("title"),
        "sub_title": post.get("sub_title"),
        "code": post.get("code"),
        "category_id": _to_str(cat.get("id")),
        "category_parent_name": (cat_parent.get("name") or cat.get("name")),
        "category_name": ((cat_parent.get("name") or cat.get("name")) + " / " + cat.get("name")) if (cat_parent.get("name") and cat_parent.get("name") != cat.get("name")) else cat.get("name"),
        "category_en_name": cat.get("en_name"),
        "city_code": _to_str(city.get("code")),
        "city_name": city.get("name"),
        "city_en_name": city.get("en_name"),
        "recruit_type_id": _to_str(rt.get("id")),
        "recruit_type_name": rt.get("name"),
        "recruit_type_parent_id": _to_str(parent.get("id")),
        "recruit_type_parent_name": parent.get("name"),
        "subject_id": _to_str(subject.get("id")),
        "subject_name": subj_name,
        "publish_time_ms": _to_int(post.get("publish_time")),
        "publish_time_at": _ms_to_ts(post.get("publish_time")),
        "job_expiry_ms": _to_int(jpi.get("expiry_time")),
        "job_expiry_at": _ms_to_ts(jpi.get("expiry_time")),
        "recruitment_progress": _to_str(rprog),
        "job_hot_flag": post.get("job_hot_flag"),
        "department_id": _to_str(post.get("department_id")),
        "job_function": job_function,
        "job_process_id": _to_str(post.get("job_process_id")),
        "recommend_id": _to_str(post.get("recommend_id")),
        # job_post_info 子对象中的关键字段（单独抽列便于查询）
        "address": jpi.get("address"),
        "education": jpi.get("education"),
        "experience": jpi.get("experience"),
        "min_salary": _to_num(jpi.get("min_salary")),
        "max_salary": _to_num(jpi.get("max_salary")),
        "currency": jpi.get("currency"),
        "head_count": _to_int(jpi.get("head_count")),
        "recruitment_type_label": rt_info.get("name"),
        # 复合 / 备份字段
        "city_list": post.get("city_list"),
        "description": post.get("description"),
        "requirement": post.get("requirement"),
        "job_post_info": jpi,
        "raw_json": post,
        # 元数据
        "is_active": True,
        "last_seen_at": now_iso,
        "updated_at": now_iso,
        # 注意：first_seen_at 不传，由数据库 DEFAULT now() 处理（插入时填充，更新时保留）
    }
