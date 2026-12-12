# config.py - 字节跳动招聘爬虫全局配置
# 说明：社招/校招分开抓取，共用云数据库与抓取引擎。
# 密钥管理：环境变量优先 > 项目根目录 .env 文件；代码中不保留任何明文密钥。
#           .env 已被 .gitignore 排除，绝不提交到仓库（模板见 .env.example）。
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_dotenv(path):
    """极简 .env 读取器：每行 KEY=VALUE，# 开头为注释。

    不引入第三方依赖；环境变量优先于 .env 文件（便于部署时覆盖）。
    """
    data = {}
    if not os.path.exists(path):
        return data
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            data[key.strip()] = value.strip().strip('"').strip("'")
    return data


_ENV = {**_load_dotenv(os.path.join(BASE_DIR, ".env")), **os.environ}

# ===== WorkBuddy 云数据库 (PostgREST 数据面) =====
# 鉴权方式（从官方 SDK 逆向得出）：匿名读写使用请求头
#   x-wb-webapp-access-key = PUBLISHABLE_KEY
#   Origin = 应用发布域名（网关要求与发布域名一致）
ENDPOINT = _ENV.get("WB_ENDPOINT", "https://bytedance-jobs-69498.app.workbuddy.host")
PUBLISHABLE_KEY = _ENV.get("WB_PUBLISHABLE_KEY", "")
if not PUBLISHABLE_KEY:
    raise RuntimeError(
        "缺少 WB_PUBLISHABLE_KEY：请在环境变量或项目根目录 .env 中配置"
        "（模板见 .env.example，复制后填入自己的 publishable key）。"
    )
ORIGIN = _ENV.get("WB_ORIGIN", ENDPOINT)  # 网关要求 Origin 与发布域名一致
DB_TABLE = "bytedance_jobs"

# ===== 站点配置 =====
# 校招：完整可用。
# 社招：参数化骨架，请把社招 CURL 映射到下方字段后，将 enabled 改为 True。
SITES = {
    "campus": {
        "enabled": True,
        "job_type": "campus",                     # 写入数据库的 type 分类
        "listing_url": "https://jobs.bytedance.com/campus/position",
        "portal_type": 3,                         # 来自 CURL body
        "portal_channel": "campus",                # Portal-Channel / channel cookie
        "channel_cookie": "campus",
        "referer": "https://jobs.bytedance.com/campus/position",
        "expected_pages": 708,                     # 页数（仅作安全护栏上限）
        # 校招站是 SPA，?page=N 不被识别（重载后会重置到第 1 页并打乱翻页状态），
        # 故强制使用“点击下一页”模式（自研组件 li.atsx-pagination-next）。
        "paginate_by_url": False,
        "note": "完整配置，基于提供的校招 CURL",
    },
    "social": {
        "enabled": False,                          # TODO: 粘贴社招 CURL 后改为 True
        "job_type": "social",
        "listing_url": "https://jobs.bytedance.com/experienced/position",  # TODO 待确认
        "portal_type": 1,                          # TODO 待确认（社招通常为 1）
        "portal_channel": "social",
        "channel_cookie": "social",
        "referer": "https://jobs.bytedance.com/experienced/position",
        "expected_pages": 1000,
        "note": "骨架：将社招 CURL 的 endpoint / Portal-Channel / portal_type 映射到上方字段",
    },
}

# ===== 抓取引擎参数（Playwright） =====
PAGINATE_BY_URL = True      # True: 用 listing_url?page=N 翻页；False: 点击“下一页”/无限滚动
HEADLESS = True             # 是否无头运行（服务器/定时任务建议 True）
PAGE_LOAD_TIMEOUT = 60000    # 页面加载超时(ms)
RESPONSE_WAIT = 8000        # 单页 API 响应等待上限(ms)
BETWEEN_PAGE_WAIT = 0.3     # 翻页间隔(秒)，避免过快触发风控
MAX_NO_PROGRESS = 3         # 连续 N 页无新数据则判定抓取结束
DEBUG = False               # True 时把每页响应与渲染 HTML 存到 debug/ 便于排查

# ===== 状态 / 日志 =====
STATE_DIR = os.path.join(BASE_DIR, "state")
DEBUG_DIR = os.path.join(BASE_DIR, "debug")
