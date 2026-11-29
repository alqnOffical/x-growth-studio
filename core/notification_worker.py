"""
NotificationWorker: Independent Threaded Automated Notifications & Mentions Replier
Handles:
- Navigates to https://x.com/notifications/mentions
- Detects mentions, replies, and notifications from real users
- Checks SQLite deduplication so each mention is only replied once
- Extracts user's mention text and generates warm/humorous reply (API or Local)
- Human clicks into mention thread, replies, and clicks send
- Independent lifecycle (start, pause, stop, reset, ETA, speed sync)
"""
import time
import random
import re
import threading
from playwright.sync_api import sync_playwright

from core.config import ADSPOWER_API_BASE, ADSPOWER_API_KEY, DEFAULT_PROFILE_ID, SELF_HANDLE
from core.db import db
from core.thinker import ContextualThinker
import urllib.request
import json


class NotificationWorker:
    def __init__(self):
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()

        self.state = "IDLE"          # IDLE, RUNNING, PAUSED, STOPPING, ERROR
        self.do_like = True
        self.min_delay = 10
        self.max_delay = 20
        self.think_mode = db.get_setting("notif_think_mode", "inherit")  # inherit, api, local
        self.turbo_mode = db.get_setting("notif_turbo_mode", "false").lower() == "true"

        try:
            self.session_completed = int(db.get_setting("notif_session_completed", "0"))
        except Exception:
            self.session_completed = 0

        try:
            self.target_count = int(db.get_setting("notif_target_count", "50"))
        except Exception:
            self.target_count = 50

        self.session_skipped = 0

        # Rate & ETA Metrics
        try:
            self.avg_cycle_seconds = float(db.get_setting("notif_avg_cycle_seconds", "0.0"))
        except Exception:
            self.avg_cycle_seconds = 0.0

        try:
            self.eta_seconds = float(db.get_setting("notif_eta_seconds", "0.0"))
        except Exception:
            self.eta_seconds = 0.0

        self.recent_cycle_times: list[float] = []

        self.current_notif = {
            "tweet_id": "",
            "author": "",
            "text": "",
            "reply": "",
            "step": "等待启动通知互动..."
        }

    def reset_session(self) -> tuple[bool, str]:
        with self._lock:
            self.session_completed = 0
            self.session_skipped = 0
            self.avg_cycle_seconds = 0.0
            self.eta_seconds = 0.0
            self.recent_cycle_times.clear()
            db.set_setting("notif_session_completed", "0")
            db.set_setting("notif_avg_cycle_seconds", "0.0")
            db.set_setting("notif_eta_seconds", "0.0")
            db.log("INFO", "[通知模块] 已重置通知互动进度为 0 (保留全部回复审计)")
            return True, "Notification session reset"

    def get_status(self) -> dict:
        stats = db.get_stats()
        remaining = max(0, self.target_count - self.session_completed)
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
            "think_mode": self.think_mode,
            "current_notif": self.current_notif,
            "avg_cycle_seconds": self.avg_cycle_seconds,
            "eta_seconds": self.eta_seconds,
            "remaining_count": remaining,
            "next_calc_in": next_calc_in,
            "sample_count": len(self.recent_cycle_times),
            "speed_per_min": round(60.0 / self.avg_cycle_seconds, 1) if self.avg_cycle_seconds > 0 else 0.0,
            "db_stats": stats
        }

    def set_turbo(self, enabled: bool) -> tuple[bool, str]:
        with self._lock:
            self.turbo_mode = bool(enabled)
            db.set_setting("notif_turbo_mode", str(self.turbo_mode).lower())
            label = "已开启极速互动模式 (零呼吸抢回)" if self.turbo_mode else "已关闭极速互动模式 (恢复正常呼吸)"
            db.log("INFO", f"[通知模块] {label}")
            return True, f"Notification turbo mode set to {self.turbo_mode}"

    def set_mode(self, mode: str) -> tuple[bool, str]:
        with self._lock:
            if mode not in ["inherit", "api", "local"]:
                return False, "Invalid mode"
            self.think_mode = mode
            db.set_setting("notif_think_mode", mode)
            label = "跟随全局" if mode == "inherit" else ("大模型 API 驱动" if mode == "api" else "本地深度思考")
            db.log("INFO", f"[通知模块] 互动思考模式已设置为：{label}")
            return True, f"Notification mode set to {mode}"

    def set_speed(self, min_delay: int, max_delay: int) -> tuple[bool, str]:
        with self._lock:
            self.min_delay = max(0, int(min_delay))
            self.max_delay = max(self.min_delay, int(max_delay))
            db.log("INFO", f"[通知模块] 动态调整呼吸间隔为: {self.min_delay}~{self.max_delay}s")
            return True, "Speed updated"

    @staticmethod
    def _get_cdp_ws() -> str:
        url = f"{ADSPOWER_API_BASE}/api/v1/browser/active?user_id={DEFAULT_PROFILE_ID}"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {ADSPOWER_API_KEY}"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("code") != 0 or "data" not in data:
                raise RuntimeError(f"AdsPower 环境未激活: {data}")
            return data["data"]["ws"]["puppeteer"]

    def _human_type(self, page, text: str):
        if self.turbo_mode:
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

    def _human_click(self, page, locator) -> bool:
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

    def start(self, target_count: int = 50, do_like: bool = True, min_delay: int = 10, max_delay: int = 20) -> tuple[bool, str]:
        with self._lock:
            self.min_delay = max(0, int(min_delay))
            self.max_delay = max(self.min_delay, int(max_delay))
            self.do_like = bool(do_like)
            self.target_count = max(1, int(target_count))
            db.set_setting("notif_target_count", str(self.target_count))

            if self._thread and self._thread.is_alive():
                if self.state == "PAUSED":
                    self._pause_event.clear()
                    self.state = "RUNNING"
                    db.log("INFO", f"[通知模块] 互动线程已更新参数并恢复运行：目标 {self.target_count} 条，呼吸 {self.min_delay}~{self.max_delay}s")
                    return True, "Resumed"
                db.log("INFO", f"[通知模块] 动态更新通知互动参数：目标 {self.target_count} 条，呼吸 {self.min_delay}~{self.max_delay}s")
                return True, "Updated"

            if self.session_completed >= self.target_count:
                self.target_count = self.session_completed + 20
                db.set_setting("notif_target_count", str(self.target_count))
            self.session_skipped = 0

            self._stop_event.clear()
            self._pause_event.clear()
            self.state = "RUNNING"

            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()
            db.log("INFO", f"[通知模块] 启动通知回复引擎：目标 {self.target_count} 条，呼吸 {self.min_delay}~{self.max_delay}s")
            return True, "Started"

    def pause(self) -> tuple[bool, str]:
        with self._lock:
            if self.state == "RUNNING":
                self._pause_event.set()
                self.state = "PAUSED"
                self.current_notif["step"] = "已暂停"
                db.log("WARN", "[通知模块] 用户暂停了通知回复任务")
                return True, "Paused"
            return False, "Not running"

    def stop(self) -> tuple[bool, str]:
        with self._lock:
            if not self._thread or not self._thread.is_alive():
                self.state = "IDLE"
                self.current_notif["step"] = "已停止"
                return True, "Already stopped"

            self.state = "STOPPING"
            self.current_notif["step"] = "正在安全停止..."
            self._stop_event.set()
            self._pause_event.clear()
            db.log("WARN", "[通知模块] 收到停止指令...")
            return True, "Stopping"

    def _run_loop(self):
        try:
            ws = self._get_cdp_ws()
        except Exception as e:
            self.state = "ERROR"
            self.current_notif["step"] = f"连接 AdsPower 失败: {e}"
            db.log("ERROR", f"[通知模块] 连接 AdsPower 失败: {e}")
            return

        try:
            with sync_playwright() as p:
                browser = p.chromium.connect_over_cdp(ws)
                ctx = browser.contexts[0]
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                page.bring_to_front()

                if "notifications" not in page.url:
                    self.current_notif["step"] = "正在进入通知 @ 提及页面..."
                    page.goto("https://x.com/notifications/mentions", wait_until="domcontentloaded")
                    page.wait_for_timeout(3000)

                consecutive_empty = 0

                while self.session_completed < self.target_count and not self._stop_event.is_set():
                    while self._pause_event.is_set() and not self._stop_event.is_set():
                        time.sleep(0.4)
                    if self._stop_event.is_set():
                        break

                    if "notifications" not in page.url:
                        page.goto("https://x.com/notifications/mentions", wait_until="domcontentloaded")
                        page.wait_for_timeout(2500)

                    self.current_notif["step"] = "正在扫描未回复的通知与 @ 提及..."
                    articles = page.locator("article").all()
                    processed_one = False

                    for art in articles:
                        if self._stop_event.is_set() or self._pause_event.is_set():
                            break
                        try:
                            # 1. Check author
                            u_el = art.locator("div[data-testid='User-Name']").first
                            u_text = (u_el.text_content() or "").replace("\n", " ").strip() if u_el.count() > 0 else ""
                            if SELF_HANDLE.lower() in u_text.lower():
                                continue

                            # 2. Extract tweet link & ID
                            time_link = art.locator("time").locator("xpath=..").first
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

                            t_el = art.locator("div[data-testid='tweetText']").first
                            notif_text = (t_el.text_content() or "").replace("\n", " ").strip() if t_el.count() > 0 else ""

                            cycle_start_time = time.time()
                            db.mark_handled(
                                tweet_id=tweet_id,
                                author=u_text[:40],
                                tweet_text=notif_text[:200],
                                status="processing",
                                module_type="notifier"
                            )
                            processed_one = True
                            consecutive_empty = 0

                            # Optional Like
                            if self.do_like:
                                like_btn = art.locator("button[data-testid='like']").first
                                if like_btn.count() > 0 and like_btn.is_visible():
                                    try:
                                        self._human_click(page, like_btn)
                                        time.sleep(random.uniform(0.3, 0.5))
                                    except Exception:
                                        pass

                            # Enter detail page to reply
                            target_url = f"https://x.com{href}" if href.startswith("/") else href
                            self.current_notif["step"] = f"正在真人点击进入互动 #{tweet_id}..."
                            clicked = False
                            if time_link.count() > 0 and time_link.is_visible():
                                clicked = self._human_click(page, time_link)

                            try:
                                page.wait_for_url(f"**/status/{tweet_id}*", timeout=3500)
                            except Exception:
                                pass

                            if tweet_id not in page.url:
                                page.goto(target_url, wait_until="domcontentloaded")
                            page.wait_for_timeout(2200)

                            # Detail articles
                            detail_articles = page.locator("article[data-testid='tweet']").all()
                            if not detail_articles:
                                db.mark_handled(tweet_id, u_text[:40], notif_text[:200], status="skipped_no_detail", module_type="notifier")
                                self.session_skipped += 1
                                page.goto("https://x.com/notifications/mentions", wait_until="domcontentloaded")
                                page.wait_for_timeout(2000)
                                break

                            # Double check if this notification is a reply under OUR OWN root post!
                            # The user strictly requires: "只是别人回我主帖下的哦" (Only replies under my own main posts)
                            if detail_articles:
                                root_art = detail_articles[0]
                                try:
                                    root_u = (root_art.locator("div[data-testid='User-Name']").first.text_content() or "").lower()
                                    if SELF_HANDLE.lower() not in root_u:
                                        db.mark_handled(tweet_id, u_text[:40], notif_text[:200], status="skipped_not_my_post", module_type="notifier")
                                        db.log("INFO", f"[通知模块] 互动 #{tweet_id} 的主贴作者非本号({root_u[:25]})，严格跳过（仅回本人主贴下的评论）")
                                        self.session_skipped += 1
                                        page.goto("https://x.com/notifications/mentions", wait_until="domcontentloaded")
                                        page.wait_for_timeout(2000)
                                        break
                                except Exception as e:
                                    pass

                            # Double check if we already replied to this tweet
                            # We check articles AFTER the first one (replies), or check if there is an article authored by SELF_HANDLE replying to this tweet.
                            already_replied = False
                            for c_art in detail_articles[1:]:
                                try:
                                    cu = (c_art.locator("div[data-testid='User-Name']").first.text_content() or "").lower()
                                    if SELF_HANDLE.lower() in cu:
                                        already_replied = True
                                        break
                                except Exception:
                                    pass

                            if already_replied:
                                db.mark_handled(tweet_id, u_text[:40], notif_text[:200], status="already_replied", module_type="notifier")
                                db.log("WARN", f"[通知模块] 检测到互动 #{tweet_id} 已回复过，跳过防重")
                                self.session_skipped += 1
                            else:
                                actual_mode = None if self.think_mode == "inherit" else self.think_mode
                                topic_cat, reply_msg = ContextualThinker.generate_mention_reply(user=u_text[:25], text=notif_text, override_mode=actual_mode)

                                self.current_notif["tweet_id"] = tweet_id
                                self.current_notif["author"] = u_text[:35]
                                self.current_notif["text"] = notif_text
                                self.current_notif["reply"] = reply_msg
                                self.current_notif["step"] = f"正在回复网友通知: 「{reply_msg}」"

                                reply_box = page.locator("div[role='textbox'], div[data-testid='tweetTextarea_0']").first
                                if reply_box.count() > 0 and reply_box.is_visible():
                                    self._human_click(page, reply_box)
                                    time.sleep(random.uniform(0.3, 0.5))
                                    self._human_type(page, reply_msg)
                                    time.sleep(random.uniform(0.4, 0.7))

                                    send_btn = page.locator("button[data-testid='tweetButtonInline'], button[data-testid='tweetButton']").first
                                    if send_btn.count() > 0 and send_btn.is_visible() and send_btn.is_enabled():
                                        self._human_click(page, send_btn)
                                        page.wait_for_timeout(2400)

                                        self.session_completed += 1
                                        db.mark_handled(
                                            tweet_id=tweet_id,
                                            author=u_text[:40],
                                            tweet_text=notif_text[:200],
                                            peer_summary="粉丝/网友互动",
                                            topic_category=topic_cat,
                                            reply_sent=reply_msg,
                                            status="replied",
                                            module_type="notifier"
                                        )

                                        proc_dur = round(time.time() - cycle_start_time, 2)
                                        db.log(
                                            "SUCCESS",
                                            f"[通知模块] [{self.session_completed}/{self.target_count}] [{topic_cat}] 回复 {u_text[:16]}: 「{reply_msg}」 (执行 {proc_dur}s)"
                                        )
                                    else:
                                        db.mark_handled(tweet_id, u_text[:40], notif_text[:200], status="skipped_btn_disabled", module_type="notifier")
                                        self.session_skipped += 1
                                else:
                                    db.mark_handled(tweet_id, u_text[:40], notif_text[:200], status="skipped_locked_reply", module_type="notifier")
                                    self.session_skipped += 1

                            # Return to notifications
                            self.current_notif["step"] = "正在退回通知列表..."
                            back_btn = page.locator("button[data-testid='app-bar-back']").first
                            if back_btn.count() > 0 and back_btn.is_visible():
                                self._human_click(page, back_btn)
                                try:
                                    page.wait_for_url("**/notifications*", timeout=2500)
                                except Exception:
                                    pass

                            if "notifications" not in page.url:
                                page.goto("https://x.com/notifications/mentions", wait_until="domcontentloaded")
                                page.wait_for_timeout(2000)

                            if self.turbo_mode:
                                wait_sec = 0.3
                            else:
                                wait_sec = random.uniform(self.min_delay, self.max_delay)
                            time.sleep(wait_sec)

                            full_cycle_dur = round(time.time() - cycle_start_time, 2)
                            self.recent_cycle_times.append(full_cycle_dur)
                            if len(self.recent_cycle_times) > 20:
                                self.recent_cycle_times.pop(0)

                            avg = sum(self.recent_cycle_times) / len(self.recent_cycle_times)
                            self.avg_cycle_seconds = round(avg, 2)
                            rem = max(0, self.target_count - self.session_completed)
                            self.eta_seconds = round(rem * self.avg_cycle_seconds, 1)

                            db.set_setting("notif_session_completed", str(self.session_completed))
                            db.set_setting("notif_target_count", str(self.target_count))
                            db.set_setting("notif_avg_cycle_seconds", str(self.avg_cycle_seconds))
                            db.set_setting("notif_eta_seconds", str(self.eta_seconds))
                            break

                        except Exception as e:
                            db.log("WARN", f"[通知模块] 处理异常保护: {e}")
                            page.goto("https://x.com/notifications/mentions", wait_until="domcontentloaded")
                            page.wait_for_timeout(2500)
                            break

                    if not processed_one and not self._stop_event.is_set():
                        consecutive_empty += 1
                        self.current_notif["step"] = f"向下滚动检查更多历史提及 ({consecutive_empty}/5)..."
                        page.mouse.wheel(0, random.randint(450, 750))
                        time.sleep(random.uniform(2.0, 3.0))
                        if consecutive_empty >= 5:
                            db.log("INFO", "[通知模块] 未发现新未回复通知，刷新列表...")
                            page.goto("https://x.com/notifications/mentions", wait_until="domcontentloaded")
                            page.wait_for_timeout(3000)
                            consecutive_empty = 0

                db.log("INFO", f"[通知模块] 任务已停止（本轮互动 {self.session_completed} 条）")
        except Exception as e:
            db.log("ERROR", f"[通知模块] 运行异常终止: {e}")
            self.state = "ERROR"
            self.current_notif["step"] = f"异常: {e}"
            return

        self.state = "IDLE"
        self.current_notif["step"] = "就绪（空闲）"


notification_worker = NotificationWorker()
