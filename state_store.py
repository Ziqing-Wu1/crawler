# state_store.py - 轻量状态存储
# 记录上次首页职位 id 集合与数据库总数，用于“无变化则跳过”的增量判断。
import os
import json

from config import STATE_DIR


def _path(site_key):
    os.makedirs(STATE_DIR, exist_ok=True)
    return os.path.join(STATE_DIR, f"{site_key}.json")


def load_state(site_key):
    p = _path(site_key)
    if not os.path.exists(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def save_state(site_key, data):
    with open(_path(site_key), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
