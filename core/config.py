"""
Configuration & Constants for X-Growth Studio
"""
import os
import sys

if getattr(sys, "frozen", False):
    # Writable data (xgrowth.db, .env) lives next to the .exe
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
    # Bundled read-only assets (ui/, models/) live in PyInstaller _MEIPASS
    RESOURCE_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    RESOURCE_DIR = BASE_DIR

DB_PATH = os.path.join(BASE_DIR, "xgrowth.db")

# AdsPower Local API Settings
ADSPOWER_API_BASE = os.getenv("ADSPOWER_API_BASE", "http://127.0.0.1:50325")
ADSPOWER_API_KEY = os.getenv("ADSPOWER_API_KEY", "")
DEFAULT_PROFILE_ID = os.getenv("ADSPOWER_PROFILE_ID", "")
SELF_HANDLE = os.getenv("X_SELF_HANDLE", "@YourHandle")

# Server Settings
SERVER_HOST = os.getenv("HOST", "127.0.0.1")
SERVER_PORT = int(os.getenv("PORT", "8899"))

# DeepSeek / OpenAI-compatible API Defaults
DEEPSEEK_API_BASE = "https://api.deepseek.com/v1"
DEEPSEEK_MODEL = "deepseek-chat"

# Strict Ad / Promotion Blacklists
AD_MARKERS = ["广告", "赞助", "Promoted", " Ad ", "Sponsored", "広告", "プロモーション"]

AD_KEYWORDS = [
    "http", "https", "t.co", "加v", "卫星", "微信", "vx", "代发", "商务合作",
    "限时优惠", "返利", "折扣", "促销", "点击链接", "私信领", "优惠券", "推广",
    "promoted", "sponsor", "affiliate", "注册领", "邀请码", "返佣", "白嫖活动",
    "download", "下载", "app store", "google play", "官网", "预约", "免费领"
]

COMMERCIAL_USERS = [
    "tangem", "business", "cloud", "agency", "official", "job",
    "recruiting", "orista", "levtech", "dianmir", "xbusiness",
    "rentacar", "event_checker", "revenuecat", "nifty", "npf_jp"
]

# Banned Robotic Clichés
BANNED_CLICHES = [
    "蹲个后续", "这不好说", "老哥", "兄弟", "大佬", "学到了", "中肯", "直击灵魂"
]
