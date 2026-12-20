"""
X-Growth Studio — Unified REST API + Web Server
=============================================================================
Endpoints:
- /assets/*                  : Static image & SVG assets (e.g. x-logo-hd.png)
- GET  /api/status           : Real-time telemetry, radar tweet, metrics, logs, history
- POST /api/start            : Launch background automation
- POST /api/pause            : Pause worker
- POST /api/stop             : Graceful worker stop
- POST /api/open_chrome      : Call local Chrome browser to open UI
- POST /api/shutdown_app     : Fully shutdown server and child threads
- POST /api/test_thinker     : Test current reasoning engine with custom input
- GET  /api/providers        : List stored API providers (masked)
- POST /api/providers/add    : Add new provider (AES-256 encrypted using master password)
- POST /api/providers/active : Set active provider
- POST /api/providers/delete : Delete provider
- POST /api/providers/unlock : Decrypt and reveal raw API key with password
- POST /api/history/delete   : Delete specific tweet history
- POST /api/history/clear    : Clear all tweet history
- POST /api/logs/clear       : Clear all logs
- POST /api/settings/password: Change master password
- POST /api/settings/mode    : Switch think mode ('local' vs 'api')
- POST /api/auth/verify      : Verify master password for frontend gate
"""
import os
import sys
import json
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

if sys.platform == "win32":
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if sys.stderr and hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from core.config import SERVER_HOST, SERVER_PORT, BASE_DIR
from core.db import db
from core.worker import worker
from core.post_worker import post_worker
from core.notification_worker import notification_worker
from core.profile_worker import profile_worker
from core.limitation_detector import limitation_detector
from core.schedule_manager import schedule_manager
from core.thinker import ContextualThinker

UI_INDEX_PATH = os.path.join(BASE_DIR, "ui", "index.html")
UI_CLASSIC_PATH = os.path.join(BASE_DIR, "ui", "classic.html")
SERVER_INSTANCE = None


class StudioRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, payload: dict, status_code: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except Exception:
            return {}

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            cookie_hdr = self.headers.get("Cookie", "")
            use_classic = ("ui=classic" in (parsed.query or "")) or (
                "ui=glass" not in (parsed.query or "") and "xg_ui=classic" in cookie_hdr
            )
            target_path = UI_CLASSIC_PATH if (use_classic and os.path.exists(UI_CLASSIC_PATH)) else UI_INDEX_PATH
            with open(target_path, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return

        if parsed.path.startswith("/assets/"):
            rel_name = os.path.basename(parsed.path)
            asset_path = os.path.join(BASE_DIR, "ui", "assets", rel_name)
            if os.path.exists(asset_path):
                ctype = (
                    "image/png" if rel_name.endswith(".png")
                    else "image/svg+xml" if rel_name.endswith(".svg")
                    else "text/css; charset=utf-8" if rel_name.endswith(".css")
                    else "application/javascript; charset=utf-8" if rel_name.endswith(".js")
                    else "application/octet-stream"
                )
                with open(asset_path, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "public, max-age=3600")
                self.end_headers()
                self.wfile.write(content)
                return

        if parsed.path.startswith("/api/post/media/"):
            rel_name = os.path.basename(parsed.path)
            media_path = os.path.join(BASE_DIR, "media_uploads", rel_name)
            if os.path.isfile(media_path):
                ext = os.path.splitext(rel_name)[1].lower()
                ctype = {
                    ".png": "image/png",
                    ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg",
                    ".webp": "image/webp",
                    ".gif": "image/gif",
                }.get(ext, "application/octet-stream")
                with open(media_path, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "public, max-age=3600")
                self.end_headers()
                self.wfile.write(content)
                return

        if parsed.path == "/api/status":
            self._send_json({
                "status": worker.get_status(),
                "post_status": post_worker.get_status(),
                "notif_status": notification_worker.get_status(),
                "profile_status": profile_worker.get_status(),
                "detector_status": limitation_detector.get_status(),
                "schedules": db.list_schedules(),
                "schedule_manager_running": schedule_manager.is_running,
                "history": db.get_recent_history(limit=50),
                "post_history": db.get_recent_history(limit=50, module_type="poster"),
                "notif_history": db.get_recent_history(limit=50, module_type="notifier"),
                "profile_history": db.get_recent_history(limit=50, module_type="profile_replier"),
                "post_queue": db.get_post_queue(status="pending"),
                "post_auto_media_dir": db.get_setting("post_auto_media_dir", ""),
                "auto_image_mode": db.get_setting("auto_image_mode", "off"),
                "image_api_base": db.get_setting("image_api_base", "https://api.openai.com/v1"),
                "image_api_model": db.get_setting("image_api_model", "dall-e-3"),
                "has_image_api_key": bool((db.get_setting("image_api_key", "") or "").strip()),
                "logs": db.get_recent_logs(limit=80),
                "learned_count": db.get_learned_count(),
                "think_mode": db.get_setting("think_mode", "local"),
                "analysis_meta": json.loads(db.get_setting("last_analysis_meta", "{}") or "{}")
            })
            return

        if parsed.path == "/api/analysis/status":
            meta_raw = db.get_setting("last_analysis_meta", "{}") or "{}"
            try:
                meta = json.loads(meta_raw)
            except Exception:
                meta = {}
            self._send_json({
                "ok": True,
                "analyzed_at": db.get_setting("last_analysis_at", ""),
                "provider": db.get_setting("last_analysis_provider", ""),
                "report": db.get_setting("last_analysis_report", ""),
                "meta": meta,
                "baseline": ContextualThinker.collect_7d_baseline(days=7)
            })
            return

        if parsed.path == "/api/learned":
            from urllib.parse import parse_qs
            qs = parse_qs(parsed.query)
            q = (qs.get("q", [""])[0] or "").strip()
            category = (qs.get("category", [""])[0] or "").strip()
            source = (qs.get("source", [""])[0] or "").strip()
            try:
                page = int(qs.get("page", ["1"])[0])
            except Exception:
                page = 1
            try:
                page_size = int(qs.get("page_size", ["50"])[0])
            except Exception:
                page_size = 50
            data = db.search_learned_replies(q=q, category=category, source=source, page=page, page_size=page_size)
            data["ok"] = True
            self._send_json(data)
            return

        if parsed.path == "/api/providers":
            self._send_json({
                "providers": db.list_api_providers(),
                "think_mode": db.get_setting("think_mode", "local")
            })
            return

        if parsed.path == "/api/settings/notifications":
            from core.notifier import get_notification_settings
            self._send_json({"ok": True, "settings": get_notification_settings()})
            return

        if parsed.path == "/api/settings/system":
            from core.browser_connector import get_connection_settings
            cfg = get_connection_settings()
            cfg["active_server_port"] = SERVER_INSTANCE.server_port if SERVER_INSTANCE else SERVER_PORT
            self._send_json({"ok": True, "settings": cfg})
            return

        # --- Module 5: Growth Lab & Sniper Data ---
        if parsed.path == "/api/growth/data":
            self._send_json({
                "snipers": db.list_snipers(),
                "viral_hooks": db.list_viral_hooks(),
                "personas": db.list_personas(),
                "active_persona": db.get_active_persona(),
                "auto_plugs": db.list_auto_plugs()
            })
            return

        self._send_json({"error": "Not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        body = self._read_json()

        # --- Password & Auth ---
        if parsed.path == "/api/auth/verify":
            pwd = body.get("password", "")
            ok = db.check_master_password(pwd)
            if ok:
                ContextualThinker.set_session_password(pwd)
            self._send_json({"ok": ok, "message": "Verified" if ok else "密码错误"})
            return

        if parsed.path == "/api/settings/password":
            old_pwd = body.get("old_password", "")
            new_pwd = body.get("new_password", "")
            ok, msg = db.set_master_password(old_pwd, new_pwd)
            if ok:
                ContextualThinker.set_session_password(new_pwd)
                db.log("INFO", "主管理密码已修改成功")
            self._send_json({"ok": ok, "message": msg})
            return

        # --- Mode Switch ---
        if parsed.path == "/api/settings/mode":
            mode = body.get("mode", "local")
            db.set_setting("think_mode", mode)
            label = "本地深度思考 (免API)" if mode == "local" else "多提供商 API 驱动"
            db.log("INFO", f"已切换当前思考模式为：{label}")
            self._send_json({"ok": True, "mode": mode, "label": label})
            return

        if parsed.path == "/api/settings/notifications":
            from core.notifier import save_notification_settings
            enabled = bool(body.get("enabled", True))
            on_complete = bool(body.get("on_complete", True))
            try:
                reply_step = int(body.get("reply_step", 100))
            except Exception:
                reply_step = 100
            try:
                post_step = int(body.get("post_step", 20))
            except Exception:
                post_step = 20
            cfg = save_notification_settings(enabled, reply_step, post_step, on_complete)
            self._send_json({"ok": True, "settings": cfg, "message": "Windows 系统通知设置已保存！"})
            return

        if parsed.path == "/api/notifications/test":
            from core.notifier import send_windows_toast
            send_windows_toast("X-Growth Studio · 测试通知", "Windows 系统弹窗通知已开启并工作正常！")
            self._send_json({"ok": True, "message": "已发送 Windows 测试通知"})
            return

        # --- System & Browser Connection Settings ---
        if parsed.path == "/api/settings/system":
            from core.browser_connector import get_connection_settings
            bmode = str(body.get("browser_mode", "adspower")).strip()
            if bmode == "chrome":
                bmode = "direct_cdp"
            if bmode not in ("adspower", "direct_cdp", "bitbrowser"):
                bmode = "adspower"
            db.set_setting("browser_mode", bmode)

            if "adspower_api_base" in body or "adspower_api" in body:
                val = str(body.get("adspower_api_base", body.get("adspower_api", ""))).strip()
                if val:
                    db.set_setting("adspower_api_base", val)
            if "adspower_api_key" in body:
                db.set_setting("adspower_api_key", str(body.get("adspower_api_key", "")).strip())
            if "adspower_profile_id" in body or "adspower_id" in body:
                val = str(body.get("adspower_profile_id", body.get("adspower_id", ""))).strip()
                if val:
                    db.set_setting("adspower_profile_id", val)
            if "bitbrowser_api_base" in body:
                db.set_setting("bitbrowser_api_base", str(body.get("bitbrowser_api_base", "")).strip())
            if "bitbrowser_profile_id" in body:
                db.set_setting("bitbrowser_profile_id", str(body.get("bitbrowser_profile_id", "")).strip())
            if "direct_cdp_url" in body or "chrome_debug_url" in body:
                val = str(body.get("direct_cdp_url", body.get("chrome_debug_url", ""))).strip()
                if val:
                    db.set_setting("direct_cdp_url", val)
            if "direct_cdp_port" in body:
                try:
                    cdp_p = max(1024, min(65535, int(body.get("direct_cdp_port", 9222))))
                    db.set_setting("direct_cdp_port", str(cdp_p))
                    if not str(body.get("direct_cdp_url", "")).strip():
                        db.set_setting("direct_cdp_url", f"http://127.0.0.1:{cdp_p}")
                except Exception:
                    pass

            port_changed = False
            if "server_port" in body:
                try:
                    sp = max(1024, min(65535, int(body.get("server_port", SERVER_PORT))))
                    cur_port = SERVER_INSTANCE.server_port if SERVER_INSTANCE else SERVER_PORT
                    db.set_setting("server_port", str(sp))
                    port_changed = (sp != cur_port)
                except Exception:
                    pass

            mode_label = "直连本地浏览器 (免 AdsPower)" if bmode == "direct_cdp" else "AdsPower 指纹浏览器"
            db.log("INFO", f"已更新系统与浏览器接入设置：当前模式为 [{mode_label}]")
            cfg = get_connection_settings()
            cfg["active_server_port"] = SERVER_INSTANCE.server_port if SERVER_INSTANCE else SERVER_PORT
            msg = "系统设置已保存！服务端口变更将在下次重启生效。" if port_changed else "系统与浏览器接入设置已保存并立即生效！"
            self._send_json({"ok": True, "message": msg, "port_changed": port_changed, "settings": cfg})
            return

        if parsed.path == "/api/browser/test":
            from core.browser_connector import test_browser_connection
            ok, msg = test_browser_connection()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/browser/launch_debug":
            from core.browser_connector import launch_debug_browser, get_connection_settings
            cfg = get_connection_settings()
            port = body.get("port") or cfg.get("direct_cdp_port", 9222)
            try:
                port = max(1024, min(65535, int(port)))
            except Exception:
                port = 9222
            ok, msg = launch_debug_browser(port=port)
            if ok:
                db.set_setting("browser_mode", "direct_cdp")
                db.set_setting("direct_cdp_port", str(port))
                db.set_setting("direct_cdp_url", f"http://127.0.0.1:{port}")
                db.log("SUCCESS", msg)
            self._send_json({"ok": ok, "message": msg})
            return

        # --- Providers CRUD & Unlock ---
        if parsed.path == "/api/providers/add":
            name = body.get("name", "")
            ptype = body.get("provider_type", "custom")
            base = body.get("api_base", "")
            model = body.get("model", "")
            key = body.get("api_key", "")
            pwd = body.get("master_password", "")
            if not name or not base or not key:
                self._send_json({"ok": False, "message": "请填写完整的名称、API Base 和 Key"})
                return
            ok, msg = db.add_api_provider(name, ptype, base, model, key, pwd)
            if ok:
                db.log("SUCCESS", f"成功添加并加密存储 API 提供商: {name} ({ptype})")
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/providers/active":
            pid = int(body.get("provider_id", 0))
            ok = db.set_active_provider(pid)
            db.log("INFO", f"已切换活跃 API 提供商 ID: {pid}")
            self._send_json({"ok": ok})
            return

        if parsed.path == "/api/providers/delete":
            pid = int(body.get("provider_id", 0))
            ok = db.delete_api_provider(pid)
            db.log("WARN", f"已删除 API 提供商 ID: {pid}")
            self._send_json({"ok": ok})
            return

        if parsed.path == "/api/providers/unlock":
            pid = int(body.get("provider_id", 0))
            pwd = body.get("master_password", "")
            ok, msg = db.unlock_provider_key(pid, pwd)
            self._send_json({"ok": ok, "key": msg if ok else "", "message": "" if ok else msg})
            return

        # --- History & Logs Delete ---
        if parsed.path == "/api/history/delete":
            tid = body.get("tweet_id", "")
            ok = db.delete_handled_tweet(tid)
            self._send_json({"ok": ok})
            return

        if parsed.path == "/api/learned/delete":
            try:
                rid = int(body.get("id", 0))
                ok = db.delete_learned_reply(rid) if rid > 0 else False
            except Exception:
                ok = False
            self._send_json({"ok": ok})
            return

        if parsed.path == "/api/history/clear":
            mod = body.get("module_type", None)
            ok = db.clear_all_handled_tweets(module_type=mod)
            label = f"已清空 [{mod}] 模块记录" if mod else "已清空所有已处理推文历史与防重记录"
            db.log("WARN", label)
            self._send_json({"ok": ok})
            return

        if parsed.path == "/api/logs/clear":
            ok = db.clear_all_logs()
            self._send_json({"ok": ok})
            return

        # --- Automation & Controls ---
        if parsed.path == "/api/start":
            ok, msg = worker.start(
                target_count=body.get("target_count", 800),
                do_like=body.get("do_like", True),
                min_delay=body.get("min_delay", 15),
                max_delay=body.get("max_delay", 24)
            )
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/pause":
            ok, msg = worker.pause()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/stop":
            ok, msg = worker.stop()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/session/reset":
            ok, msg = worker.reset_session()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/settings/speed":
            min_delay = body.get("min_delay", 15)
            max_delay = body.get("max_delay", 24)
            ok, msg = worker.set_speed(min_delay, max_delay)
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/settings/turbo":
            enabled = body.get("enabled", False)
            ok, msg = worker.set_turbo(enabled)
            self._send_json({"ok": ok, "turbo": worker.turbo_mode, "message": msg})
            return

        # --- Module 2: Post Worker Endpoints ---
        if parsed.path == "/api/post/start":
            ok, msg = post_worker.start(
                target_count=body.get("target_count", 10),
                topic=body.get("topic", ""),
                min_delay=body.get("min_delay", 30),
                max_delay=body.get("max_delay", 60)
            )
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/post/pause":
            ok, msg = post_worker.pause()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/post/stop":
            ok, msg = post_worker.stop()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/post/reset":
            ok, msg = post_worker.reset_session()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/post/speed":
            min_delay = body.get("min_delay", 30)
            max_delay = body.get("max_delay", 60)
            ok, msg = post_worker.set_speed(min_delay, max_delay)
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/post/turbo":
            enabled = body.get("enabled", False)
            ok, msg = post_worker.set_turbo(enabled)
            self._send_json({"ok": ok, "turbo": post_worker.turbo_mode, "message": msg})
            return

        if parsed.path == "/api/post/upload_media":
            import base64
            import uuid
            filename = os.path.basename(str(body.get("filename", "image.png")))
            ext = os.path.splitext(filename)[1].lower()
            if ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
                self._send_json({"ok": False, "message": "仅支持 png / jpg / jpeg / webp / gif 格式图片"})
                return
            raw_b64 = str(body.get("data_base64", "")).strip()
            if "," in raw_b64 and raw_b64.startswith("data:"):
                raw_b64 = raw_b64.split(",", 1)[1]
            try:
                img_bytes = base64.b64decode(raw_b64)
            except Exception:
                self._send_json({"ok": False, "message": "图片 Base64 解析失败"})
                return
            if not img_bytes or len(img_bytes) > 15 * 1024 * 1024:
                self._send_json({"ok": False, "message": "图片不能为空且单张不超过 15MB"})
                return
            media_dir = os.path.join(BASE_DIR, "media_uploads")
            os.makedirs(media_dir, exist_ok=True)
            saved_name = f"{int(time.time())}_{uuid.uuid4().hex[:8]}{ext}"
            saved_path = os.path.join(media_dir, saved_name)
            with open(saved_path, "wb") as f:
                f.write(img_bytes)
            self._send_json({
                "ok": True,
                "path": saved_path,
                "url": f"/api/post/media/{saved_name}",
                "name": saved_name
            })
            return

        if parsed.path == "/api/post/auto_media":
            folder = str(body.get("folder", "")).strip()
            if folder and not os.path.isdir(folder):
                self._send_json({"ok": False, "message": f"目录不存在: {folder}"})
                return
            db.set_setting("post_auto_media_dir", folder)
            if "auto_image_mode" in body:
                aim = str(body.get("auto_image_mode", "off")).strip()
                if aim not in ("off", "local_card", "api"):
                    aim = "off"
                db.set_setting("auto_image_mode", aim)
            if "image_api_base" in body:
                db.set_setting("image_api_base", str(body.get("image_api_base", "")).strip())
            if "image_api_model" in body:
                db.set_setting("image_api_model", str(body.get("image_api_model", "")).strip())
            if "image_api_key" in body:
                k = str(body.get("image_api_key", "")).strip()
                if k and k != "****":
                    db.set_setting("image_api_key", k)
            db.log("INFO", f"[发帖模块] 配图设置已更新 (模式: {db.get_setting('auto_image_mode', 'off')}, 素材目录: {folder or '未指定'})")
            self._send_json({"ok": True, "folder": folder, "message": "配图设置已保存"})
            return

        if parsed.path == "/api/post/generate_card":
            from core.media_gen import generate_local_card, generate_api_image
            content = str(body.get("content", "")).strip()
            topic = str(body.get("topic", "")).strip()
            mode = str(body.get("mode", "local_card")).strip()
            if not content:
                self._send_json({"ok": False, "message": "请先输入或生成推文正文后再生成配图"})
                return
            try:
                if mode == "api":
                    out_path = generate_api_image(content, topic)
                else:
                    out_path = generate_local_card(content, topic)
                fname = os.path.basename(out_path)
                self._send_json({"ok": True, "path": out_path, "url": f"/api/post/media/{fname}", "name": fname})
            except Exception as e:
                self._send_json({"ok": False, "message": f"生成配图失败: {e}"})
            return

        if parsed.path == "/api/post/publish_now":
            content = body.get("content", "").strip()
            topic = body.get("topic", "").strip()
            media_paths = body.get("media_paths") or []
            if not isinstance(media_paths, list):
                media_paths = []
            if not content and not media_paths:
                self._send_json({"ok": False, "message": "推文内容和配图不能同时为空"})
                return
            ok, msg = post_worker.publish_single_post(content, topic, media_paths=media_paths[:4])
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/post/generate_copy":
            topic = body.get("topic", "")
            cat, copy = ContextualThinker.generate_original_post(topic)
            self._send_json({"ok": True, "topic": cat, "content": copy})
            return

        if parsed.path == "/api/post/queue/add":
            content = body.get("content", "").strip()
            topic = body.get("topic", "").strip()
            media_paths = body.get("media_paths") or []
            if not isinstance(media_paths, list):
                media_paths = []
            if not content and not media_paths:
                self._send_json({"ok": False, "message": "待发内容和配图不能同时为空"})
                return
            qid = db.add_to_post_queue(content, topic, media_paths=media_paths[:4])
            db.log("INFO", f"[发帖模块] 已将推文加入待发队列 #{qid}" + (f" (附带 {min(4, len(media_paths))} 张图)" if media_paths else ""))
            self._send_json({"ok": True, "id": qid, "message": "已加入发帖队列"})
            return

        if parsed.path == "/api/post/queue/delete":
            qid = int(body.get("id", 0))
            ok = db.delete_post_queue_item(qid)
            self._send_json({"ok": ok})
            return

        if parsed.path == "/api/post/queue/clear":
            ok = db.clear_post_queue()
            self._send_json({"ok": ok})
            return

        # --- Module 3: Notification Worker Endpoints ---
        if parsed.path == "/api/notif/start":
            ok, msg = notification_worker.start(
                target_count=body.get("target_count", 50),
                do_like=body.get("do_like", True),
                min_delay=body.get("min_delay", 10),
                max_delay=body.get("max_delay", 20)
            )
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/notif/pause":
            ok, msg = notification_worker.pause()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/notif/stop":
            ok, msg = notification_worker.stop()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/notif/reset":
            ok, msg = notification_worker.reset_session()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/notif/speed":
            min_delay = body.get("min_delay", 10)
            max_delay = body.get("max_delay", 20)
            ok, msg = notification_worker.set_speed(min_delay, max_delay)
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/notif/turbo":
            enabled = body.get("enabled", False)
            ok, msg = notification_worker.set_turbo(enabled)
            self._send_json({"ok": ok, "turbo": notification_worker.turbo_mode, "message": msg})
            return

        if parsed.path == "/api/notif/mode":
            mode = body.get("mode", "inherit")
            ok, msg = notification_worker.set_mode(mode)
            self._send_json({"ok": ok, "mode": mode, "message": msg})
            return

        if parsed.path == "/api/notif/test_reply":
            user = body.get("user", "Alex")
            text = body.get("text", "感谢分享！")
            mode = body.get("mode", None)
            actual_mode = None if (not mode or mode == "inherit") else mode
            cat, reply = ContextualThinker.generate_mention_reply(user, text, override_mode=actual_mode)
            self._send_json({"ok": True, "topic": cat, "reply": reply})
            return

        # --- Module 4: Profile Replies Worker Endpoints ---
        if parsed.path == "/api/profile_rep/start":
            ok, msg = profile_worker.start(
                target_count=body.get("target_count", 30),
                do_like=body.get("do_like", True),
                min_delay=body.get("min_delay", 12),
                max_delay=body.get("max_delay", 22)
            )
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/profile_rep/pause":
            ok, msg = profile_worker.pause()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/profile_rep/stop":
            ok, msg = profile_worker.stop()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/profile_rep/reset":
            ok, msg = profile_worker.reset_session()
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/profile_rep/speed":
            min_delay = body.get("min_delay", 12)
            max_delay = body.get("max_delay", 22)
            ok, msg = profile_worker.set_speed(min_delay, max_delay)
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/profile_rep/turbo":
            enabled = body.get("enabled", False)
            ok, msg = profile_worker.set_turbo(enabled)
            self._send_json({"ok": ok, "turbo": profile_worker.turbo_mode, "message": msg})
            return

        if parsed.path == "/api/profile_rep/mode":
            mode = body.get("mode", "inherit")
            ok, msg = profile_worker.set_mode(mode)
            self._send_json({"ok": ok, "mode": mode, "message": msg})
            return

        # --- Schedule Manager Endpoints ---
        if parsed.path == "/api/schedules/add":
            name = body.get("name", "未命名排程").strip()
            task_type = body.get("task_type", "post")
            schedule_type = body.get("schedule_type", "daily_time")
            time_config = body.get("time_config", "09:00").strip()
            params_json = body.get("params_json", "{}")
            if not isinstance(params_json, str):
                params_json = json.dumps(params_json)
            sid = db.add_schedule(name, task_type, schedule_type, time_config, params_json)
            db.log("INFO", f"[安排表] 已添加工作日程计划 #{sid}: 【{name}】 ({task_type} @ {time_config})")
            self._send_json({"ok": True, "id": sid, "message": "排程已保存"})
            return

        if parsed.path == "/api/schedules/toggle":
            sid = int(body.get("id", 0))
            is_enabled = bool(body.get("is_enabled", True))
            ok = db.toggle_schedule(sid, is_enabled)
            status_text = "开启" if is_enabled else "关闭"
            db.log("INFO", f"[安排表] 已{status_text}排程 #{sid}")
            self._send_json({"ok": ok})
            return

        if parsed.path == "/api/schedules/delete":
            sid = int(body.get("id", 0))
            ok = db.delete_schedule(sid)
            db.log("WARN", f"[安排表] 已删除排程 #{sid}")
            self._send_json({"ok": ok})
            return

        if parsed.path == "/api/schedules/run_now":
            sid = int(body.get("id", 0))
            schedules = db.list_schedules()
            target = next((s for s in schedules if s["id"] == sid), None)
            if not target:
                self._send_json({"ok": False, "message": "未找到指定排程"})
                return
            params = json.loads(target.get("params_json") or "{}")
            ok, msg = schedule_manager.execute_task_now(target.get("task_type"), params, schedule_id=sid)
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/schedules/manager_toggle":
            enabled = bool(body.get("enabled", True))
            if enabled:
                schedule_manager.start()
            else:
                schedule_manager.stop()
            self._send_json({"ok": True, "is_running": schedule_manager.is_running})
            return

        # --- Limitation Detector Endpoints ---
        if parsed.path == "/api/detector/start":
            interval = int(body.get("interval_seconds", 180))
            max_c = int(body.get("max_checks", 5))
            ok, msg = limitation_detector.start(interval_seconds=interval, max_checks=max_c)
            self._send_json({"ok": ok, "message": msg})
            return

        if parsed.path == "/api/detector/stop":
            ok, msg = limitation_detector.stop()
            self._send_json({"ok": ok, "message": msg})
            return

        # --- Module 5: Growth Lab POST Handlers ---
        if parsed.path == "/api/growth/snipers/add":
            handle = body.get("handle", "")
            name = body.get("name", "")
            priority = body.get("priority", "HIGH")
            angle = body.get("angle", "技术解析与犀利共识")
            if not handle:
                self._send_json({"ok": False, "message": "对标账号 Handle 不能为空"})
                return
            sid = db.add_sniper(handle, name, priority, angle)
            db.log("SUCCESS", f"已成功添加 KOL 狙击对标账号: {handle} ({priority})")
            self._send_json({"ok": True, "id": sid, "message": f"成功添加对标监控: {handle}"})
            return

        if parsed.path == "/api/growth/snipers/delete":
            sid = int(body.get("id", 0))
            db.delete_sniper(sid)
            self._send_json({"ok": True})
            return

        if parsed.path == "/api/growth/snipers/toggle":
            sid = int(body.get("id", 0))
            is_active = bool(body.get("is_active", True))
            db.toggle_sniper(sid, is_active)
            self._send_json({"ok": True})
            return

        if parsed.path == "/api/growth/hooks/generate":
            hook_id = int(body.get("hook_id", 0))
            hook_text = body.get("hook_text", "")
            topic = body.get("topic", "")
            if hook_id > 0:
                db.increment_hook_usage(hook_id)
            generated = ContextualThinker.generate_hook_post(hook_text, topic)
            db.log("SUCCESS", f"爆款钩子仿写成功: {topic or '自动选题'} (约 {len(generated)} 字)")
            self._send_json({"ok": True, "content": generated})
            return

        if parsed.path == "/api/growth/personas/active":
            pid = int(body.get("id", 0))
            db.set_active_persona(pid)
            db.log("INFO", f"已切换当前创作人设与语气模型 ID: {pid}")
            self._send_json({"ok": True})
            return

        if parsed.path == "/api/growth/personas/clone":
            sample_texts = body.get("sample_texts", "").strip()
            if not sample_texts:
                self._send_json({"ok": False, "message": "推文样本不能为空"})
                return
            clone_res = ContextualThinker.clone_voice_persona(sample_texts)
            pid = db.add_persona(
                name=clone_res.get("name", "个性化克隆人设"),
                tone_description=clone_res.get("tone_description", "根据样本提炼的专属语气风格"),
                prompt_modifiers=clone_res.get("prompt_modifiers", ""),
                sample_texts=sample_texts[:500]
            )
            db.set_active_persona(pid)
            db.log("SUCCESS", f"成功克隆并激活专属语气人设: {clone_res.get('name')}")
            self._send_json({"ok": True, "persona": clone_res, "id": pid})
            return

        if parsed.path == "/api/growth/plugs/add":
            ttype = body.get("trigger_type", "views")
            thresh = int(body.get("trigger_threshold", 1000))
            ptext = body.get("plug_text", "").strip()
            if not ptext:
                self._send_json({"ok": False, "message": "追评引流内容不能为空"})
                return
            aid = db.add_auto_plug(ttype, thresh, ptext)
            db.log("SUCCESS", f"已添加爆款自动追评漏斗规则: 阈值 {thresh} {ttype}")
            self._send_json({"ok": True, "id": aid})
            return

        if parsed.path == "/api/growth/plugs/delete":
            aid = int(body.get("id", 0))
            db.delete_auto_plug(aid)
            self._send_json({"ok": True})
            return

        # --- Module 6: 500K Track Analysis Mode (API-Driven) ---
        if parsed.path == "/api/analysis/run":
            q_imp = str(body.get("qualified_impressions", "缺失")).strip() or "缺失"
            v_fol = str(body.get("verified_followers", "缺失")).strip() or "缺失"
            hot = str(body.get("hot_topics", "")).strip()
            extra = str(body.get("extra_data", "")).strip()
            try:
                res = ContextualThinker.run_track_analysis(
                    qualified_impressions=q_imp,
                    verified_followers=v_fol,
                    hot_topics=hot,
                    extra_data=extra
                )
                db.set_setting("last_analysis_report", res["report"])
                db.set_setting("last_analysis_meta", json.dumps(res["meta"], ensure_ascii=False))
                db.set_setting("last_analysis_at", res["analyzed_at"])
                db.set_setting("last_analysis_provider", res["provider"])
                rec_track = res["meta"].get("recommended_track") or "待确认"
                db.log("SUCCESS", f"[分析模式] {res['provider']} 分析完成！主推赛道: {rec_track}，产出 {len(res['meta'].get('posts', []))} 条原创帖")
                self._send_json(res)
            except Exception as e:
                db.log("ERROR", f"[分析模式] API 分析失败: {e}")
                self._send_json({"ok": False, "message": str(e)}, 400)
            return

        if parsed.path == "/api/analysis/publish":
            posts = body.get("posts")
            if not isinstance(posts, list) or not posts:
                try:
                    meta = json.loads(db.get_setting("last_analysis_meta", "{}") or "{}")
                    posts = meta.get("posts", [])
                except Exception:
                    posts = []
            if not posts:
                self._send_json({"ok": False, "message": "暂无可用的分析生成推文，请先执行一次 API 赛道分析"}, 400)
                return

            clear_pending = bool(body.get("clear_pending", False))
            start_now = bool(body.get("start_now", True))
            if clear_pending:
                db.clear_post_queue()

            added = 0
            rec_track = str(body.get("topic", "")).strip()
            for item in posts:
                if not isinstance(item, dict):
                    continue
                content = str(item.get("content", "")).strip()
                if not content:
                    continue
                t_label = str(item.get("topic", "") or item.get("format", "") or rec_track or "500K赛道精选").strip()
                db.add_to_post_queue(content=content, topic=t_label)
                added += 1

            if added == 0:
                self._send_json({"ok": False, "message": "有效推文内容为空"}, 400)
                return

            db.log("SUCCESS", f"[分析模式] 已将 {added} 条 API 分析生成推文加入待发队列")
            started = False
            start_msg = "已加入队列"
            if start_now:
                post_worker.set_turbo(True)
                ok, msg = post_worker.start(
                    target_count=added,
                    topic=rec_track or "500K 赛道分析精选",
                    min_delay=int(body.get("min_delay", 20)),
                    max_delay=int(body.get("max_delay", 35))
                )
                started = ok
                start_msg = msg
            self._send_json({"ok": True, "added": added, "started": started, "message": start_msg})
            return

        # --- General Testing & System ---
        if parsed.path == "/api/test_thinker":
            text = body.get("text", "")
            peers = body.get("peers", [])
            mode = body.get("mode", None)
            topic, reply = ContextualThinker.analyze_and_craft(text, peers, override_mode=mode)
            self._send_json({"topic": topic, "reply": reply})
            return

        if parsed.path == "/api/open_chrome":
            url = f"http://{SERVER_HOST}:{SERVER_PORT}"
            chrome_paths = [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")
            ]
            opened = False
            for p in chrome_paths:
                if os.path.exists(p):
                    try:
                        subprocess.Popen([p, url])
                        opened = True
                        break
                    except Exception:
                        pass
            if not opened:
                import webbrowser
                webbrowser.open(url)
            self._send_json({"ok": True, "message": "Chrome launched"})
            return

        if parsed.path == "/api/shutdown_app":
            def _shutdown():
                time.sleep(0.4)
                worker.stop()
                if SERVER_INSTANCE:
                    SERVER_INSTANCE.shutdown()
                os._exit(0)

            threading.Thread(target=_shutdown, daemon=True).start()
            self._send_json({"ok": True, "message": "App is shutting down..."})
            return

        self._send_json({"error": "Not found"}, 404)


def run_app():
    global SERVER_INSTANCE
    env_pwd = os.getenv("MASTER_PASSWORD", "").strip()
    if not env_pwd or env_pwd == "admin123":
        import secrets
        generated_pwd = secrets.token_hex(8)
        init_pwd = env_pwd if env_pwd else generated_pwd
        print("\n" + "=" * 60)
        print("⚠️  [SECURITY WARNING / 安全警告]")
        if not env_pwd:
            print(f" 未检测到 MASTER_PASSWORD，已自动生成一次性临时控制台密钥: {generated_pwd}")
            print(" 请及时在 .env 文件中设置强密钥以实现持久化加密防护！")
        else:
            print(" 检测到当前正在使用默认弱密码 'admin123'！")
            print(" 强烈建议在 .env 文件中修改 MASTER_PASSWORD 为强密码！")
        print("=" * 60 + "\n")
    else:
        init_pwd = env_pwd

    ContextualThinker.set_session_password(init_pwd)
    # Honor custom server_port saved in Settings (SQLite), fallback to config.SERVER_PORT
    listen_port = SERVER_PORT
    try:
        saved_port = db.get_setting("server_port", "").strip()
        if saved_port:
            listen_port = max(1024, min(65535, int(saved_port)))
    except Exception:
        listen_port = SERVER_PORT

    # schedule_manager is disabled by default unless explicitly triggered by user
    db.log("INFO", f"X-Growth Studio 已在端口 {listen_port} 启动 (排程调度器默认保持静默)")
    print(f"============================================================")
    print(f"⚡ X-Growth Studio 已启动: http://{SERVER_HOST}:{listen_port}")
    print(f"============================================================")
    ThreadingHTTPServer.allow_reuse_address = True
    SERVER_INSTANCE = ThreadingHTTPServer((SERVER_HOST, listen_port), StudioRequestHandler)
    try:
        SERVER_INSTANCE.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        worker.stop()
        SERVER_INSTANCE.server_close()


if __name__ == "__main__":
    run_app()
