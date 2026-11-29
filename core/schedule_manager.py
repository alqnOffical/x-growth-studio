"""
ScheduleManager: Global Autonomous Task Scheduler & Conflict-Free Coordinator
==============================================================================
Features:
- Solves task contention: only ONE engine interacts with the AdsPower CDP browser at any given time.
- Supported task types:
    * 'post'           : Original tweets publishing (with queue or topic)
    * 'profile_rep'    : Replying to comments under own profile posts
    * 'timeline'       : Timeline "For You" feed engagement
    * 'notif'          : Notifications & mentions responses
- Scheduling triggers:
    * 'interval'       : Runs every N minutes (e.g. interval_mins=60)
    * 'daily_time'     : Runs at specific daily clock time (e.g. "09:30", "14:00", "20:00")
    * 'hourly'         : Runs every hour at minute M (e.g. "15")
- Queue/Pipeline execution:
    * Monitors enabled schedule rules
    * Safely checks running status of all workers; if busy, waits or gracefully yields
    * Logs rich state to runtime logs and database
    * Provides REST API endpoints for full UI configuration
"""
import time
import datetime
import json
import threading

from core.db import db
from core.worker import worker
from core.post_worker import post_worker
from core.notification_worker import notification_worker
from core.profile_worker import profile_worker


class ScheduleManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self.is_running = False
        self.current_running_task = ""
        self.last_check_time = 0

        # Ensure default rich preset schedules exist if table is fresh
        self._seed_default_schedules()

    def _seed_default_schedules(self):
        try:
            items = db.list_schedules()
            if not items:
                db.add_schedule(
                    name="早高峰主帖爆款发布",
                    task_type="post",
                    schedule_type="daily_time",
                    time_config="09:15",
                    params_json=json.dumps({"target_count": 3, "min_delay": 40, "max_delay": 80, "topic": "早起打工人与搞钱日常"})
                )
                db.add_schedule(
                    name="午间主帖评论深度回复",
                    task_type="profile_rep",
                    schedule_type="daily_time",
                    time_config="12:30",
                    params_json=json.dumps({"target_count": 15, "min_delay": 12, "max_delay": 20, "do_like": True})
                )
                db.add_schedule(
                    name="下午茶主帖爆款发布",
                    task_type="post",
                    schedule_type="daily_time",
                    time_config="15:30",
                    params_json=json.dumps({"target_count": 3, "min_delay": 40, "max_delay": 80, "topic": "AI搞钱与自媒体副业"})
                )
                db.add_schedule(
                    name="晚间黄金档主帖评论维护",
                    task_type="profile_rep",
                    schedule_type="daily_time",
                    time_config="20:00",
                    params_json=json.dumps({"target_count": 25, "min_delay": 12, "max_delay": 22, "do_like": True})
                )
                db.add_schedule(
                    name="深夜时间线互动串门",
                    task_type="timeline",
                    schedule_type="daily_time",
                    time_config="22:30",
                    params_json=json.dumps({"target_count": 50, "min_delay": 15, "max_delay": 25, "do_like": True})
                )
                db.add_schedule(
                    name="全天周期性通知艾特巡回",
                    task_type="notif",
                    schedule_type="interval",
                    time_config="120",  # every 120 mins
                    params_json=json.dumps({"target_count": 10, "min_delay": 10, "max_delay": 20, "do_like": True})
                )
                db.log("INFO", "[安排表] 已自动初始化 6 条全天候防冲突智能工作日程")
        except Exception as e:
            pass

    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop_event.clear()
            self.is_running = True
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()
            db.log("INFO", "[安排表] 全局排程调度器已激活，正在后台监控执行规划...")

    def stop(self):
        with self._lock:
            self._stop_event.set()
            self.is_running = False

    def is_any_worker_busy(self) -> tuple[bool, str]:
        """Checks whether any module is currently monopolizing the browser CDP."""
        if worker.state == "RUNNING":
            return True, "时间线互动 (worker)"
        if post_worker.state == "RUNNING":
            return True, "原创发帖 (post_worker)"
        if notification_worker.state == "RUNNING":
            return True, "通知回复 (notification_worker)"
        if profile_worker.state == "RUNNING":
            return True, "主帖评论回复 (profile_worker)"
        return False, "IDLE"

    def execute_task_now(self, task_type: str, params: dict, schedule_id: int | None = None) -> tuple[bool, str]:
        """Safely dispatches a scheduled task ensuring no collision."""
        busy, active_name = self.is_any_worker_busy()
        if busy:
            msg = f"当前有其他任务正在独占浏览器: 【{active_name}】，本次排程顺延等待下轮空闲"
            db.log("WARN", f"[安排表] {msg}")
            if schedule_id:
                db.update_schedule_status(schedule_id, "COLLISION_WAIT")
            return False, msg

        self.current_running_task = task_type
        if schedule_id:
            db.update_schedule_status(schedule_id, "RUNNING", run_at=time.time())

        try:
            if task_type == "post":
                target_count = int(params.get("target_count", 3))
                topic = str(params.get("topic", ""))
                min_delay = int(params.get("min_delay", 35))
                max_delay = int(params.get("max_delay", 70))
                db.log("INFO", f"[安排表] 🚀 准时拉起【自动发帖】：目标 {target_count} 篇，主题: {topic or '自动/队列'}")
                ok, msg = post_worker.start(target_count=target_count, topic=topic, min_delay=min_delay, max_delay=max_delay)
                return ok, msg

            elif task_type == "profile_rep":
                target_count = int(params.get("target_count", 20))
                do_like = bool(params.get("do_like", True))
                min_delay = int(params.get("min_delay", 12))
                max_delay = int(params.get("max_delay", 22))
                db.log("INFO", f"[安排表] 🚀 准时拉起【主帖评论回复】：目标 {target_count} 条，专注本人主帖")
                ok, msg = profile_worker.start(target_count=target_count, do_like=do_like, min_delay=min_delay, max_delay=max_delay)
                return ok, msg

            elif task_type == "timeline":
                target_count = int(params.get("target_count", 50))
                do_like = bool(params.get("do_like", True))
                min_delay = int(params.get("min_delay", 15))
                max_delay = int(params.get("max_delay", 25))
                db.log("INFO", f"[安排表] 🚀 准时拉起【时间线互动】：目标 {target_count} 条")
                ok, msg = worker.start(target_count=target_count, do_like=do_like, min_delay=min_delay, max_delay=max_delay)
                return ok, msg

            elif task_type == "notif":
                target_count = int(params.get("target_count", 15))
                do_like = bool(params.get("do_like", True))
                min_delay = int(params.get("min_delay", 10))
                max_delay = int(params.get("max_delay", 20))
                db.log("INFO", f"[安排表] 🚀 准时拉起【通知艾特回复】：目标 {target_count} 条")
                ok, msg = notification_worker.start(target_count=target_count, do_like=do_like, min_delay=min_delay, max_delay=max_delay)
                return ok, msg

            else:
                return False, f"Unknown task type: {task_type}"

        except Exception as e:
            db.log("ERROR", f"[安排表] 调度执行异常: {e}")
            if schedule_id:
                db.update_schedule_status(schedule_id, f"ERROR: {e}")
            return False, str(e)

    def _should_trigger(self, item: dict, now: datetime.datetime) -> bool:
        if not item.get("is_enabled"):
            return False

        stype = item.get("schedule_type")
        cfg = item.get("time_config", "").strip()
        last_run = float(item.get("last_run_at", 0))

        # Check Daily Time e.g. "09:30"
        if stype == "daily_time":
            cur_hhmm = now.strftime("%H:%M")
            if cur_hhmm == cfg:
                # Trigger only once per minute
                if (time.time() - last_run) > 70:
                    return True

        # Check Interval e.g. "60" (minutes)
        elif stype == "interval":
            try:
                mins = max(1, int(cfg))
                interval_secs = mins * 60
                if (time.time() - last_run) >= interval_secs:
                    return True
            except Exception:
                pass

        # Check Hourly e.g. "15" (at minute 15 every hour)
        elif stype == "hourly":
            try:
                target_m = int(cfg)
                if now.minute == target_m and (time.time() - last_run) > 70:
                    return True
            except Exception:
                pass

        return False

    def _run_loop(self):
        while not self._stop_event.is_set():
            now = datetime.datetime.now()
            try:
                schedules = db.list_schedules()
                for sc in schedules:
                    if self._stop_event.is_set():
                        break
                    if self._should_trigger(sc, now):
                        params = {}
                        try:
                            params = json.loads(sc.get("params_json") or "{}")
                        except Exception:
                            pass
                        db.log("INFO", f"[安排表] ⏰ 触发工作计划: 【{sc.get('name')}】 (模式: {sc.get('task_type')})")
                        self.execute_task_now(sc.get("task_type"), params, schedule_id=sc.get("id"))
                        time.sleep(2)
            except Exception as e:
                pass

            # Sleep 10 seconds before next precision poll
            for _ in range(10):
                if self._stop_event.is_set():
                    break
                time.sleep(1)


schedule_manager = ScheduleManager()
