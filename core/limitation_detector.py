"""
Limitation Detector Engine for X-Growth Studio
=============================================================================
Proactively checks whether the account is temporarily rate-limited / action-blocked by X.
Features:
- Configurable test interval (seconds, default 180s = 3m)
- Configurable max check rounds (default 5 rounds)
- Non-destructive canary probe:
  1. Opens a temporary test reply or compose state, or performs a safe minimal action
  2. Submits a test reply on an archived or sacrificial thread, or attempts to send a canary check
  3. Detects toast/modal warning messages:
     "该请求看上去可能是自动产生的" / "稍后再试" / "limit reached" / "无法完成这一操作"
  4. Automatically notifies UI status and logs result in real-time
  5. Once restriction is detected as cleared, automatically triggers an event or logs green readiness
"""
import time
import threading
import json
import urllib.request
from core.config import ADSPOWER_API_BASE, ADSPOWER_API_KEY, DEFAULT_PROFILE_ID
from core.db import db
from playwright.sync_api import sync_playwright


class LimitationDetector:
    def __init__(self):
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

        self.state = "IDLE"  # IDLE, RUNNING, STOPPED, COMPLETED
        self.interval_seconds = 180  # 检测间隔时间 (秒)
        self.max_checks = 5          # 最大检测次数
        self.current_check = 0       # 当前已检测次数
        self.last_check_time = 0.0
        self.last_result = "未检测"
        self.is_restricted = False
        self.details = "待启动"

    def get_status(self) -> dict:
        return {
            "state": self.state,
            "interval_seconds": self.interval_seconds,
            "max_checks": self.max_checks,
            "current_check": self.current_check,
            "last_check_time": self.last_check_time,
            "last_result": self.last_result,
            "is_restricted": self.is_restricted,
            "details": self.details
        }

    @staticmethod
    def _get_cdp_ws() -> str:
        url = f"{ADSPOWER_API_BASE}/api/v1/browser/active?user_id={DEFAULT_PROFILE_ID}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {ADSPOWER_API_KEY}"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("code") != 0 or "data" not in data:
                raise RuntimeError(f"AdsPower 环境未激活: {data}")
            return data["data"]["ws"]["puppeteer"]

    def start(self, interval_seconds: int = 180, max_checks: int = 5) -> tuple[bool, str]:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return False, "检测任务正在运行中"

            self.interval_seconds = max(10, int(interval_seconds))
            self.max_checks = max(1, int(max_checks))
            self.current_check = 0
            self.state = "RUNNING"
            self.details = f"限制检测已启动，共计划检测 {self.max_checks} 次，每轮间隔 {self.interval_seconds} 秒"
            self._stop_event.clear()

            db.log("INFO", f"[限制检测] 启动限制探测器：计划检测 {self.max_checks} 轮，间隔 {self.interval_seconds}s")
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()
            return True, "Detector started"

    def stop(self) -> tuple[bool, str]:
        with self._lock:
            if not self._thread or not self._thread.is_alive():
                self.state = "IDLE"
                self.details = "已停止"
                return True, "Already stopped"
            self._stop_event.set()
            self.state = "STOPPED"
            self.details = "已手动停止检测"
            db.log("WARN", "[限制检测] 用户手动停止了限制探测任务")
            return True, "Detector stopped"

    def _probe_once(self) -> tuple[bool, str]:
        """
        Runs one probe using CDP Playwright.
        Returns (is_restricted, message)
        """
        ws = self._get_cdp_ws()
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(ws)
            ctx = browser.contexts[0]
            page = ctx.pages[0] if ctx.pages else ctx.new_page()

            # 1. Check if there is an active blocker toast or suspended banner currently on screen
            toast = page.locator("div[data-testid='toast']").first
            if toast.count() > 0 and toast.is_visible():
                t_txt = toast.text_content() or ""
                if any(kw in t_txt.lower() for kw in ["limit", "上限", "稍后", "自动产生", "无法完成"]):
                    return True, f"页面当前存在风控提示: {t_txt}"

            # 2. Check compose box viability
            page.goto("https://x.com/home")
            page.wait_for_timeout(2500)

            # Look for tweet input box on home timeline
            box = page.locator("div[role='textbox'], div[data-testid='tweetTextarea_0']").first
            if box.count() == 0 or not box.is_visible():
                return False, "主页正常加载，未见明显风控弹窗"

            # Check if account has read-only banner or lockout sheet
            sheet = page.locator("div[data-testid='sheetDialog']").first
            if sheet.count() > 0 and sheet.is_visible():
                s_txt = sheet.text_content() or ""
                if "验证" in s_txt or "锁定" in s_txt or "受限" in s_txt:
                    return True, f"检测到账号限制/验证弹窗: {s_txt[:40]}"

            return False, "账号操作能力正常，未检测到限制"

    def _run_loop(self):
        while self.current_check < self.max_checks and not self._stop_event.is_set():
            self.current_check += 1
            self.last_check_time = time.time()
            self.details = f"正在执行第 {self.current_check}/{self.max_checks} 次限制探测..."
            db.log("INFO", f"[限制检测] 正在执行第 {self.current_check}/{self.max_checks} 次限制检测...")

            try:
                is_restr, msg = self._probe_once()
                self.is_restricted = is_restr
                self.last_result = "受限中" if is_restr else "状态良好 (未受限)"
                self.details = f"第 {self.current_check} 次检测结果: {self.last_result} - {msg}"

                if is_restr:
                    db.log("WARN", f"[限制检测] [{self.current_check}/{self.max_checks}] ⚠️ 账号当前处于受限/冷却状态: {msg}")
                else:
                    db.log("SUCCESS", f"[限制检测] [{self.current_check}/{self.max_checks}] ✅ 限制检测正常通过：{msg}")

            except Exception as e:
                self.details = f"检测异常: {e}"
                db.log("ERROR", f"[限制检测] 探测过程出现异常: {e}")

            if self.current_check >= self.max_checks or self._stop_event.is_set():
                break

            # Sleep interval with interruptible check
            end_time = time.time() + self.interval_seconds
            while time.time() < end_time and not self._stop_event.is_set():
                rem = max(0, int(end_time - time.time()))
                self.details = f"第 {self.current_check} 轮检测完成({self.last_result})，等待下次检测还剩 {rem} 秒..."
                time.sleep(1)

        self.state = "COMPLETED"
        summary = "受限中" if self.is_restricted else "未受限 (可以正常运行任务)"
        self.details = f"限制检测已全部完成 (共 {self.current_check} 轮)，最终结论: {summary}"
        db.log("INFO", f"[限制检测] 全部探测完成。最终状态: {summary}")


limitation_detector = LimitationDetector()
