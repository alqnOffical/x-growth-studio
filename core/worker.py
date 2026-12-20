"""
Singleton Threaded Automation Worker for X-Growth Studio
Manages Playwright connection over CDP, clean lifecycle, pause/resume/stop,
strict single-reply deduplication, and natural human typing.
"""
import urllib.request
import json
import time
import random
import re
import threading
from playwright.sync_api import sync_playwright

from core.config import (
    ADSPOWER_API_BASE, ADSPOWER_API_KEY, DEFAULT_PROFILE_ID,
    SELF_HANDLE, AD_MARKERS, AD_KEYWORDS, COMMERCIAL_USERS
)
from core.db import db
from core.thinker import ContextualThinker
from core.vision import HybridVision


class AutomationWorker:
    def __init__(self):
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()

        # Live Telemetry State
        self.state = "IDLE"          # IDLE, RUNNING, PAUSED, STOPPING, ERROR
        self.do_like = True
        self.min_delay = 15
        self.max_delay = 24
        self.turbo_mode = db.get_setting("timeline_turbo_mode", "false").lower() == "true"

        # Restore persistent session progress from SQLite settings across app restarts
        try:
            self.session_completed = int(db.get_setting("session_completed", "0"))
        except Exception:
            self.session_completed = 0

        try:
            self.target_count = int(db.get_setting("target_count", "800"))
        except Exception:
            self.target_count = 800

        self.session_skipped = 0

        # Rate & ETA Metrics
        self.session_started_at: float | None = None
        self.current_run_replied = 0  # Number of replies in current continuous running session
        try:
            self.avg_cycle_seconds = float(db.get_setting("avg_cycle_seconds", "0.0"))
        except Exception:
            self.avg_cycle_seconds = 0.0

        try:
            self.eta_seconds = float(db.get_setting("eta_seconds", "0.0"))
        except Exception:
            self.eta_seconds = 0.0

        self.recent_cycle_times: list[float] = []

        self.current_tweet = {
            "tweet_id": "",
            "author": "",
            "text": "",
            "peers": [],
            "topic": "",
            "reply": "",
            "step": "等待启动..."
        }

    def reset_session(self) -> tuple[bool, str]:
        with self._lock:
            self.session_completed = 0
            self.session_skipped = 0
            self.session_started_at = None
            self.current_run_replied = 0
            self.avg_cycle_seconds = 0.0
            self.eta_seconds = 0.0
            self.recent_cycle_times.clear()
            db.set_setting("session_completed", "0")
            db.set_setting("avg_cycle_seconds", "0.0")
            db.set_setting("eta_seconds", "0.0")
            db.log("INFO", "已重置本轮任务进度为 0 (保留全部历史回复与防重数据)")
            return True, "Session reset"

    def get_status(self) -> dict:
        stats = db.get_stats()
        remaining = max(0, self.target_count - self.session_completed)

        # Distance to next 20-sample recalibration
        mod = self.session_completed % 20
        next_calc_in = 20 - mod if mod != 0 else (0 if self.session_completed > 0 else 1)

        return {
            "state": self.state,
            "target_count": self.target_count,
            "session_completed": self.session_completed,
            "session_skipped": self.session_skipped,
            "do_like": self.do_like,
            "min_delay": self.min_delay,
            "max_delay": self.max_delay,
            "turbo_mode": self.turbo_mode,
            "current_tweet": self.current_tweet,
            "avg_cycle_seconds": self.avg_cycle_seconds,
            "eta_seconds": self.eta_seconds,
            "remaining_count": remaining,
            "next_calc_in": next_calc_in,
            "sample_count": len(self.recent_cycle_times),
            "speed_per_min": round(60.0 / self.avg_cycle_seconds, 1) if self.avg_cycle_seconds > 0 else 0.0,
            "speed_per_hour": round(3600.0 / self.avg_cycle_seconds, 1) if self.avg_cycle_seconds > 0 else 0.0,
            "db_stats": stats
        }

    def set_turbo(self, enabled: bool) -> tuple[bool, str]:
        with self._lock:
            self.turbo_mode = bool(enabled)
            db.set_setting("timeline_turbo_mode", str(self.turbo_mode).lower())
            label = "已开启极速模式 (零等待直接抢评)" if self.turbo_mode else "已关闭极速模式 (恢复常规人类拟真呼吸)"
            db.log("INFO", f"[时间线抢评] {label}")
            return True, f"Turbo mode set to {self.turbo_mode}"

    def set_speed(self, min_delay: int, max_delay: int) -> tuple[bool, str]:
        with self._lock:
            self.min_delay = max(0, int(min_delay))
            self.max_delay = max(self.min_delay, int(max_delay))
            db.log("INFO", f"动态调整呼吸间隔为: {self.min_delay}~{self.max_delay}s")
            return True, f"Speed updated to {self.min_delay}~{self.max_delay}s"

    def start(self, target_count: int = 800, do_like: bool = True, min_delay: int = 15, max_delay: int = 24) -> tuple[bool, str]:
        # Strict Global Single-Instance Browser Exclusive Check
        from core.post_worker import post_worker
        from core.notification_worker import notification_worker
        from core.profile_worker import profile_worker
        if post_worker.state == "RUNNING":
            return False, "Conflict: post_worker is currently running"
        if notification_worker.state == "RUNNING":
            return False, "Conflict: notification_worker is currently running"
        if profile_worker.state == "RUNNING":
            return False, "Conflict: profile_worker is currently running"
        with self._lock:
            self.min_delay = max(0, int(min_delay))
            self.max_delay = max(self.min_delay, int(max_delay))
            self.do_like = bool(do_like)
            self.target_count = max(1, int(target_count))
            db.set_setting("target_count", str(self.target_count))

            if self._thread and self._thread.is_alive():
                if self.state == "PAUSED":
                    self._pause_event.clear()
                    self.state = "RUNNING"
                    db.log("INFO", f"工作线程已从暂停恢复运行 (呼吸间隔: {self.min_delay}~{self.max_delay}s)")
                    return True, "Resumed"
                db.log("INFO", f"动态更新运行参数：呼吸间隔 {self.min_delay}~{self.max_delay}s，目标 {self.target_count} 条")
                return True, "Updated"

            # Retain current session progress across closes and restarts!
            if self.session_completed >= self.target_count:
                self.target_count = self.session_completed + 100
                db.set_setting("target_count", str(self.target_count))
                db.log("INFO", f"当前进度已达原设定，自动顺延目标至 {self.target_count} 条")
            self.session_skipped = 0

            self._stop_event.clear()
            self._pause_event.clear()
            self.state = "RUNNING"

            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()
            db.log("INFO", f"启动自动化引擎：目标 {self.target_count} 条，间隔 {self.min_delay}~{self.max_delay}s")
            return True, "Started"

    def pause(self) -> tuple[bool, str]:
        with self._lock:
            if self.state == "RUNNING":
                self._pause_event.set()
                self.state = "PAUSED"
                self.current_tweet["step"] = "已暂停"
                db.log("WARN", "用户暂停了自动化任务")
                return True, "Paused"
            return False, "Not running"

    def stop(self) -> tuple[bool, str]:
        with self._lock:
            if not self._thread or not self._thread.is_alive():
                self.state = "IDLE"
                self.current_tweet["step"] = "已停止"
                return True, "Already stopped"

            self.state = "STOPPING"
            self.current_tweet["step"] = "正在安全停止..."
            self._stop_event.set()
            self._pause_event.clear()
            db.log("WARN", "收到停止指令，正在安全退出当前周期...")
            return True, "Stopping"

    @staticmethod
    def _get_cdp_ws() -> str:
        from core.browser_connector import get_cdp_ws
        return get_cdp_ws()

    @staticmethod
    def _is_ad_tweet(art) -> bool:
        try:
            full_text = art.text_content() or ""
            if any(m in full_text for m in AD_MARKERS):
                return True
            if art.locator("div[data-testid='card.wrapper']").count() > 0:
                return True
            if art.locator("div[data-testid='placementTracking']").count() > 0:
                return True

            t_el = art.locator("div[data-testid='tweetText']").first
            if t_el.count() > 0:
                t_low = (t_el.text_content() or "").lower()
                if any(k in t_low for k in AD_KEYWORDS):
                    return True

            u_el = art.locator("div[data-testid='User-Name']").first
            if u_el.count() > 0:
                u_low = (u_el.text_content() or "").lower()
                if any(cu in u_low for cu in COMMERCIAL_USERS):
                    return True
        except Exception:
            pass
        return False

    def _human_type(self, page, text: str):
        if self.turbo_mode:
            # 极速模式：秒级直接填充或极速快键输入
            try:
                page.keyboard.insert_text(text)
                return
            except Exception:
                pass
        for ch in text:
            if self._stop_event.is_set():
                return
            page.keyboard.insert_text(ch)
            time.sleep(random.uniform(0.04, 0.09))
            if ch in "，。！？!?,":
                time.sleep(random.uniform(0.12, 0.22))

    def _human_click(self, page, locator, max_attempts: int = 2) -> bool:
        """
        Simulate human mouse movement with curve/jitter, natural pause, and mouse down/up.
        """
        try:
            if not locator or locator.count() == 0:
                return False
            el = locator.first
            if self.turbo_mode:
                el.click(timeout=1500)
                return True

            el.scroll_into_view_if_needed(timeout=2500)
            time.sleep(random.uniform(0.12, 0.25))

            box = el.bounding_box()
            if not box:
                el.click(timeout=3000)
                return True

            # Target a point within the element with human offset
            target_x = box["x"] + box["width"] * random.uniform(0.35, 0.65)
            target_y = box["y"] + box["height"] * random.uniform(0.35, 0.65)

            steps = random.randint(4, 7)
            page.mouse.move(target_x, target_y, steps=steps)
            time.sleep(random.uniform(0.06, 0.15))

            page.mouse.down()
            time.sleep(random.uniform(0.06, 0.14))
            page.mouse.up()
            time.sleep(random.uniform(0.12, 0.25))
            return True
        except Exception:
            try:
                locator.first.click(timeout=2000)
                return True
            except Exception:
                return False

    @staticmethod
    def _clear_popups(page):
        try:
            discard = page.locator("button[data-testid='confirmationSheetConfirm']").first
            if discard.count() > 0 and discard.is_visible():
                discard.click()
                time.sleep(0.4)
            page.keyboard.press("Escape")
        except Exception:
            pass

    @staticmethod
    def _ensure_for_you_tab(page):
        """Ensure we are on the '为你推荐' (For you) tab on /home timeline."""
        try:
            tab_locator = page.locator("[role='tab']")
            count = tab_locator.count()
            if count == 0:
                return
            for i in range(count):
                tab = tab_locator.nth(i)
                text = (tab.text_content() or "").strip()
                # Matches Chinese "为你推荐", "为您推荐" or English "For you"
                if any(k in text for k in ["为你推荐", "为您推荐", "For you"]):
                    if tab.get_attribute("aria-selected") != "true":
                        tab.click()
                        page.wait_for_timeout(1500)
                    break
        except Exception:
            pass

    def _interruptible_sleep(self, seconds: float):
        if seconds <= 0:
            return
        end_time = time.time() + seconds
        while time.time() < end_time:
            if self._stop_event.is_set():
                return
            while self._pause_event.is_set() and not self._stop_event.is_set():
                time.sleep(0.3)
            remaining = max(0.0, end_time - time.time())
            self.current_tweet["step"] = f"冷却呼吸中 ({remaining:.0f}s)..."
            time.sleep(min(0.2, remaining))

    def _run_loop(self):
        try:
            ws = self._get_cdp_ws()
        except Exception as e:
            self.state = "ERROR"
            self.current_tweet["step"] = f"连接 AdsPower 失败: {e}"
            db.log("ERROR", f"连接 AdsPower 失败: {e}")
            return

        try:
            with sync_playwright() as p:
                browser = p.chromium.connect_over_cdp(ws)
                ctx = browser.contexts[0]

                # Close any leftover external tabs (like Gemini) to keep browser clean
                for pg in list(ctx.pages):
                    if "gemini.google.com" in pg.url:
                        try:
                            pg.close()
                        except Exception:
                            pass

                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                page.bring_to_front()

                # Always reload X home page upon task start to fetch fresh stream
                self.current_tweet["step"] = "正在初始化刷新 X 主页时间线..."
                db.log("INFO", "任务启动：正在刷新 X 主页时间线并确认「为你推荐」分组...")
                page.goto("https://x.com/home")
                page.wait_for_timeout(3500)
                self._ensure_for_you_tab(page)

                self._clear_popups(page)
                consecutive_empty_scrolls = 0
                last_reply_success_time = time.time()

                while self.session_completed < self.target_count and not self._stop_event.is_set():
                    while self._pause_event.is_set() and not self._stop_event.is_set():
                        time.sleep(0.4)
                    if self._stop_event.is_set():
                        break

                    # Strictly enforce being on /home before scanning
                    if "x.com/home" not in page.url:
                        self.current_tweet["step"] = "校正位置回主页时间线..."
                        page.goto("https://x.com/home")
                        page.wait_for_timeout(2500)
                        self._ensure_for_you_tab(page)

                    # Watchdog: If no reply succeeded in the last 180s (3 minutes), refresh page
                    if time.time() - last_reply_success_time > 180:
                        db.log("INFO", "已超过 3 分钟未产生成功回帖，自动刷新 X 主页时间线获取最新动态...")
                        self.current_tweet["step"] = "3分钟无回复，正在刷新主页..."
                        page.goto("https://x.com/home")
                        page.wait_for_timeout(3500)
                        self._ensure_for_you_tab(page)
                        consecutive_empty_scrolls = 0
                        last_reply_success_time = time.time()

                    self.current_tweet["step"] = "正在扫描时间线蓝V纯文字推文..."
                    articles = page.locator("article[data-testid='tweet']").all()
                    processed_one = False

                    for art in articles:
                        if self._stop_event.is_set() or self._pause_event.is_set():
                            break
                        try:
                            # 1. Filter out videos (avoid heavy video streaming/ads), allow text and photo tweets
                            if (art.locator("div[data-testid='videoPlayer']").count() > 0 or
                                art.locator("div[data-testid='videoComponent']").count() > 0):
                                continue

                            has_photo = art.locator("div[data-testid='tweetPhoto']").count() > 0

                            # 2. Blue-V verified check
                            if art.locator("svg[data-testid='icon-verified']").count() == 0:
                                continue

                            # 3. Ad filter
                            if self._is_ad_tweet(art):
                                continue

                            # 4. Exclude self
                            u_el = art.locator("div[data-testid='User-Name']").first
                            u_text = (u_el.text_content() or "").replace("\n", " ").strip() if u_el.count() > 0 else ""
                            if SELF_HANDLE.lower() in u_text.lower():
                                continue

                            # 5. Extract exact status ID and check SQLite deduplication
                            # Look specifically for the timestamp permalink
                            time_link = art.locator("time").locator("xpath=..").first
                            link_el = None
                            href = time_link.get_attribute("href") if time_link.count() > 0 else None
                            if not href or "/status/" not in href:
                                link_el = art.locator("a[href*='/status/']").first
                                href = link_el.get_attribute("href") if link_el.count() > 0 else None

                            if not href:
                                continue

                            m_id = re.search(r"/status/(\d+)", href)
                            if not m_id:
                                continue
                            tweet_id = m_id.group(1)

                            if db.is_handled(tweet_id):
                                continue

                            # 6. Tweet text check (allow photo posts even if text is brief)
                            t_el = art.locator("div[data-testid='tweetText']").first
                            timeline_text = (t_el.text_content() or "").replace("\n", " ").strip() if t_el.count() > 0 else ""
                            if len(timeline_text) < 4 and not has_photo:
                                continue

                            # Lock this tweet_id in SQLite immediately to avoid repeat processing
                            cycle_start_time = time.time()
                            db.mark_handled(
                                tweet_id=tweet_id,
                                author=u_text[:40],
                                tweet_text=(timeline_text or "[配图推文]")[:200],
                                status="processing"
                            )
                            processed_one = True
                            consecutive_empty_scrolls = 0

                            # Optional Like on timeline
                            if self.do_like:
                                like_btn = art.locator("button[data-testid='like']").first
                                if like_btn.count() > 0 and like_btn.is_visible():
                                    try:
                                        like_btn.click()
                                        time.sleep(random.uniform(0.3, 0.6))
                                    except Exception:
                                        pass

                            # Human-like click into the tweet detail via timestamp link or permalink
                            target_url = f"https://x.com{href}" if href.startswith("/") else href
                            self.current_tweet["step"] = f"正在真人点击进入推文 #{tweet_id} 详情页..."
                            clicked = False
                            time_link = art.locator("time").locator("xpath=..").first
                            if time_link.count() > 0 and time_link.is_visible():
                                clicked = self._human_click(page, time_link)
                            elif link_el.count() > 0 and link_el.is_visible():
                                clicked = self._human_click(page, link_el)

                            try:
                                page.wait_for_url(f"**/status/{tweet_id}*", timeout=3500)
                            except Exception:
                                pass

                            # If DOM click didn't navigate, safely ensure we land on the exact target status
                            if tweet_id not in page.url:
                                page.goto(target_url, wait_until="domcontentloaded")
                            page.wait_for_timeout(2200)

                            if tweet_id not in page.url:
                                db.mark_handled(tweet_id, u_text[:40], (timeline_text or "[配图推文]")[:200], status="skipped_nav")
                                self.session_skipped += 1
                                page.goto("https://x.com/home", wait_until="domcontentloaded")
                                page.wait_for_timeout(2000)
                                break

                            # CRITICAL: Always re-read the ACTUAL main tweet directly from the Detail Page!
                            detail_articles = page.locator("article[data-testid='tweet']").all()
                            if not detail_articles:
                                db.mark_handled(tweet_id, u_text[:40], (timeline_text or "[配图推文]")[:200], status="skipped_no_detail")
                                self.session_skipped += 1
                                page.goto("https://x.com/home", wait_until="domcontentloaded")
                                page.wait_for_timeout(2000)
                                break

                            main_art = detail_articles[0]

                            # Extract author & tweet text from the actual active main tweet on screen
                            main_u_el = main_art.locator("div[data-testid='User-Name']").first
                            current_author = (main_u_el.text_content() or "").replace("\n", " ").strip() if main_u_el.count() > 0 else u_text

                            main_t_el = main_art.locator("div[data-testid='tweetText']").first
                            current_tweet_text = (main_t_el.text_content() or "").replace("\n", " ").strip() if main_t_el.count() > 0 else timeline_text

                            # Hybrid Vision (A+B Fusion): Extract photo from main tweet on detail view
                            img_ocr_text = ""
                            img_b64 = ""
                            try:
                                photo_el = main_art.locator("div[data-testid='tweetPhoto']").first
                                if photo_el.count() > 0 and photo_el.is_visible():
                                    self.current_tweet["step"] = "正在分析推文配图 (RapidOCR)..."
                                    img_bytes = photo_el.screenshot(type="jpeg", quality=85, timeout=2000)
                                    img_ocr_text = HybridVision.extract_local_ocr_text(img_bytes)
                                    img_b64 = HybridVision.image_bytes_to_base64(img_bytes)
                                    if img_ocr_text:
                                        db.log("INFO", f"配图 OCR 识别成功 (A+B融合): 「{img_ocr_text[:35]}...」")
                            except Exception as e:
                                db.log("DEBUG", f"配图处理跳过: {e}")

                            # Double-check if we already replied inside this thread & extract peer comments
                            already_replied_in_dom = False
                            peer_comments = []

                            for c_art in detail_articles[1:8]:
                                try:
                                    cu = (c_art.locator("div[data-testid='User-Name']").first.text_content() or "").lower()
                                    if SELF_HANDLE.lower() in cu:
                                        already_replied_in_dom = True
                                        break
                                    ct = (c_art.locator("div[data-testid='tweetText']").first.text_content() or "").replace("\n", " ").strip()
                                    if ct:
                                        peer_comments.append(ct)
                                except Exception:
                                    pass

                            if already_replied_in_dom:
                                db.mark_handled(tweet_id, current_author[:40], (current_tweet_text or "[配图推文]")[:200], status="already_replied")
                                db.log("WARN", f"检测到帖子 #{tweet_id} 已有本号回复，自动跳过防重")
                                self.session_skipped += 1
                            else:
                                # Think and craft reply using the EXACT tweet text on screen
                                topic_cat, reply_msg = ContextualThinker.analyze_and_craft(
                                    main_text=current_tweet_text,
                                    peer_comments=peer_comments,
                                    image_text=img_ocr_text,
                                    image_b64=img_b64
                                )
                                display_text = current_tweet_text or "[纯配图推文]"
                                if img_ocr_text:
                                    display_text += f" [配图识别: {img_ocr_text[:28]}...]"

                                self.current_tweet["tweet_id"] = tweet_id
                                self.current_tweet["author"] = current_author[:35]
                                self.current_tweet["text"] = display_text
                                self.current_tweet["peers"] = peer_comments[:4]
                                self.current_tweet["topic"] = topic_cat
                                self.current_tweet["reply"] = reply_msg
                                self.current_tweet["step"] = f"正在主贴输入回复: 「{reply_msg}」"

                                # Strictly reply only in the main thread top-level inline box with human simulation
                                reply_box = page.locator("div[data-testid='tweetTextarea_0']").first
                                if reply_box.count() > 0 and reply_box.is_visible():
                                    self._human_click(page, reply_box)
                                    time.sleep(random.uniform(0.3, 0.5))
                                    self._human_type(page, reply_msg)
                                    time.sleep(random.uniform(0.5, 0.8))

                                    send_btn = page.locator("button[data-testid='tweetButtonInline']").first
                                    if send_btn.count() > 0 and send_btn.is_visible() and send_btn.is_enabled():
                                        self._human_click(page, send_btn)
                                        page.wait_for_timeout(2400)

                                        # Rate-limit toast detection
                                        toast = page.locator("div[data-testid='toast']").first
                                        if toast.count() > 0 and toast.is_visible():
                                            t_txt = toast.text_content() or ""
                                            if any(kw in t_txt.lower() for kw in ["limit", "上限", "稍后", "自动产生", "无法完成"]):
                                                db.log("ERROR", f"触发 X 频控/风控安全保护: {t_txt}，已安全停机！建议放宽呼吸间隔或休息片刻。")
                                                try:
                                                    from core.notifier import notify_event
                                                    notify_event("X-Growth Studio · 风控停机", f"回复 {self.session_completed}/{self.target_count} 时触发 X 频控保护，已安全停机")
                                                except Exception:
                                                    pass
                                                self.state = "IDLE"
                                                self.current_tweet["step"] = f"触发风控保护安全停机: {t_txt}"
                                                return

                                        self.session_completed += 1
                                        peer_sum = " / ".join([p[:18] for p in peer_comments[:3]])
                                        db.mark_handled(
                                            tweet_id=tweet_id,
                                            author=current_author[:40],
                                            tweet_text=current_tweet_text[:200],
                                            peer_summary=peer_sum,
                                            topic_category=topic_cat,
                                            reply_sent=reply_msg,
                                            status="replied"
                                        )

                                        # Log immediate success
                                        proc_dur = round(time.time() - cycle_start_time, 2)
                                        last_reply_success_time = time.time()
                                        db.log(
                                            "SUCCESS",
                                            f"[{self.session_completed}/{self.target_count}] [{topic_cat}] 回复 {current_author[:18]}: 「{reply_msg}」 (参考 {len(peer_comments)} 条评论 | 执行 {proc_dur}s)"
                                        )
                                        try:
                                            from core.notifier import maybe_notify_reply
                                            maybe_notify_reply(self.session_completed, self.target_count)
                                        except Exception:
                                            pass
                                    else:
                                        db.mark_handled(tweet_id, current_author[:40], current_tweet_text[:200], status="skipped_btn_disabled")
                                        self.session_skipped += 1
                                else:
                                    db.mark_handled(tweet_id, current_author[:40], current_tweet_text[:200], status="skipped_locked_reply")
                                    self.session_skipped += 1

                            # Return naturally to timeline via back button like a real human
                            self.current_tweet["step"] = "正在真人点击退回主页时间线..."
                            back_btn = page.locator("button[data-testid='app-bar-back']").first
                            if back_btn.count() > 0 and back_btn.is_visible():
                                self._human_click(page, back_btn)
                                try:
                                    page.wait_for_url("**/home*", timeout=2800)
                                except Exception:
                                    pass

                            if "x.com/home" not in page.url:
                                try:
                                    page.go_back()
                                    page.wait_for_url("**/home*", timeout=2500)
                                except Exception:
                                    pass

                            if "x.com/home" not in page.url:
                                page.goto("https://x.com/home", wait_until="domcontentloaded")

                            settle_ms = 400 if self.turbo_mode else (min(1500, max(500, int(self.min_delay * 1000))) if self.min_delay <= 2 else 2200)
                            page.wait_for_timeout(settle_ms)

                            if self.turbo_mode:
                                wait_sec = 0.3
                            else:
                                wait_sec = random.uniform(self.min_delay, self.max_delay)
                            self._interruptible_sleep(wait_sec)

                            # Complete full cycle duration including natural breathing sleep
                            full_cycle_dur = round(time.time() - cycle_start_time, 2)
                            self.recent_cycle_times.append(full_cycle_dur)
                            if len(self.recent_cycle_times) > 20:
                                self.recent_cycle_times.pop(0)

                            self.current_run_replied += 1

                            # Progressive smoothing calibration:
                            if len(self.recent_cycle_times) == 1:
                                self.avg_cycle_seconds = full_cycle_dur
                                rem = max(0, self.target_count - self.session_completed)
                                self.eta_seconds = round(rem * self.avg_cycle_seconds, 1)
                                sp_m = round(60.0 / full_cycle_dur, 1) if full_cycle_dur > 0 else 0
                                db.log("INFO", f"首次周期耗时测算完成：含呼吸单条总计 {full_cycle_dur}s，初始预估速率 {sp_m} 条/分")
                            elif len(self.recent_cycle_times) < 20:
                                avg = sum(self.recent_cycle_times) / len(self.recent_cycle_times)
                                self.avg_cycle_seconds = round(avg, 2)
                                rem = max(0, self.target_count - self.session_completed)
                                self.eta_seconds = round(rem * self.avg_cycle_seconds, 1)
                            else:
                                avg = sum(self.recent_cycle_times) / len(self.recent_cycle_times)
                                self.avg_cycle_seconds = round(avg, 2)
                                rem = max(0, self.target_count - self.session_completed)
                                self.eta_seconds = round(rem * self.avg_cycle_seconds, 1)
                                if self.session_completed % 20 == 0:
                                    eta_m = round(self.eta_seconds / 60, 1)
                                    sp_m = round(60.0 / self.avg_cycle_seconds, 1) if self.avg_cycle_seconds > 0 else 0
                                    db.log("INFO", f"速率精算核准 (第 {self.session_completed} 轮)：最近20条平均 {self.avg_cycle_seconds}s/条 ({sp_m} 条/分)，预计剩余约 {eta_m} 分钟完成")

                            # Persist latest accurate metrics
                            db.set_setting("session_completed", str(self.session_completed))
                            db.set_setting("target_count", str(self.target_count))
                            db.set_setting("avg_cycle_seconds", str(self.avg_cycle_seconds))
                            db.set_setting("eta_seconds", str(self.eta_seconds))
                            break

                        except Exception as e:
                            db.log("WARN", f"单条处理异常保护跳过: {str(e)[:80]}")
                            self._clear_popups(page)
                            try:
                                if "x.com/home" not in page.url:
                                    page.goto("https://x.com/home")
                                    page.wait_for_timeout(2500)
                            except Exception:
                                pass
                            break

                    if not processed_one and not self._stop_event.is_set():
                        consecutive_empty_scrolls += 1
                        self.current_tweet["step"] = f"向下滚动加载更多时间线推文 ({consecutive_empty_scrolls}/6)..."
                        page.mouse.wheel(0, random.randint(550, 850))
                        time.sleep(random.uniform(2.2, 3.2))
                        if consecutive_empty_scrolls >= 6:
                            db.log("INFO", "连续滚动未发现新推文，刷新时间线获取最新流...")
                            page.goto("https://x.com/home")
                            page.wait_for_timeout(3000)
                            self._ensure_for_you_tab(page)
                            consecutive_empty_scrolls = 0

                if self.session_completed >= self.target_count:
                    db.log("SUCCESS", f"已完成全部目标 {self.session_completed}/{self.target_count} 条时间线回复！")
                    try:
                        from core.notification_worker import notification_worker
                        if notification_worker.state != "RUNNING" and not self._stop_event.is_set():
                            db.log("SUCCESS", "🎉 时间线评论目标全部达成！立即无缝接力开启【回今天主帖通知】任务...")
                            threading.Thread(target=lambda: notification_worker.start(target_count=100, min_delay=12, max_delay=22), daemon=True).start()
                    except Exception as e:
                        db.log("WARN", f"[接力联动] 启动通知回评失败: {e}")
                else:
                    db.log("INFO", f"任务已安全停止（本轮完成 {self.session_completed} 条）")

        except Exception as e:
            db.log("ERROR", f"工作引擎异常终止: {e}")
            self.state = "ERROR"
            self.current_tweet["step"] = f"异常停止: {e}"
            return

        self.state = "IDLE"
        self.current_tweet["step"] = "就绪（空闲）"


worker = AutomationWorker()
