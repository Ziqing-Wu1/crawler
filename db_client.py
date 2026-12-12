# db_client.py - WorkBuddy 云数据库 REST 客户端 (PostgREST)
# 鉴权：x-wb-webapp-access-key + Origin（从官方 SDK 逆向得出，裸 apikey/Bearer 会被网关拒绝）
import time
import requests


class CloudDBError(RuntimeError):
    pass


class CloudDB:
    def __init__(self, endpoint, publishable_key, origin, table, timeout=60):
        self.url = f"{endpoint.rstrip('/')}/.cloud/database/rest/{table}"
        self.timeout = timeout
        self.base_headers = {
            "x-wb-webapp-access-key": publishable_key,
            "Origin": origin,
            "Content-Type": "application/json",
        }

    # ---- 底层请求（带简单重试） ----
    def _request(self, method, url, json=None, extra_headers=None, params=None):
        headers = dict(self.base_headers)
        if extra_headers:
            headers.update(extra_headers)
        last_err = None
        for attempt in range(3):
            try:
                resp = requests.request(
                    method, url, headers=headers, json=json,
                    params=params, timeout=self.timeout,
                )
                return resp
            except (requests.ConnectionError, requests.Timeout) as e:
                last_err = e
                time.sleep(1.5 * (attempt + 1))
        raise CloudDBError(f"网络请求失败: {last_err}")

    @staticmethod
    def _check(resp):
        if resp.status_code >= 400:
            raise CloudDBError(
                f"云数据库错误 HTTP={resp.status_code} body={resp.text[:500]}"
            )
        return resp

    # ---- 查询 ----
    # 修复记录(2026-12-11)：原实现对 count/count_active/existing_ids 直接
    # select=job_id 后 len(json)，但网关单页上限 1000 行，超过部分被静默截断，
    # 导致 count 恒为 1000（库里实际 7000+），pipeline 的增量判断失真。
    # count 现走 Prefer: count=exact 读 Content-Range 头；
    # existing_ids 改为 offset 翻页拉全。

    @staticmethod
    def _parse_content_range(header):
        """解析 PostgREST 的 Content-Range 头，返回总条数。

        形如 "0-0/7238"；"/*" 表示总数未知；"*/0" 表示空表。
        无法解析时返回 None。
        """
        if not header or "/" not in header:
            return None
        total = header.rsplit("/", 1)[-1].strip()
        if total == "*":
            return None
        try:
            return int(total)
        except ValueError:
            return None

    def _count_pages(self, base_params, page_size=1000):
        """翻页数行兜底计数（Content-Range 不可用时用，慢但准）。"""
        total, offset = 0, 0
        while True:
            params = dict(base_params, select="job_id",
                          limit=str(page_size), offset=str(offset))
            resp = self._request("GET", self.url, params=params)
            self._check(resp)
            rows = resp.json()
            total += len(rows)
            if len(rows) < page_size:
                return total
            offset += page_size

    def count(self, job_type):
        """该类型总记录数（服务器精确计数，不受单页上限影响）。"""
        resp = self._request("GET", self.url, params={
            "job_type": f"eq.{job_type}", "select": "job_id", "limit": "1"},
            extra_headers={"Prefer": "count=exact"})
        self._check(resp)
        total = self._parse_content_range(resp.headers.get("Content-Range"))
        if total is not None:
            return total
        return self._count_pages({"job_type": f"eq.{job_type}"})

    def count_active(self, job_type):
        """该类型有效(is_active=true)记录数（服务器精确计数）。"""
        params = {"job_type": f"eq.{job_type}", "is_active": "eq.true"}
        resp = self._request("GET", self.url, params={
            **params, "select": "job_id", "limit": "1"},
            extra_headers={"Prefer": "count=exact"})
        self._check(resp)
        total = self._parse_content_range(resp.headers.get("Content-Range"))
        if total is not None:
            return total
        return self._count_pages(params)

    def existing_ids(self, job_type, page_size=1000):
        """该类型全部 job_id 集合（offset 翻页拉全，突破单页 1000 行上限）。"""
        ids = set()
        offset = 0
        while True:
            resp = self._request("GET", self.url, params={
                "job_type": f"eq.{job_type}", "select": "job_id",
                "limit": str(page_size), "offset": str(offset)})
            self._check(resp)
            rows = resp.json()
            ids.update(row["job_id"] for row in rows)
            if len(rows) < page_size:
                return ids
            offset += page_size

    # ---- 写入 ----
    def deactivate_all(self, job_type):
        """全量标记该类型为失效（随后 upsert 会把已见到的重新置为有效）。"""
        resp = self._request(
            "PATCH", f"{self.url}?job_type=eq.{job_type}",
            json={"is_active": False},
        )
        self._check(resp)
        return True

    def upsert(self, rows, chunk=500, on_conflict="job_type,job_id"):
        """幂等写入：按 (job_type, job_id) 冲突合并。分批提交。"""
        if not rows:
            return 0
        done = 0
        for i in range(0, len(rows), chunk):
            batch = rows[i:i + chunk]
            resp = self._request(
                "POST", f"{self.url}?on_conflict={on_conflict}",
                json=batch,
                extra_headers={"Prefer": "resolution=merge-duplicates"},
            )
            self._check(resp)
            done += len(batch)
        return done

    def delete_by_type(self, job_type):
        """清空某类型数据（危险操作，仅手动维护用）。"""
        resp = self._request("DELETE", f"{self.url}?job_type=eq.{job_type}")
        self._check(resp)
        return True
