#!/usr/bin/env python3
# scrape_campus.py - 校招爬虫入口（独立程序）
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pipeline import run_site

if __name__ == "__main__":
    result = run_site("campus")
    print("RESULT:", result)
