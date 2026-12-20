"""
Optional Windows Toast Notification helper for X-Growth Studio.
Sends non-blocking native Windows toast popups on configurable post/reply milestones and completion.
"""
import html
import subprocess
import sys
import threading

from core.db import db


def get_notification_settings() -> dict:
    enabled = (db.get_setting("win_notify_enabled", "true") or "true").strip().lower() == "true"
    on_complete = (db.get_setting("win_notify_on_complete", "true") or "true").strip().lower() == "true"
    try:
        reply_step = max(0, int(db.get_setting("win_notify_reply_step", "100") or "100"))
    except Exception:
        reply_step = 100
    try:
        post_step = max(0, int(db.get_setting("win_notify_post_step", "20") or "20"))
    except Exception:
        post_step = 20
    return {
        "enabled": enabled,
        "reply_step": reply_step,
        "post_step": post_step,
        "on_complete": on_complete,
    }


def save_notification_settings(enabled: bool, reply_step: int, post_step: int, on_complete: bool) -> dict:
    db.set_setting("win_notify_enabled", "true" if enabled else "false")
    db.set_setting("win_notify_reply_step", str(max(0, int(reply_step))))
    db.set_setting("win_notify_post_step", str(max(0, int(post_step))))
    db.set_setting("win_notify_on_complete", "true" if on_complete else "false")
    return get_notification_settings()


def _dispatch_windows_toast(title: str, body: str) -> None:
    if sys.platform != "win32":
        return
    t_esc = html.escape(str(title or "X-Growth Studio"))
    b_esc = html.escape(str(body or ""))
    ps_script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null; "
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null; "
        "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument; "
        f"$xml.LoadXml('<toast><visual><binding template=\"ToastText02\"><text id=\"1\">{t_esc}</text><text id=\"2\">{b_esc}</text></binding></visual></toast>'); "
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml); "
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show($toast)"
    )
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            creationflags=creationflags,
        )
    except Exception:
        pass


def send_windows_toast(title: str, body: str) -> None:
    threading.Thread(target=_dispatch_windows_toast, args=(title, body), daemon=True).start()


def maybe_notify_post(completed: int, target: int, topic: str = "") -> None:
    cfg = get_notification_settings()
    if not cfg["enabled"]:
        return
    if target > 0 and completed >= target and cfg["on_complete"]:
        suffix = f" · {topic}" if topic else ""
        send_windows_toast("X-Growth Studio · 发帖完成", f"主帖已全部完成 ({completed}/{target}){suffix}")
        return
    step = cfg["post_step"]
    if step > 0 and completed > 0 and completed % step == 0:
        send_windows_toast("X-Growth Studio · 发帖进度", f"主帖已完成 {completed}/{target} 篇")


def maybe_notify_reply(completed: int, target: int) -> None:
    cfg = get_notification_settings()
    if not cfg["enabled"]:
        return
    if target > 0 and completed >= target and cfg["on_complete"]:
        send_windows_toast("X-Growth Studio · 回复完成", f"时间线回复已全部完成 ({completed}/{target})")
        return
    step = cfg["reply_step"]
    if step > 0 and completed > 0 and completed % step == 0:
        send_windows_toast("X-Growth Studio · 回复进度", f"时间线回复已完成 {completed}/{target} 条")


def notify_event(title: str, body: str) -> None:
    cfg = get_notification_settings()
    if cfg["enabled"] and cfg["on_complete"]:
        send_windows_toast(title, body)
