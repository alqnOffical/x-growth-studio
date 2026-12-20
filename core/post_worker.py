"""
PostWorker: Independent Threaded Automated Tweet Publisher for X-Growth Studio
Handles:
- Direct instant post with AI-generated or custom copy
- Batch scheduled/queued publishing
- Human-like typing, modal opening, send button click, and confirmation
- Dedicated SQLite metrics and persistence
"""
import os
import time
import random
import threading
import json
from playwright.sync_api import sync_playwright

from core.config import ADSPOWER_API_BASE, ADSPOWER_API_KEY, DEFAULT_PROFILE_ID
from core.db import db
from core.thinker import ContextualThinker
import urllib.request
import json


class PostWorker:
    def __init__(self):
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()

        self.state = "IDLE"          # IDLE, RUNNING, PAUSED, STOPPING, ERROR
        self.min_delay = 30
        self.max_delay = 60
        self.turbo_mode = db.get_setting("post_turbo_mode", "false").lower() == "true"

        try:
            self.session_completed = int(db.get_setting("post_session_completed", "0"))
        except Exception:
            self.session_completed = 0

        try:
            self.target_count = int(db.get_setting("post_target_count", "10"))
        except Exception:
            self.target_count = 10

        self.session_skipped = 0
        self.topic = db.get_setting("post_default_topic", "AI与打工人日常")

        self.current_post = {
            "topic": "",
            "content": "",
            "step": "等待发帖指令..."
        }

    def reset_session(self) -> tuple[bool, str]:
        with self._lock:
            self.session_completed = 0
            self.session_skipped = 0
            db.set_setting("post_session_completed", "0")
            db.log("INFO", "[发帖模块] 已重置发帖进度为 0 (保留全部已发布记录)")
            return True, "Post session reset"

    def get_status(self) -> dict:
        stats = db.get_stats()
        queue = db.get_post_queue(status="pending")
        return {
            "state": self.state,
            "target_count": self.target_count,
            "session_completed": self.session_completed,
            "session_skipped": self.session_skipped,
            "min_delay": self.min_delay,
            "max_delay": self.max_delay,
            "turbo_mode": self.turbo_mode,
            "topic": self.topic,
            "current_post": self.current_post,
            "queue_pending_count": len(queue),
            "db_stats": stats
        }

    def set_turbo(self, enabled: bool) -> tuple[bool, str]:
        with self._lock:
            self.turbo_mode = bool(enabled)
            db.set_setting("post_turbo_mode", str(self.turbo_mode).lower())
            label = "已开启极速发帖模式 (零间隔连续发布)" if self.turbo_mode else "已关闭极速发帖模式 (恢复正常呼吸)"
            db.log("INFO", f"[发帖模块] {label}")
            return True, f"Post turbo mode set to {self.turbo_mode}"

    def set_speed(self, min_delay: int, max_delay: int) -> tuple[bool, str]:
        with self._lock:
            self.min_delay = max(5, int(min_delay))
            self.max_delay = max(self.min_delay, int(max_delay))
            db.log("INFO", f"[发帖模块] 调整发帖间隔为: {self.min_delay}~{self.max_delay}s")
            return True, "Speed updated"

    @staticmethod
    def _get_cdp_ws() -> str:
        from core.browser_connector import get_cdp_ws
        return get_cdp_ws()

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
            time.sleep(random.uniform(0.03, 0.08))
            if ch in "\n，。！？!?,":
                time.sleep(random.uniform(0.12, 0.25))

    def _human_click(self, page, locator) -> bool:
        try:
            if not locator or locator.count() == 0:
                return False
            el = locator.first
            if self.turbo_mode:
                el.click(timeout=1500)
                return True
            el.scroll_into_view_if_needed(timeout=2500)
            time.sleep(random.uniform(0.12, 0.22))
            box = el.bounding_box()
            if not box:
                el.click(timeout=3000)
                return True
            target_x = box["x"] + box["width"] * random.uniform(0.35, 0.65)
            target_y = box["y"] + box["height"] * random.uniform(0.35, 0.65)
            page.mouse.move(target_x, target_y, steps=random.randint(4, 7))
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

    def _attach_media(self, page, media_paths: list[str] | None) -> tuple[bool, str]:
        """Attach up to 4 local images/GIFs via X's hidden fileInput and wait for preview upload."""
        valid_paths = [p for p in (media_paths or []) if p and os.path.isfile(p)][:4]
        if not valid_paths:
            return True, ""
        try:
            file_input = page.locator("input[data-testid='fileInput'], input[type='file'][accept*='image']").first
            if not file_input or file_input.count() == 0:
                return False, "未能定位到推文图片上传控件 (fileInput)"
            file_input.set_input_files(valid_paths)
            # Wait for attachment preview & send button enabled (GIF/large images can take a few seconds)
            for _ in range(24):
                time.sleep(0.5)
                att = page.locator("div[data-testid='attachments']").first
                send_btn = page.locator("button[data-testid='tweetButton'], button[data-testid='tweetButtonInline']").first
                if att.count() > 0 and att.is_visible() and send_btn.count() > 0 and send_btn.is_enabled():
                    db.log("INFO", f"[发帖模块] 已附加 {len(valid_paths)} 张配图并加载完成")
                    return True, ""
            return True, ""
        except Exception as e:
            return False, f"附加配图失败: {e}"

    def _pick_auto_media(self) -> list[str]:
        """Pick 1 random unused image from configured local media folder (optional)."""
        folder = (db.get_setting("post_auto_media_dir", "") or "").strip()
        if not folder or not os.path.isdir(folder):
            return []
        exts = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
        files = [
            os.path.join(folder, name)
            for name in os.listdir(folder)
            if os.path.splitext(name)[1].lower() in exts and os.path.isfile(os.path.join(folder, name))
        ]
        if not files:
            return []
        try:
            used = set(json.loads(db.get_setting("used_auto_media", "[]") or "[]"))
        except Exception:
            used = set()
        unused = [f for f in files if f not in used]
        if not unused:
            used.clear()
            unused = files
        chosen = random.choice(unused)
        used.add(chosen)
        db.set_setting("used_auto_media", json.dumps(list(used)[-500:], ensure_ascii=False))
        return [chosen]

    def _open_standalone_composer(self, page):
        """Ensure we are on a standalone post composer (never a /status/ reply box)."""
        cur_url = page.url or ""
        if "/status/" in cur_url or ("x.com/home" not in cur_url and "x.com/compose/post" not in cur_url):
            page.goto("https://x.com/home", timeout=20000)
            page.wait_for_timeout(2000)

        # Open standalone compose modal via SideNav button
        if "x.com/compose/post" not in (page.url or ""):
            side_btn = page.locator("a[data-testid='SideNav_NewTweet_Button']").first
            if side_btn.count() > 0 and side_btn.is_visible():
                self._human_click(page, side_btn)
                page.wait_for_timeout(1500)

        # Scope strictly inside the compose dialog if present; fallback to /compose/post
        dialog = page.locator("div[role='dialog']").last
        if dialog.count() == 0 or not dialog.is_visible():
            page.goto("https://x.com/compose/post", timeout=20000)
            page.wait_for_timeout(2000)
            dialog = page.locator("div[role='dialog']").last

        container = dialog if (dialog.count() > 0 and dialog.is_visible()) else page
        box = container.locator("div[data-testid='tweetTextarea_0'], div[role='textbox']").first
        send_btn = container.locator("button[data-testid='tweetButton']").first

        # Safety guard: abort if URL is a tweet detail page or button says Reply/回复
        if "/status/" in (page.url or ""):
            return None, None, "当前页面仍停留在帖子详情页(/status/)，已中止以防误发到别人帖子下"
        if send_btn.count() > 0:
            btn_txt = (send_btn.inner_text() or "").strip()
            if btn_txt in ("Reply", "回复"):
                return None, None, f"检测到按钮为「{btn_txt}」而非发帖，已中止以防误回复"

        return box, send_btn, ""

    def publish_single_post(self, content: str, topic: str = "", media_paths: list[str] | None = None) -> tuple[bool, str]:
        """Directly publish a single tweet (with optional up to 4 images) right now via CDP."""
        try:
            ws = self._get_cdp_ws()
        except Exception as e:
            return False, f"连接 AdsPower 失败: {e}"

        try:
            with sync_playwright() as p:
                browser = p.chromium.connect_over_cdp(ws)
                ctx = browser.contexts[0]
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                page.bring_to_front()

                box, send_btn, err = self._open_standalone_composer(page)
                if err:
                    return False, err
                if not box or box.count() == 0 or not box.is_visible():
                    return False, "未能定位到独立发帖输入框"

                self._human_click(page, box)
                time.sleep(0.3)
                page.keyboard.press("ControlOrMeta+A")
                time.sleep(0.1)
                page.keyboard.press("Backspace")
                time.sleep(0.2)
                self._human_type(page, content)
                time.sleep(0.6)

                if media_paths:
                    ok_m, msg_m = self._attach_media(page, media_paths)
                    if not ok_m:
                        return False, msg_m

                dialog = page.locator("div[role='dialog']").last
                container = dialog if (dialog.count() > 0 and dialog.is_visible()) else page
                send_btn = container.locator("button[data-testid='tweetButton']").first
                if not send_btn or send_btn.count() == 0 or not send_btn.is_visible() or not send_btn.is_enabled():
                    return False, "发帖按钮未激活或不可点击"
                btn_txt = (send_btn.inner_text() or "").strip()
                if btn_txt in ("Reply", "回复"):
                    return False, f"检测到按钮为「{btn_txt}」，已中止以防误发到别人帖子下"

                self._human_click(page, send_btn)
                page.wait_for_timeout(2500)

                # Log and mark
                tid = f"post_{int(time.time())}"
                db.mark_handled(
                    tweet_id=tid,
                    author="本人(@alqn_Offical)",
                    tweet_text=content[:200],
                    peer_summary="独立原创推文",
                    topic_category=topic or "原创推文",
                    reply_sent=content[:100],
                    status="posted",
                    module_type="poster"
                )
                db.log("SUCCESS", f"[发帖模块] 成功发布新推文: 「{content[:30]}...」")
                return True, "推文发布成功"
        except Exception as e:
            db.log("ERROR", f"[发帖模块] 发布推文异常: {e}")
            return False, str(e)

    def start(self, target_count: int = 10, topic: str = "", min_delay: int = 30, max_delay: int = 60) -> tuple[bool, str]:
        with self._lock:
            self.min_delay = max(5, int(min_delay))
            self.max_delay = max(self.min_delay, int(max_delay))
            self.target_count = max(1, int(target_count))
            if topic is not None and topic.strip():
                self.topic = topic.strip()
                db.set_setting("post_default_topic", self.topic)
            db.set_setting("post_target_count", str(self.target_count))

            if self._thread and self._thread.is_alive():
                if self.state == "PAUSED":
                    self._pause_event.clear()
                    self.state = "RUNNING"
                    db.log("INFO", f"[发帖模块] 任务已更新参数并从暂停恢复：目标 {self.target_count} 篇，呼吸 {self.min_delay}~{self.max_delay}s，方向: {self.topic or '自由发挥'}")
                    return True, "Resumed"
                db.log("INFO", f"[发帖模块] 动态更新发帖参数：目标 {self.target_count} 篇，呼吸 {self.min_delay}~{self.max_delay}s，方向: {self.topic or '自由发挥'}")
                return True, "Updated"

            if self.session_completed >= self.target_count:
                # If there are pending queue items, auto-extend target to cover queue!
                queue_pending = len(db.get_post_queue(status="pending"))
                if queue_pending > 0:
                    self.target_count = self.session_completed + queue_pending
                else:
                    self.target_count = self.session_completed + 10
                db.set_setting("post_target_count", str(self.target_count))

            self._stop_event.clear()
            self._pause_event.clear()
            self.state = "RUNNING"
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()
            db.log("INFO", f"[发帖模块] 自动化发帖引擎启动：目标 {self.target_count} 篇，主题: {self.topic}")
            return True, "Started"

    def pause(self) -> tuple[bool, str]:
        with self._lock:
            if self.state == "RUNNING":
                self._pause_event.set()
                self.state = "PAUSED"
                self.current_post["step"] = "已暂停"
                db.log("WARN", "[发帖模块] 用户暂停了发帖任务")
                return True, "Paused"
            return False, "Not running"

    def stop(self) -> tuple[bool, str]:
        with self._lock:
            if not self._thread or not self._thread.is_alive():
                self.state = "IDLE"
                self.current_post["step"] = "已停止"
                return True, "Already stopped"
            self.state = "STOPPING"
            self.current_post["step"] = "正在安全停止..."
            self._stop_event.set()
            self._pause_event.clear()
            db.log("WARN", "[发帖模块] 收到停止指令...")
            return True, "Stopping"

    def _run_loop(self):
        try:
            ws = self._get_cdp_ws()
        except Exception as e:
            self.state = "ERROR"
            self.current_post["step"] = f"连接 AdsPower 失败: {e}"
            return

        try:
            with sync_playwright() as p:
                browser = p.chromium.connect_over_cdp(ws)
                ctx = browser.contexts[0]
                
                # 获取可用的 X 首页或 X 页面，若无则导航首个页面
                page = None
                for pg in ctx.pages:
                    try:
                        if not pg.is_closed() and "x.com/home" in pg.url:
                            page = pg
                            break
                    except Exception:
                        continue
                if not page:
                    for pg in ctx.pages:
                        try:
                            if not pg.is_closed() and ("x.com" in pg.url or "twitter.com" in pg.url):
                                page = pg
                                break
                        except Exception:
                            continue
                if not page:
                    page = ctx.pages[0] if ctx.pages else ctx.new_page()

                # 如果不是 X 页面，尝试安全跳转
                try:
                    if "x.com" not in page.url and "twitter.com" not in page.url:
                        page.goto("https://x.com/home", timeout=30000)
                        page.wait_for_timeout(2000)
                except Exception as e:
                    db.log("WARN", f"[发帖模块] 页面检测: {e}")

                while self.session_completed < self.target_count and not self._stop_event.is_set():
                    while self._pause_event.is_set() and not self._stop_event.is_set():
                        time.sleep(0.4)
                    if self._stop_event.is_set():
                        break

                    # 1. Check if there's custom content in the post_queue
                    queue_items = db.get_post_queue(status="pending")
                    if queue_items:
                        item = queue_items[0]
                        qid = item["id"]
                        content = item["content"]
                        topic_cat = item["topic"] or "队列指定发帖"
                        media_paths = item.get("media_paths") or []
                    else:
                        # Generate from AI Thinker
                        self.current_post["step"] = f"正在构思主题【{self.topic}】的高互动推文..."
                        topic_cat, content = ContextualThinker.generate_original_post(self.topic)
                        qid = None
                        media_paths = self._pick_auto_media()
                        if not media_paths:
                            from core.media_gen import auto_generate_media
                            media_paths = auto_generate_media(content, topic_cat)

                    self.current_post["topic"] = topic_cat
                    self.current_post["content"] = content
                    self.current_post["step"] = f"正在真人输入发布推文: 「{content[:25]}...」"

                    # 寻找当前存活的 X 首页页面（绝不复用 /status/ 帖子详情页）
                    active_x_page = None
                    for pg in ctx.pages:
                        try:
                            if not pg.is_closed() and "x.com/home" in pg.url:
                                active_x_page = pg
                                break
                            if not pg.is_closed() and "x.com" in pg.url and "/status/" not in pg.url and active_x_page is None:
                                active_x_page = pg
                        except Exception:
                            pass
                    if active_x_page:
                        page = active_x_page

                    box, send_btn, err = self._open_standalone_composer(page)
                    if err:
                        db.log("WARN", f"[发帖模块] {err}")
                        box = None
                    if box and box.count() > 0 and box.is_visible():
                        self._human_click(page, box)
                        time.sleep(0.3)
                        # 清空输入框中已有残留内容（全选删除），防止上一轮草稿残留导致重复追加
                        page.keyboard.press("ControlOrMeta+A")
                        time.sleep(0.1)
                        page.keyboard.press("Backspace")
                        time.sleep(0.2)
                        self._human_type(page, content)
                        time.sleep(0.6)

                        if media_paths:
                            ok_m, msg_m = self._attach_media(page, media_paths)
                            if not ok_m:
                                db.log("WARN", f"[发帖模块] {msg_m}")

                        dialog = page.locator("div[role='dialog']").last
                        container = dialog if (dialog.count() > 0 and dialog.is_visible()) else page
                        send_btn = container.locator("button[data-testid='tweetButton']").first
                        btn_txt = (send_btn.inner_text() or "").strip() if send_btn.count() > 0 else ""
                        if btn_txt in ("Reply", "回复"):
                            db.log("WARN", f"[发帖模块] 检测到按钮为「{btn_txt}」，已中止以防误发到别人帖子下")
                        elif send_btn.count() > 0 and send_btn.is_visible() and send_btn.is_enabled():
                            self._human_click(page, send_btn)
                            page.wait_for_timeout(3000)

                            # 确认发帖弹窗是否已成功关闭或内容已清空；若未关闭按 ESC 退出草稿弹窗
                            close_btn = page.locator("button[data-testid='app-bar-close']").first
                            if close_btn.count() > 0 and close_btn.is_visible():
                                self._human_click(page, close_btn)
                                page.wait_for_timeout(1000)
                                discard_btn = page.locator("button[data-testid='confirmationSheetConfirm']").first
                                if discard_btn.count() > 0 and discard_btn.is_visible():
                                    self._human_click(page, discard_btn)
                                    page.wait_for_timeout(1000)

                            # Wind-control rate limit toast check on posting
                            toast = page.locator("div[data-testid='toast']").first
                            if toast.count() > 0 and toast.is_visible():
                                t_txt = toast.text_content() or ""
                                if any(kw in t_txt.lower() for kw in ["limit", "上限", "稍后", "自动产生", "无法完成"]):
                                    db.log("ERROR", f"[发帖模块] 触发 X 发帖风控保护: {t_txt}，已安全停机！")
                                    self.state = "IDLE"
                                    self.current_post["step"] = f"触发风控停机: {t_txt}"
                                    return

                            if qid:
                                db.mark_post_queue_done(qid)

                            self.session_completed += 1
                            db.set_setting("post_session_completed", str(self.session_completed))
                            tid = f"post_{int(time.time())}"
                            db.mark_handled(
                                tweet_id=tid,
                                author="本人(@alqn_Offical)",
                                tweet_text=content[:200],
                                peer_summary="独立原创发布",
                                topic_category=topic_cat,
                                reply_sent=content[:100],
                                status="posted",
                                module_type="poster"
                            )
                            db.log("SUCCESS", f"[发帖模块] [{self.session_completed}/{self.target_count}] 成功发布: 「{content[:30]}...」")
                            try:
                                from core.notifier import maybe_notify_post
                                maybe_notify_post(self.session_completed, self.target_count, self.topic)
                            except Exception:
                                pass

                            # 判定本轮发帖是否达到目标
                            has_pending_queue = len(db.get_post_queue(status="pending")) > 0
                            
                            # 退出条件：
                            # 1. 达到本次设置的 target_count 目标
                            # 2. 如果之前是队列模式(qid存在)，且待发队列已经被全部清空
                            should_finish = False
                            if self.session_completed >= self.target_count:
                                should_finish = True
                            elif qid is not None and not has_pending_queue:
                                should_finish = True

                            if should_finish and not self._stop_event.is_set():
                                db.log("SUCCESS", f"[发帖模块] 🎉 发帖任务全部完成 (累计发布 {self.session_completed} 篇)！即将自动接力启动时间线回复任务 (1000条, 1-1间隔)...")
                                try:
                                    from core.worker import worker
                                    if worker.state != "RUNNING":
                                        threading.Thread(
                                            target=lambda: worker.start(target_count=1000, min_delay=1, max_delay=1, do_like=True),
                                            daemon=True
                                        ).start()
                                        db.log("INFO", "[接力联动] 时间线抢评任务已无缝自动拉起！(目标 1000 篇，间隔 1-1s)")
                                except Exception as e:
                                    db.log("WARN", f"[接力联动] 启动时间线互动失败: {e}")
                                break

                            # Breathe
                            if self.turbo_mode:
                                wait_sec = 0.5
                            else:
                                wait_sec = random.uniform(self.min_delay, self.max_delay)
                            end_t = time.time() + wait_sec
                            while time.time() < end_t and not self._stop_event.is_set():
                                rem = max(0, int(end_t - time.time()))
                                self.current_post["step"] = f"发帖冷却呼吸中 ({rem}s)..."
                                time.sleep(0.5)
                        else:
                            self.session_skipped += 1
                            time.sleep(3)
                    else:
                        self.session_skipped += 1
                        time.sleep(3)

                db.log("INFO", f"[发帖模块] 本轮发帖任务完成，累计发布 {self.session_completed} 篇")
        except Exception as e:
            db.log("ERROR", f"[发帖模块] 引擎异常: {e}")
            self.state = "ERROR"
            self.current_post["step"] = f"异常: {e}"
            return

        self.state = "IDLE"
        self.current_post["step"] = "就绪（空闲）"

        # 确保发帖全部完成且未被用户手动打断时，自动启动时间线回复任务
        if not self._stop_event.is_set():
            def _trigger_timeline():
                time.sleep(2)
                try:
                    from core.worker import worker
                    db.log("INFO", "[接力联动] 发帖模块已完全退出释放资源，准备启动时间线回复 1000 条...")
                    worker.reset_session()
                    time.sleep(1)
                    ok, msg = worker.start(target_count=1000, min_delay=1, max_delay=1, do_like=True)
                    if ok:
                        db.log("SUCCESS", "[接力联动] 🎉 时间线抢评任务已成功无缝拉起！(目标 1000 篇，极速 1-1 模式)")
                    else:
                        db.log("WARN", f"[接力联动] 启动时间线回复返回: {msg}")
                except Exception as ex:
                    db.log("ERROR", f"[接力联动] 触发时间线回复异常: {ex}")

            threading.Thread(target=_trigger_timeline, daemon=True).start()


post_worker = PostWorker()
