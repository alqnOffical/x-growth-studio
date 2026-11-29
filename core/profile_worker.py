"""
ProfileRepliesWorker: Independent Automated Engine for Replying to Comments under User's Own Posts
====================================================================================================
Workflow & Highlights:
- Navigates to user's profile: https://x.com/{SELF_HANDLE}
- Scans user's main posts (top posts, pinned, and recent timeline posts)
- Clicks into each post detail (/status/{id})
- Scans all comments/replies under the post authored by OTHER users
- Checks SQLite deduplication (so each comment is replied to only once)
- Checks whether our account already replied to this comment
- Uses ContextualThinker (API or Local) to generate high-conversion, contextual responses
- Human simulation: clicks reply button on comment, types in dialog, clicks send
- Independent metrics: session_completed, target_count, avg_cycle_seconds, eta_seconds, speed
- Supports: start, pause, stop, reset, speed adjustments, turbo mode, think_mode selection
"""
import time
import random
import re
import threading
from playwright.sync_api import sync_playwright
import urllib.request
import json

from core.config import ADSPOWER_API_BASE, ADSPOWER_API_KEY, DEFAULT_PROFILE_ID, SELF_HANDLE
from core.db import db
from core.thinker import ContextualThinker


class ProfileRepliesWorker:
    def __init__(self):
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()

        self.state = "IDLE"          # IDLE, RUNNING, PAUSED, STOPPING, ERROR
        self.do_like = True
        self.min_delay = 12
        self.max_delay = 22
        self.think_mode = db.get_setting("profile_rep_think_mode", "inherit")  # inherit, api, local
        self.turbo_mode = db.get_setting("profile_rep_turbo_mode", "false").lower() == "true"

        try:
            self.session_completed = int(db.get_setting("profile_rep_session_completed", "0"))
        except Exception:
            self.session_completed = 0

        try:
            self.target_count = int(db.get_setting("profile_rep_target_count", "30"))
        except Exception:
            self.target_count = 30

        self.session_skipped = 0

        # Rate & ETA Metrics
        try:
            self.avg_cycle_seconds = float(db.get_setting("profile_rep_avg_cycle_seconds", "0.0"))
        except Exception:
            self.avg_cycle_seconds = 0.0

        try:
            self.eta_seconds = float(db.get_setting("profile_rep_eta_seconds", "0.0"))
        except Exception:
            self.eta_seconds = 0.0

        self.recent_cycle_times: list[float] = []

        self.current_task = {
            "post_id": "",
            "comment_id": "",
            "author": "",
            "comment_text": "",
            "reply": "",
            "step": "等待启动主帖评论回复任务..."
        }

    def reset_session(self) -> tuple[bool, str]:
        with self._lock:
            self.session_completed = 0
            self.session_skipped = 0
            self.avg_cycle_seconds = 0.0
            self.eta_seconds = 0.0
            self.recent_cycle_times.clear()
            db.set_setting("profile_rep_session_completed", "0")
            db.set_setting("profile_rep_avg_cycle_seconds", "0.0")
            db.set_setting("profile_rep_eta_seconds", "0.0")
            db.log("INFO", "[主帖回复] 已重置本轮任务进度为 0 (保留全部历史防重记录)")
            return True, "Session reset"

    def get_status(self) -> dict:
        remaining = max(0, self.target_count - self.session_completed)
        next_calc_in = max(0, 5 - (len(self.recent_cycle_times) % 5))
        stats = db.get_stats()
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
            "current_task": self.current_task,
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
            db.set_setting("profile_rep_turbo_mode", str(self.turbo_mode).lower())
            label = "已开启极速模式 (零呼吸)" if self.turbo_mode else "已关闭极速模式 (恢复拟人呼吸)"
            db.log("INFO", f"[主帖回复] {label}")
            return True, f"Turbo mode set to {self.turbo_mode}"

    def set_mode(self, mode: str) -> tuple[bool, str]:
        with self._lock:
            if mode not in ["inherit", "api", "local"]:
                return False, "Invalid mode"
            self.think_mode = mode
            db.set_setting("profile_rep_think_mode", mode)
            label = "跟随全局" if mode == "inherit" else ("大模型 API 驱动" if mode == "api" else "本地深度思考")
            db.log("INFO", f"[主帖回复] 互动思考模式已设置为：{label}")
            return True, f"Profile reply mode set to {mode}"

    def set_speed(self, min_delay: int, max_delay: int) -> tuple[bool, str]:
        with self._lock:
            self.min_delay = max(0, int(min_delay))
            self.max_delay = max(self.min_delay, int(max_delay))
            db.log("INFO", f"[主帖回复] 动态调整呼吸间隔为: {self.min_delay}~{self.max_delay}s")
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
            time.sleep(random.uniform(0.04, 0.08))
            if ch in "，。！？!?,":
                time.sleep(random.uniform(0.12, 0.20))

    def _human_click(self, page, locator) -> bool:
        try:
            el = locator.first
            if not el or not el.is_visible():
                return False
            el.scroll_into_view_if_needed(timeout=2500)
            time.sleep(random.uniform(0.15, 0.3))
            box = el.bounding_box()
            if not box:
                el.click(timeout=3000)
                return True

            target_x = box["x"] + box["width"] * random.uniform(0.35, 0.65)
            target_y = box["y"] + box["height"] * random.uniform(0.35, 0.65)

            steps = random.randint(4, 7)
            page.mouse.move(target_x, target_y, steps=steps)
            time.sleep(random.uniform(0.06, 0.14))

            page.mouse.down()
            time.sleep(random.uniform(0.06, 0.12))
            page.mouse.up()
            time.sleep(random.uniform(0.12, 0.22))
            return True
        except Exception:
            try:
                locator.first.click(timeout=2000)
                return True
            except Exception:
                return False

    def start(self, target_count: int = 30, do_like: bool = True, min_delay: int = 12, max_delay: int = 22) -> tuple[bool, str]:
        # Strict Global Single-Instance Browser Exclusive Check
        from core.worker import worker
        from core.post_worker import post_worker
        from core.notification_worker import notification_worker
        if worker.state == "RUNNING":
            worker.stop()
            time.sleep(1)
        if post_worker.state == "RUNNING":
            post_worker.stop()
            time.sleep(1)
        if notification_worker.state == "RUNNING":
            notification_worker.stop()
            time.sleep(1)
        with self._lock:
            self.min_delay = max(0, int(min_delay))
            self.max_delay = max(self.min_delay, int(max_delay))
            self.do_like = bool(do_like)
            self.target_count = max(1, int(target_count))
            db.set_setting("profile_rep_target_count", str(self.target_count))

            if self._thread and self._thread.is_alive():
                if self.state == "PAUSED":
                    self._pause_event.clear()
                    self.state = "RUNNING"
                    db.log("INFO", f"[主帖回复] 任务已更新参数并恢复运行：目标 {self.target_count} 条，呼吸 {self.min_delay}~{self.max_delay}s")
                    return True, "Resumed"
                db.log("INFO", f"[主帖回复] 动态更新参数：目标 {self.target_count} 条，呼吸 {self.min_delay}~{self.max_delay}s")
                return True, "Updated"

            if self.session_completed >= self.target_count:
                self.target_count = self.session_completed + 20
                db.set_setting("profile_rep_target_count", str(self.target_count))
            self.session_skipped = 0

            self._stop_event.clear()
            self._pause_event.clear()
            self.state = "RUNNING"

            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()
            db.log("INFO", f"[主帖回复] 启动主帖评论回复引擎：目标 {self.target_count} 条，呼吸 {self.min_delay}~{self.max_delay}s")
            return True, "Started"

    def pause(self) -> tuple[bool, str]:
        with self._lock:
            if self.state == "RUNNING":
                self._pause_event.set()
                self.state = "PAUSED"
                self.current_task["step"] = "已暂停"
                db.log("WARN", "[主帖回复] 用户暂停了主帖回复任务")
                return True, "Paused"
            return False, "Not running"

    def stop(self) -> tuple[bool, str]:
        with self._lock:
            if not self._thread or not self._thread.is_alive():
                self.state = "IDLE"
                self.current_task["step"] = "已停止"
                return True, "Already stopped"

            self.state = "STOPPING"
            self.current_task["step"] = "正在安全停止..."
            self._stop_event.set()
            self._pause_event.clear()
            db.log("WARN", "[主帖回复] 收到停止指令...")
            return True, "Stopping"

    def _run_loop(self):
        try:
            ws = self._get_cdp_ws()
        except Exception as e:
            self.state = "ERROR"
            self.current_task["step"] = f"连接 AdsPower 失败: {e}"
            db.log("ERROR", f"[主帖回复] 连接 AdsPower 失败: {e}")
            return

        clean_handle = SELF_HANDLE.lstrip("@")
        profile_url = f"https://x.com/{clean_handle}"

        try:
            with sync_playwright() as p:
                browser = p.chromium.connect_over_cdp(ws)
                ctx = browser.contexts[0]
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                page.bring_to_front()

                self.current_task["step"] = f"正在打开个人主页: {profile_url}..."
                page.goto(profile_url, wait_until="domcontentloaded")
                page.wait_for_timeout(3500)

                checked_post_ids = set()

                while self.session_completed < self.target_count and not self._stop_event.is_set():
                    while self._pause_event.is_set() and not self._stop_event.is_set():
                        time.sleep(0.4)
                    if self._stop_event.is_set():
                        break

                    # Ensure we are on the profile page to harvest user posts
                    if clean_handle.lower() not in page.url.lower():
                        page.goto(profile_url, wait_until="domcontentloaded")
                        page.wait_for_timeout(3000)

                    self.current_task["step"] = "正在扫描个人主页发布的原创推文..."
                    post_articles = page.locator("article").all()
                    target_post_hrefs = []

                    for art in post_articles:
                        try:
                            # Verify author is self
                            u_el = art.locator("div[data-testid='User-Name']").first
                            u_text = (u_el.text_content() or "").lower() if u_el.count() > 0 else ""
                            if clean_handle.lower() not in u_text:
                                continue

                            # Get status link
                            time_link = art.locator("time").locator("xpath=..").first
                            href = time_link.get_attribute("href") if time_link.count() > 0 else None
                            if not href or "/status/" not in href:
                                anc = art.locator("a[href*='/status/']").all()
                                for a in anc:
                                    h = a.get_attribute("href") or ""
                                    if f"/{clean_handle}/status/" in h and "/photo/" not in h:
                                        href = h
                                        break
                            if href and href not in target_post_hrefs:
                                m = re.search(r"/status/(\d+)", href)
                                if m and m.group(1) not in checked_post_ids:
                                    target_post_hrefs.append((m.group(1), href))
                        except Exception:
                            continue

                    if not target_post_hrefs:
                        self.current_task["step"] = "向下滚动主页探索更多主帖..."
                        page.mouse.wheel(0, random.randint(600, 900))
                        time.sleep(random.uniform(2.5, 3.5))
                        if len(checked_post_ids) > 25:
                            # Reset checked post set to allow looping back
                            checked_post_ids.clear()
                            page.goto(profile_url, wait_until="domcontentloaded")
                            page.wait_for_timeout(3000)
                        continue

                    # Process each user post
                    for main_post_id, post_href in target_post_hrefs:
                        if self._stop_event.is_set() or self.session_completed >= self.target_count:
                            break
                        checked_post_ids.add(main_post_id)

                        target_url = f"https://x.com{post_href}" if post_href.startswith("/") else post_href
                        self.current_task["post_id"] = main_post_id
                        self.current_task["step"] = f"正在进入主帖 #{main_post_id} 详情页检查回复..."
                        page.goto(target_url, wait_until="domcontentloaded")
                        page.wait_for_timeout(3000)

                        detail_articles = page.locator("article").all()
                        if len(detail_articles) <= 1:
                            # Only main post, no comments from anyone
                            continue

                        main_art = detail_articles[0]
                        main_post_text = (main_art.locator("div[data-testid='tweetText']").first.text_content() or "").strip() if main_art.locator("div[data-testid='tweetText']").count() > 0 else ""

                        # Scan comments under main post
                        comments_to_process = detail_articles[1:]

                        for c_art in comments_to_process:
                            if self._stop_event.is_set() or self.session_completed >= self.target_count:
                                break
                            while self._pause_event.is_set() and not self._stop_event.is_set():
                                time.sleep(0.4)

                            try:
                                # 1. Author check - skip if it is our own reply!
                                cu_el = c_art.locator("div[data-testid='User-Name']").first
                                cu_text = (cu_el.text_content() or "").replace("\n", " ").strip() if cu_el.count() > 0 else ""
                                if clean_handle.lower() in cu_text.lower():
                                    continue

                                # 2. Extract comment ID
                                time_link = c_art.locator("time").locator("xpath=..").first
                                c_href = time_link.get_attribute("href") if time_link.count() > 0 else ""
                                if not c_href:
                                    anc = c_art.locator("a[href*='/status/']").all()
                                    for a in anc:
                                        h = a.get_attribute("href") or ""
                                        if "/status/" in h and "/photo/" not in h:
                                            c_href = h
                                            break

                                if not c_href:
                                    continue

                                m_cid = re.search(r"/status/(\d+)", c_href)
                                if not m_cid:
                                    continue
                                comment_id = m_cid.group(1)

                                # Deduplication check: if handled, skip
                                if db.is_handled(comment_id):
                                    continue

                                # Extract comment text
                                ct_el = c_art.locator("div[data-testid='tweetText']").first
                                comment_text = (ct_el.text_content() or "").replace("\n", " ").strip() if ct_el.count() > 0 else ""

                                cycle_start_time = time.time()
                                db.mark_handled(
                                    tweet_id=comment_id,
                                    author=cu_text[:40],
                                    tweet_text=comment_text[:200],
                                    status="processing",
                                    module_type="profile_replier"
                                )

                                # Optional: Like the user's comment
                                if self.do_like:
                                    like_btn = c_art.locator("button[data-testid='like']").first
                                    if like_btn.count() > 0 and like_btn.is_visible():
                                        try:
                                            self._human_click(page, like_btn)
                                            time.sleep(random.uniform(0.3, 0.5))
                                        except Exception:
                                            pass

                                # Generate warm/high-conversion reply
                                actual_mode = None if self.think_mode == "inherit" else self.think_mode
                                topic_cat, reply_msg = ContextualThinker.generate_mention_reply(
                                    user=cu_text[:25],
                                    text=f"[针对我发布的主帖「{main_post_text[:60]}...」网友评论]: {comment_text}",
                                    override_mode=actual_mode
                                )

                                self.current_task["comment_id"] = comment_id
                                self.current_task["author"] = cu_text[:35]
                                self.current_task["comment_text"] = comment_text
                                self.current_task["reply"] = reply_msg
                                self.current_task["step"] = f"正在回复主帖下的评论: 「{reply_msg}」"

                                # Click reply button on the comment article
                                rep_btn = c_art.locator("button[data-testid='reply']").first
                                if rep_btn.count() > 0 and rep_btn.is_visible():
                                    self._human_click(page, rep_btn)
                                    time.sleep(random.uniform(0.6, 1.2))

                                    # The popup dialog will open
                                    dialog = page.locator("div[aria-modal='true'], div[role='dialog']:visible").first
                                    if dialog.count() == 0 or not dialog.is_visible():
                                        dialog = page.locator("div[role='dialog']").all()
                                        dialog = [d for d in dialog if d.is_visible()]
                                        dialog = dialog[0] if dialog else page.locator("div[aria-modal='true']").first

                                    if dialog.count() > 0 and dialog.is_visible():
                                        reply_box = dialog.locator("div[role='textbox'], div[data-testid='tweetTextarea_0']").first
                                        if reply_box.count() > 0 and reply_box.is_visible():
                                            self._human_click(page, reply_box)
                                            time.sleep(random.uniform(0.3, 0.5))
                                            self._human_type(page, reply_msg)
                                            time.sleep(random.uniform(0.5, 0.8))

                                            send_btn = dialog.locator("button[data-testid='tweetButton']").first
                                            if send_btn.count() > 0 and send_btn.is_visible() and send_btn.is_enabled():
                                                self._human_click(page, send_btn)
                                                page.wait_for_timeout(2500)

                                                # Check rate limit toast
                                                toast = page.locator("div[data-testid='toast']").first
                                                if toast.count() > 0 and toast.is_visible():
                                                    t_txt = toast.text_content() or ""
                                                    if any(kw in t_txt.lower() for kw in ["limit", "上限", "稍后", "自动产生", "无法完成"]):
                                                        db.log("ERROR", f"[主帖回复] 触发 X 频控风控保护: {t_txt}，已安全停机！")
                                                        self.state = "IDLE"
                                                        self.current_task["step"] = f"触发风控停机: {t_txt}"
                                                        return

                                                self.session_completed += 1
                                                db.mark_handled(
                                                    tweet_id=comment_id,
                                                    author=cu_text[:40],
                                                    tweet_text=comment_text[:200],
                                                    peer_summary=f"主帖 #{main_post_id}",
                                                    topic_category=topic_cat,
                                                    reply_sent=reply_msg,
                                                    status="replied",
                                                    module_type="profile_replier"
                                                )

                                                proc_dur = round(time.time() - cycle_start_time, 2)
                                                db.log(
                                                    "SUCCESS",
                                                    f"[主帖回复] [{self.session_completed}/{self.target_count}] [{topic_cat}] 回复 {cu_text[:16]}: 「{reply_msg}」 (主帖 #{main_post_id} | 耗时 {proc_dur}s)"
                                                )
                                            else:
                                                db.mark_handled(comment_id, cu_text[:40], comment_text[:200], status="skipped_send_disabled", module_type="profile_replier")
                                                self.session_skipped += 1
                                        else:
                                            db.mark_handled(comment_id, cu_text[:40], comment_text[:200], status="skipped_no_box", module_type="profile_replier")
                                            self.session_skipped += 1
                                    else:
                                        db.mark_handled(comment_id, cu_text[:40], comment_text[:200], status="skipped_no_dialog", module_type="profile_replier")
                                        self.session_skipped += 1
                                else:
                                    db.mark_handled(comment_id, cu_text[:40], comment_text[:200], status="skipped_no_rep_btn", module_type="profile_replier")
                                    self.session_skipped += 1

                                # Clean up open modals if any
                                close_btn = page.locator("button[data-testid='app-bar-close']").first
                                if close_btn.count() > 0 and close_btn.is_visible():
                                    try:
                                        close_btn.click()
                                    except Exception:
                                        pass

                                # Breathe
                                if self.turbo_mode:
                                    wait_sec = 0.5
                                else:
                                    wait_sec = random.uniform(self.min_delay, self.max_delay)

                                end_t = time.time() + wait_sec
                                while time.time() < end_t and not self._stop_event.is_set():
                                    rem_b = max(0, int(end_t - time.time()))
                                    self.current_task["step"] = f"拟人呼吸冷却中 ({rem_b}s)..."
                                    time.sleep(0.5)

                                full_cycle_dur = round(time.time() - cycle_start_time, 2)
                                self.recent_cycle_times.append(full_cycle_dur)
                                if len(self.recent_cycle_times) > 20:
                                    self.recent_cycle_times.pop(0)

                                avg = sum(self.recent_cycle_times) / len(self.recent_cycle_times)
                                self.avg_cycle_seconds = round(avg, 2)
                                rem = max(0, self.target_count - self.session_completed)
                                self.eta_seconds = round(rem * self.avg_cycle_seconds, 1)

                                db.set_setting("profile_rep_session_completed", str(self.session_completed))
                                db.set_setting("profile_rep_target_count", str(self.target_count))
                                db.set_setting("profile_rep_avg_cycle_seconds", str(self.avg_cycle_seconds))
                                db.set_setting("profile_rep_eta_seconds", str(self.eta_seconds))

                            except Exception as e:
                                db.log("WARN", f"[主帖回复] 单条处理异常保护: {e}")
                                continue

                db.log("INFO", f"[主帖回复] 任务已停止（本轮互动 {self.session_completed} 条）")
        except Exception as e:
            db.log("ERROR", f"[主帖回复] 引擎运行异常终止: {e}")
            self.state = "ERROR"
            self.current_task["step"] = f"异常: {e}"
            return

        self.state = "IDLE"
        self.current_task["step"] = "就绪（空闲）"


profile_worker = ProfileRepliesWorker()
