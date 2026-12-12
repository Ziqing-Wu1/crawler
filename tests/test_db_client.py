# tests/test_db_client.py - db_client.py 的离线单元测试
# 不打真实网络：用 FakeResp + 替换实例的 _request 方法模拟服务器行为。
# 跑法： python -m unittest discover -s tests -v
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db_client import CloudDB, CloudDBError


class FakeResp:
    """最小响应桩：只提供 headers / json() / status_code。"""

    def __init__(self, rows=None, headers=None, status_code=200):
        self.rows = rows if rows is not None else []
        self.headers = headers or {}
        self.status_code = status_code
        self.text = ""

    def json(self):
        return self.rows


def make_db(pages):
    """构造一个 CloudDB，其 _request 被替换为按顺序返回 pages 的桩。

    返回 (db, calls)；calls 记录每次请求的 params，便于断言翻页 offset。
    """
    db = CloudDB("https://x.example", "k", "https://o.example", "t")
    calls = []
    it = iter(pages)

    def fake_request(method, url, json=None, extra_headers=None, params=None):
        calls.append(dict(params or {}))
        return next(it)

    db._request = fake_request
    return db, calls


class TestParseContentRange(unittest.TestCase):
    """纯函数测试：Content-Range 头解析。"""

    def test_normal(self):
        self.assertEqual(CloudDB._parse_content_range("0-0/7238"), 7238)

    def test_full_page(self):
        self.assertEqual(CloudDB._parse_content_range("0-999/1000"), 1000)

    def test_empty_table(self):
        # "*/0" 表示空表，总数 0
        self.assertEqual(CloudDB._parse_content_range("*/0"), 0)

    def test_unknown_total(self):
        self.assertIsNone(CloudDB._parse_content_range("0-0/*"))

    def test_missing_header(self):
        self.assertIsNone(CloudDB._parse_content_range(None))
        self.assertIsNone(CloudDB._parse_content_range(""))

    def test_no_slash(self):
        self.assertIsNone(CloudDB._parse_content_range("bytes 0-0"))

    def test_malformed_total(self):
        self.assertIsNone(CloudDB._parse_content_range("0-0/abc"))


class TestCount(unittest.TestCase):
    """count() 应读 Content-Range 精确总数，且请求带 Prefer: count=exact。"""

    def test_count_from_header(self):
        headers = {"Content-Range": "0-0/7238", "Prefer": "count=exact"}
        db, calls = make_db([FakeResp([{"job_id": "a"}], headers)])
        # extra_headers 走的是 _request 之外的路径，需检查 headers 传入
        seen = {}

        def fake_request(method, url, json=None, extra_headers=None, params=None):
            seen["extra"] = extra_headers or {}
            seen["params"] = params
            return FakeResp([{"job_id": "a"}], {"Content-Range": "0-0/7238"})

        db._request = fake_request
        self.assertEqual(db.count("campus"), 7238)
        self.assertEqual(seen["extra"].get("Prefer"), "count=exact")
        self.assertEqual(seen["params"].get("limit"), "1")

    def test_count_fallback_when_no_header(self):
        # 网关不回 Content-Range：应翻页数行（1000+1000+17=2017），而不是返回 1
        # 注意：第 1 个响应被"探测请求"消耗（count 先带 limit=1 试探 Content-Range），
        # 之后 _count_pages 才开始翻页，所以桩序列 = 1 次探测 + 3 页数据。
        probe = FakeResp([{"job_id": "probe"}])  # 无 Content-Range 头
        pages = [FakeResp([{"job_id": f"j{i}"} for i in range(1000)]),
                 FakeResp([{"job_id": f"k{i}"} for i in range(1000)]),
                 FakeResp([{"job_id": f"m{i}"} for i in range(17)])]
        db, calls = make_db([probe] + pages)
        self.assertEqual(db.count("campus"), 2017)
        self.assertEqual(len(calls), 4)  # 1 次探测 + 3 页翻页


class TestExistingIdsPagination(unittest.TestCase):
    """existing_ids() 应 offset 翻页拉全，并做去重。"""

    def test_paginates_until_short_page(self):
        page1 = [{"job_id": f"a{i}"} for i in range(1000)]
        page2 = [{"job_id": f"b{i}"} for i in range(1000)]
        page3 = [{"job_id": f"c{i}"} for i in range(17)]
        db, calls = make_db([FakeResp(page1), FakeResp(page2), FakeResp(page3)])
        ids = db.existing_ids("campus")
        self.assertEqual(len(ids), 2017)
        offsets = [c.get("offset") for c in calls]
        self.assertEqual(offsets, ["0", "1000", "2000"])

    def test_dedup_across_pages(self):
        page1 = [{"job_id": "x"}] * 5
        page2 = [{"job_id": "x"}]
        db, _ = make_db([FakeResp(page1), FakeResp(page2)])
        self.assertEqual(db.existing_ids("campus"), {"x"})

    def test_single_page_short(self):
        db, calls = make_db([FakeResp([{"job_id": "a"}, {"job_id": "b"}])])
        self.assertEqual(db.existing_ids("campus"), {"a", "b"})
        self.assertEqual(len(calls), 1)  # 一页就见底，不该再翻


class TestErrorPath(unittest.TestCase):
    """HTTP >= 400 应抛 CloudDBError。"""

    def test_4xx_raises(self):
        db = CloudDB("https://x.example", "k", "https://o.example", "t")
        db._request = lambda *a, **kw: FakeResp([], status_code=401)
        with self.assertRaises(CloudDBError):
            db.count("campus")


if __name__ == "__main__":
    unittest.main()
