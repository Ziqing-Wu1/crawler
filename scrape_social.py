#!/usr/bin/env python3
# scrape_social.py - 社招爬虫入口（独立程序）
#
# 注意：当前为“参数化骨架”。请把社招的原始 CURL 中的对应字段填入 config.py 的
# SITES["social"]（listing_url / portal_type / portal_channel / channel_cookie /
# referer），并将 enabled 改为 True，即可启用。
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pipeline import run_site

if __name__ == "__main__":
    result = run_site("social")
    print("RESULT:", result)
