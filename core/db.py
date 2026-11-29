"""
SQLite Persistence Layer for X-Growth Studio
Stores:
- Multi-provider Encrypted API Keys (DeepSeek, OpenAI, Claude, Qwen, SiliconFlow, Gemini, Custom)
- Master Password for security unlock
- Handled tweets deduplication & deletion
- Runtime logs & deletion
- Application settings
"""
import sqlite3
import time
import threading
from core.config import DB_PATH
from core.security import hash_master_password, verify_master_password, encrypt_secret, decrypt_secret

DEFAULT_MASTER_PASS = "admin123"

class Database:
    def __init__(self):
        self._lock = threading.Lock()
        self._init_db()

    def _get_conn(self):
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS api_providers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    provider_type TEXT NOT NULL,
                    api_base TEXT NOT NULL,
                    model TEXT NOT NULL,
                    encrypted_key TEXT NOT NULL,
                    is_active INTEGER DEFAULT 0,
                    created_at REAL
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS handled_tweets (
                    tweet_id TEXT PRIMARY KEY,
                    author TEXT,
                    tweet_text TEXT,
                    peer_summary TEXT,
                    topic_category TEXT,
                    reply_sent TEXT,
                    status TEXT,
                    created_at REAL,
                    module_type TEXT DEFAULT 'timeline'
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS post_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    topic TEXT DEFAULT '',
                    status TEXT DEFAULT 'pending',
                    created_at REAL,
                    posted_at REAL DEFAULT 0
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS runtime_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    level TEXT,
                    message TEXT,
                    created_at REAL
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS learned_knowledge (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    prompt_context TEXT,
                    generated_reply TEXT NOT NULL,
                    source TEXT DEFAULT 'api',
                    created_at REAL
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS schedules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    task_type TEXT NOT NULL,
                    schedule_type TEXT NOT NULL,
                    time_config TEXT NOT NULL,
                    params_json TEXT NOT NULL,
                    is_enabled INTEGER DEFAULT 1,
                    last_run_at REAL DEFAULT 0,
                    last_status TEXT DEFAULT 'IDLE',
                    created_at REAL
                )
            """)
            conn.commit()

            # Ensure master password exists (default: admin123)
            cur.execute("SELECT value FROM settings WHERE key = 'master_password_hash'")
            if not cur.fetchone():
                cur.execute(
                    "INSERT INTO settings (key, value) VALUES ('master_password_hash', ?)",
                    (hash_master_password(DEFAULT_MASTER_PASS),)
                )
                conn.commit()

            conn.close()

    # --- Master Password ---
    def check_master_password(self, password: str) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT value FROM settings WHERE key = 'master_password_hash'")
            row = cur.fetchone()
            conn.close()
            if not row:
                return password == DEFAULT_MASTER_PASS
            return verify_master_password(password, row["value"])

    def set_master_password(self, old_password: str, new_password: str) -> tuple[bool, str]:
        if not self.check_master_password(old_password):
            return False, "原密码不正确"
        if len(new_password) < 4:
            return False, "新密码长度不能少于4位"
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('master_password_hash', ?)",
                (hash_master_password(new_password),)
            )
            conn.commit()
            conn.close()
            return True, "密码修改成功"

    # --- General Settings ---
    def get_setting(self, key: str, default: str = "") -> str:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
            row = cur.fetchone()
            conn.close()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str):
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
            conn.commit()
            conn.close()

    # --- Multi-Provider API Store ---
    def add_api_provider(self, name: str, provider_type: str, api_base: str, model: str, raw_key: str, master_pwd: str) -> tuple[bool, str]:
        if not self.check_master_password(master_pwd):
            return False, "主密码验证失败，无法加密保存"
        try:
            encrypted_key = encrypt_secret(raw_key.strip(), master_pwd)
        except Exception as e:
            return False, f"加密失败: {e}"

        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            # If this is the first provider, make it active
            cur.execute("SELECT COUNT(*) FROM api_providers")
            count = cur.fetchone()[0]
            is_active = 1 if count == 0 else 0
            cur.execute("""
                INSERT INTO api_providers (name, provider_type, api_base, model, encrypted_key, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (name.strip(), provider_type.strip(), api_base.strip(), model.strip(), encrypted_key, is_active, time.time()))
            conn.commit()
            conn.close()
            return True, "API 提供商添加并加密保存成功"

    def list_api_providers(self) -> list[dict]:
        """Returns safe list of providers without revealing raw key (masked)."""
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT id, name, provider_type, api_base, model, is_active, created_at FROM api_providers ORDER BY id ASC")
            rows = [dict(r) for r in cur.fetchall()]
            conn.close()
            return rows

    def get_decrypted_active_provider(self, master_pwd: str = "") -> dict | None:
        """Decrypts and returns the currently active provider for the thinking engine."""
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT id, name, provider_type, api_base, model, encrypted_key FROM api_providers WHERE is_active = 1 LIMIT 1")
            row = cur.fetchone()
            conn.close()
            if not row:
                return None
            
            pwd_candidates = [p for p in [master_pwd, DEFAULT_MASTER_PASS] if p]
            for pwd in pwd_candidates:
                try:
                    decrypted_key = decrypt_secret(row["encrypted_key"], pwd)
                    if decrypted_key:
                        return {
                            "id": row["id"],
                            "name": row["name"],
                            "provider_type": row["provider_type"],
                            "api_base": row["api_base"],
                            "model": row["model"],
                            "api_key": decrypted_key
                        }
                except Exception:
                    continue
            return None

    def unlock_provider_key(self, provider_id: int, master_pwd: str) -> tuple[bool, str]:
        """Allows user to view raw decrypted key by verifying master password."""
        if not self.check_master_password(master_pwd):
            return False, "主密码验证错误"
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT encrypted_key, name FROM api_providers WHERE id = ?", (provider_id,))
            row = cur.fetchone()
            conn.close()
            if not row:
                return False, "未找到该 API 配置"
            try:
                decrypted = decrypt_secret(row["encrypted_key"], master_pwd)
                return True, decrypted
            except Exception as e:
                return False, f"解密失败: {e}"

    def set_active_provider(self, provider_id: int) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("UPDATE api_providers SET is_active = 0")
            cur.execute("UPDATE api_providers SET is_active = 1 WHERE id = ?", (provider_id,))
            conn.commit()
            conn.close()
            return True

    def delete_api_provider(self, provider_id: int) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("DELETE FROM api_providers WHERE id = ?", (provider_id,))
            # If the deleted was active, activate another if available
            cur.execute("SELECT id FROM api_providers LIMIT 1")
            first = cur.fetchone()
            if first:
                cur.execute("UPDATE api_providers SET is_active = 1 WHERE id = ?", (first["id"],))
            conn.commit()
            conn.close()
            return True

    # --- Handled Tweets Management ---
    def is_handled(self, tweet_id: str) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT 1 FROM handled_tweets WHERE tweet_id = ?", (tweet_id,))
            row = cur.fetchone()
            conn.close()
            return row is not None

    def mark_handled(self, tweet_id: str, author: str = "", tweet_text: str = "",
                     peer_summary: str = "", topic_category: str = "",
                     reply_sent: str = "", status: str = "replied", module_type: str = "timeline"):
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                INSERT OR REPLACE INTO handled_tweets
                (tweet_id, author, tweet_text, peer_summary, topic_category, reply_sent, status, created_at, module_type)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (tweet_id, author, tweet_text, peer_summary, topic_category, reply_sent, status, time.time(), module_type))
            conn.commit()
            conn.close()

    def delete_handled_tweet(self, tweet_id: str) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("DELETE FROM handled_tweets WHERE tweet_id = ?", (tweet_id,))
            conn.commit()
            conn.close()
            return True

    def clear_all_handled_tweets(self, module_type: str | None = None) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            if module_type:
                cur.execute("DELETE FROM handled_tweets WHERE module_type = ?", (module_type,))
            else:
                cur.execute("DELETE FROM handled_tweets")
            conn.commit()
            conn.close()
            return True

    def get_recent_history(self, limit: int = 50, module_type: str | None = None) -> list[dict]:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            if module_type:
                cur.execute("""
                    SELECT tweet_id, author, tweet_text, peer_summary, topic_category, reply_sent, status, created_at, module_type
                    FROM handled_tweets
                    WHERE status IN ('replied', 'posted', 'skipped_after_open', 'processing')
                    AND module_type = ?
                    ORDER BY created_at DESC LIMIT ?
                """, (module_type, limit))
            else:
                cur.execute("""
                    SELECT tweet_id, author, tweet_text, peer_summary, topic_category, reply_sent, status, created_at, module_type
                    FROM handled_tweets
                    WHERE status IN ('replied', 'posted', 'skipped_after_open', 'processing')
                    ORDER BY created_at DESC LIMIT ?
                """, (limit,))
            rows = [dict(r) for r in cur.fetchall()]
            conn.close()
            return rows

    # --- Post Queue Management ---
    def add_to_post_queue(self, content: str, topic: str = "") -> int:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO post_queue (content, topic, status, created_at)
                VALUES (?, ?, 'pending', ?)
            """, (content.strip(), topic.strip(), time.time()))
            qid = cur.lastrowid
            conn.commit()
            conn.close()
            return qid

    def get_post_queue(self, status: str = "pending") -> list[dict]:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            if status:
                cur.execute("SELECT id, content, topic, status, created_at, posted_at FROM post_queue WHERE status = ? ORDER BY id ASC", (status,))
            else:
                cur.execute("SELECT id, content, topic, status, created_at, posted_at FROM post_queue ORDER BY id DESC")
            rows = [dict(r) for r in cur.fetchall()]
            conn.close()
            return rows

    def mark_post_queue_done(self, qid: int):
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("UPDATE post_queue SET status = 'posted', posted_at = ? WHERE id = ?", (time.time(), qid))
            conn.commit()
            conn.close()

    def delete_post_queue_item(self, qid: int) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("DELETE FROM post_queue WHERE id = ?", (qid,))
            conn.commit()
            conn.close()
            return True

    def clear_post_queue(self) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("DELETE FROM post_queue")
            conn.commit()
            conn.close()
            return True

    # --- Runtime Logs Management ---
    def log(self, level: str, message: str):
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO runtime_logs (level, message, created_at) VALUES (?, ?, ?)",
                (level, message, time.time())
            )
            cur.execute("DELETE FROM runtime_logs WHERE id NOT IN (SELECT id FROM runtime_logs ORDER BY id DESC LIMIT 500)")
            conn.commit()
            conn.close()

    def get_recent_logs(self, limit: int = 80) -> list[dict]:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT id, level, message, created_at FROM runtime_logs ORDER BY id DESC LIMIT ?", (limit,))
            rows = [dict(r) for r in cur.fetchall()]
            conn.close()
            return list(reversed(rows))

    def clear_all_logs(self) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("DELETE FROM runtime_logs")
            conn.commit()
            conn.close()
            return True

    def get_stats(self) -> dict:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM handled_tweets")
            total_dedup = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM handled_tweets WHERE status IN ('replied', 'posted')")
            total_replied = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM handled_tweets WHERE module_type = 'poster' AND status = 'posted'")
            total_posted = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM handled_tweets WHERE module_type = 'notifier' AND status = 'replied'")
            total_notified = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM handled_tweets WHERE module_type = 'profile_replier' AND status = 'replied'")
            total_profile_replied = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM handled_tweets WHERE module_type = 'timeline' AND status = 'replied'")
            total_timeline = cur.fetchone()[0]
            conn.close()
            return {
                "total_dedup_ids": total_dedup,
                "total_replied": total_replied,
                "total_posted": total_posted,
                "total_notified": total_notified,
                "total_profile_replied": total_profile_replied,
                "total_timeline": total_timeline
            }

    # --- Self-Learning Knowledge Base (本地模型在 API 工作时自动吸收) ---
    def record_learned_reply(self, category: str, prompt_context: str, reply: str, source: str = "api"):
        """Records an API-generated high-quality reply so the local engine absorbs it dynamically."""
        if not reply or len(reply.strip()) < 2:
            return
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT 1 FROM learned_knowledge WHERE generated_reply = ? LIMIT 1
            """, (reply.strip(),))
            if not cur.fetchone():
                cur.execute("""
                    INSERT INTO learned_knowledge (category, prompt_context, generated_reply, source, created_at)
                    VALUES (?, ?, ?, ?, ?)
                """, (category, prompt_context[:300], reply.strip(), source, time.time()))
                conn.commit()
            conn.close()

    def get_learned_replies(self, limit: int = 100) -> list[dict]:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                SELECT id, category, prompt_context, generated_reply, source, created_at
                FROM learned_knowledge ORDER BY id DESC LIMIT ?
            """, (limit,))
            rows = [dict(r) for r in cur.fetchall()]
            conn.close()
            return rows

    def get_learned_count(self) -> int:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM learned_knowledge")
            cnt = cur.fetchone()[0]
            conn.close()
            return cnt

    # --- Schedule Management (任务工作安排表) ---
    def add_schedule(self, name: str, task_type: str, schedule_type: str, time_config: str, params_json: str) -> int:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO schedules (name, task_type, schedule_type, time_config, params_json, is_enabled, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?)
            """, (name.strip(), task_type.strip(), schedule_type.strip(), time_config.strip(), params_json.strip(), time.time()))
            sid = cur.lastrowid
            conn.commit()
            conn.close()
            return sid

    def list_schedules(self) -> list[dict]:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT id, name, task_type, schedule_type, time_config, params_json, is_enabled, last_run_at, last_status, created_at FROM schedules ORDER BY id ASC")
            rows = [dict(r) for r in cur.fetchall()]
            conn.close()
            return rows

    def toggle_schedule(self, schedule_id: int, is_enabled: bool) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("UPDATE schedules SET is_enabled = ? WHERE id = ?", (1 if is_enabled else 0, schedule_id))
            conn.commit()
            conn.close()
            return True

    def update_schedule_status(self, schedule_id: int, status_str: str, run_at: float | None = None):
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            if run_at:
                cur.execute("UPDATE schedules SET last_status = ?, last_run_at = ? WHERE id = ?", (status_str, run_at, schedule_id))
            else:
                cur.execute("UPDATE schedules SET last_status = ? WHERE id = ?", (status_str, schedule_id))
            conn.commit()
            conn.close()

    def delete_schedule(self, schedule_id: int) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
            conn.commit()
            conn.close()
            return True

db = Database()
