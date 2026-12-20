"""
SQLite Persistence Layer for X-Growth Studio
Stores:
- Multi-provider Encrypted API Keys (DeepSeek, OpenAI, Claude, Qwen, SiliconFlow, Gemini, Custom)
- Master Password for security unlock
- Handled tweets deduplication & deletion
- Runtime logs & deletion
- Application settings
"""
import json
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
        conn = sqlite3.connect(DB_PATH, timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA busy_timeout = 30000;")
            conn.execute("PRAGMA synchronous = NORMAL;")
        except Exception:
            pass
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
                    media_paths TEXT DEFAULT '[]',
                    status TEXT DEFAULT 'pending',
                    created_at REAL,
                    posted_at REAL DEFAULT 0
                )
            """)
            try:
                cur.execute("ALTER TABLE post_queue ADD COLUMN media_paths TEXT DEFAULT '[]'")
            except Exception:
                pass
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
            cur.execute("""
                CREATE TABLE IF NOT EXISTS target_snipers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    handle TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    priority TEXT DEFAULT 'HIGH',
                    angle TEXT DEFAULT '技术解析与犀利共识',
                    is_active INTEGER DEFAULT 1,
                    last_checked REAL DEFAULT 0,
                    created_at REAL
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS viral_hooks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    hook_template TEXT NOT NULL,
                    example_text TEXT DEFAULT '',
                    usage_count INTEGER DEFAULT 0,
                    created_at REAL
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS voice_personas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    tone_description TEXT NOT NULL,
                    sample_texts TEXT DEFAULT '',
                    prompt_modifiers TEXT NOT NULL,
                    is_active INTEGER DEFAULT 0,
                    created_at REAL
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS auto_plugs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trigger_type TEXT DEFAULT 'views',
                    trigger_threshold INTEGER DEFAULT 1000,
                    plug_text TEXT NOT NULL,
                    is_active INTEGER DEFAULT 1,
                    created_at REAL
                )
            """)
            conn.commit()

            # Seed default viral hooks if empty
            cur.execute("SELECT COUNT(*) as cnt FROM viral_hooks")
            if cur.fetchone()["cnt"] == 0:
                default_hooks = [
                    ("反常识反直觉", "大多数人以为 [X]，但在真实实践中，真相完全相反：", "大多数人以为做产品最难的是代码，但在真实实践中，真相完全相反：最难的是把东西卖给第一个不认识你的人。", 12),
                    ("从0到1复盘", "我是如何在没有 [资源/团队] 的情况下，用 [时间] 做到了 [成果]：", "我是如何在没有外部融资的情况下，用 4 个月打造了月入 $5k 的出海微 SaaS：以下是 7 点避坑指南：", 28),
                    ("神级工具清单", "如果你还在手动 [重复任务]，这 [N] 个工具能帮你省下 80% 的时间：", "如果你还在手动回复推特与排程发帖，这 5 个开源自动化工具能帮你省下 80% 的时间：建议收藏备用：", 45),
                    ("避坑避雷指南", "在过去的 [时间] 里，我踩过最大的 [N] 个坑。如果重新来过，我绝不会碰：", "在独立开发的过去 1 年里，我踩过最大的 4 个坑。如果重新来过，我绝不会碰这些虚假的 vanity metrics：", 19),
                    ("未来趋势洞察", "未来 6-12 个月内，[行业] 将会发生这 3 个不可逆转的巨变：", "未来 6-12 个月内，个人创作者团队将会发生这 3 个不可逆转的巨变：你必须提前布局。", 33),
                    ("效率认知突破", "停止把时间浪费在 [低效做法] 上了。聪明人只专注做好这 [N] 件事：", "停止把时间浪费在每天盲目刷时间线上。顶尖 𝕏 创作者只专注做好这 3 件事：", 52)
                ]
                for cat, hook, ex, u in default_hooks:
                    cur.execute("INSERT INTO viral_hooks (category, hook_template, example_text, usage_count, created_at) VALUES (?, ?, ?, ?, ?)",
                                (cat, hook, ex, u, time.time()))
                conn.commit()

            # Seed default personas if empty
            cur.execute("SELECT COUNT(*) as cnt FROM voice_personas")
            if cur.fetchone()["cnt"] == 0:
                default_personas = [
                    ("极客架构师 (硬核技术)", "行文冷静、直击底层架构细节、客观、逻辑严谨、推崇工程简洁性", "Talk is cheap. Show me the code.", "语气专业客观，偏好工程术语，逻辑严谨，多用数据与架构图支撑观点，不浮夸，零废话。", 1),
                    ("敏锐商业出海者", "实战主义、关注商业闭环与现金流、真诚坦率分享数据、极具行动力", "做真实能赚钱的小生意，不追求虚假的估值。", "语气实战接地气，多谈现金流、获客成本、转化率与真实交付，推崇快速迭代验证。", 0),
                    ("幽默毒舌观察家", "思维敏捷、幽默风趣、反讽科技圈浮夸泡沫、擅长一针见血拆台", "又一个融了 1 亿美金只为了做一个 wrapper 的伟大创业者。", "风格幽默风趣，擅长借题发挥与机智幽默的吐槽，观点犀利但态度友善，极具互动吸引力。", 0),
                    ("温暖成长同路人", "真诚鼓励、同理心强、善于提问引发思考、积极探讨共同进步", "每一步都不算白走，大家都是这么过来的。", "充满同理心与温度，善于倾听和提出富有洞察力的问题，赞美真诚，鼓励交流与共创。", 0)
                ]
                for name, desc, sample, prompt_mod, is_act in default_personas:
                    cur.execute("INSERT INTO voice_personas (name, tone_description, sample_texts, prompt_modifiers, is_active, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                                (name, desc, sample, prompt_mod, is_act, time.time()))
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
    def add_to_post_queue(self, content: str, topic: str = "", media_paths: list[str] | None = None) -> int:
        clean_media = [str(p).strip() for p in (media_paths or []) if str(p).strip()][:4]
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO post_queue (content, topic, media_paths, status, created_at)
                VALUES (?, ?, ?, 'pending', ?)
            """, (content.strip(), topic.strip(), json.dumps(clean_media, ensure_ascii=False), time.time()))
            qid = cur.lastrowid
            conn.commit()
            conn.close()
            return qid

    def get_post_queue(self, status: str = "pending") -> list[dict]:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            if status:
                cur.execute("SELECT id, content, topic, COALESCE(media_paths, '[]') AS media_paths, status, created_at, posted_at FROM post_queue WHERE status = ? ORDER BY id ASC", (status,))
            else:
                cur.execute("SELECT id, content, topic, COALESCE(media_paths, '[]') AS media_paths, status, created_at, posted_at FROM post_queue ORDER BY id DESC")
            rows = []
            for r in cur.fetchall():
                item = dict(r)
                try:
                    item["media_paths"] = json.loads(item.get("media_paths") or "[]")
                    if not isinstance(item["media_paths"], list):
                        item["media_paths"] = []
                except Exception:
                    item["media_paths"] = []
                rows.append(item)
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

    def search_learned_replies(self, q: str = "", category: str = "", source: str = "", page: int = 1, page_size: int = 50) -> dict:
        page = max(1, int(page))
        page_size = max(1, min(100, int(page_size)))
        offset = (page - 1) * page_size
        where = []
        params = []
        if q and q.strip():
            like = f"%{q.strip()}%"
            where.append("(prompt_context LIKE ? OR generated_reply LIKE ? OR category LIKE ?)")
            params.extend([like, like, like])
        if category and category.strip():
            where.append("category = ?")
            params.append(category.strip())
        if source and source.strip():
            where.append("source = ?")
            params.append(source.strip())
        where_sql = (" WHERE " + " AND ".join(where)) if where else ""

        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute(f"SELECT COUNT(*) FROM learned_knowledge{where_sql}", params)
            total = cur.fetchone()[0]
            cur.execute(
                f"""
                SELECT id, category, prompt_context, generated_reply, source, created_at
                FROM learned_knowledge{where_sql}
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                (*params, page_size, offset),
            )
            items = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT category, COUNT(*) AS cnt FROM learned_knowledge GROUP BY category ORDER BY cnt DESC")
            categories = [{"name": r[0] or "未分类", "count": r[1]} for r in cur.fetchall()]
            cur.execute("SELECT source, COUNT(*) AS cnt FROM learned_knowledge GROUP BY source ORDER BY cnt DESC")
            sources = [{"name": r[0] or "unknown", "count": r[1]} for r in cur.fetchall()]
            conn.close()
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "categories": categories,
            "sources": sources,
        }

    def delete_learned_reply(self, row_id: int) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("DELETE FROM learned_knowledge WHERE id = ?", (int(row_id),))
            changed = cur.rowcount > 0
            conn.commit()
            conn.close()
            return changed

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

    # --- Growth Lab: KOL Snipers ---
    def list_snipers(self) -> list[dict]:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT * FROM target_snipers ORDER BY id DESC")
            rows = [dict(r) for r in cur.fetchall()]
            conn.close()
            return rows

    def add_sniper(self, handle: str, name: str, priority: str = "HIGH", angle: str = "技术解析与犀利共识") -> int:
        handle = handle.strip()
        if not handle.startswith("@"):
            handle = "@" + handle
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("""
                INSERT OR REPLACE INTO target_snipers (handle, name, priority, angle, is_active, last_checked, created_at)
                VALUES (?, ?, ?, ?, 1, ?, ?)
            """, (handle, name.strip() or handle, priority.strip(), angle.strip(), time.time(), time.time()))
            sid = cur.lastrowid
            conn.commit()
            conn.close()
            return sid

    def delete_sniper(self, sniper_id: int) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("DELETE FROM target_snipers WHERE id = ?", (sniper_id,))
            conn.commit()
            conn.close()
            return True

    def toggle_sniper(self, sniper_id: int, is_active: bool) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("UPDATE target_snipers SET is_active = ? WHERE id = ?", (1 if is_active else 0, sniper_id))
            conn.commit()
            conn.close()
            return True

    # --- Growth Lab: Viral Hooks ---
    def list_viral_hooks(self, category: str = "") -> list[dict]:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            if category:
                cur.execute("SELECT * FROM viral_hooks WHERE category = ? ORDER BY usage_count DESC, id DESC", (category,))
            else:
                cur.execute("SELECT * FROM viral_hooks ORDER BY usage_count DESC, id DESC")
            rows = [dict(r) for r in cur.fetchall()]
            conn.close()
            return rows

    def add_viral_hook(self, category: str, hook_template: str, example_text: str = "") -> int:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("INSERT INTO viral_hooks (category, hook_template, example_text, usage_count, created_at) VALUES (?, ?, ?, 0, ?)",
                        (category.strip(), hook_template.strip(), example_text.strip(), time.time()))
            hid = cur.lastrowid
            conn.commit()
            conn.close()
            return hid

    def increment_hook_usage(self, hook_id: int):
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("UPDATE viral_hooks SET usage_count = usage_count + 1 WHERE id = ?", (hook_id,))
            conn.commit()
            conn.close()

    # --- Growth Lab: Voice Personas ---
    def list_personas(self) -> list[dict]:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT * FROM voice_personas ORDER BY id ASC")
            rows = [dict(r) for r in cur.fetchall()]
            conn.close()
            return rows

    def set_active_persona(self, persona_id: int) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("UPDATE voice_personas SET is_active = 0")
            cur.execute("UPDATE voice_personas SET is_active = 1 WHERE id = ?", (persona_id,))
            conn.commit()
            conn.close()
            return True

    def get_active_persona(self) -> dict | None:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT * FROM voice_personas WHERE is_active = 1 LIMIT 1")
            row = cur.fetchone()
            conn.close()
            return dict(row) if row else None

    def add_persona(self, name: str, tone_description: str, prompt_modifiers: str, sample_texts: str = "") -> int:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("INSERT INTO voice_personas (name, tone_description, prompt_modifiers, sample_texts, is_active, created_at) VALUES (?, ?, ?, ?, 0, ?)",
                        (name.strip(), tone_description.strip(), prompt_modifiers.strip(), sample_texts.strip(), time.time()))
            pid = cur.lastrowid
            conn.commit()
            conn.close()
            return pid

    # --- Growth Lab: Auto Plugs ---
    def list_auto_plugs(self) -> list[dict]:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("SELECT * FROM auto_plugs ORDER BY id DESC")
            rows = [dict(r) for r in cur.fetchall()]
            conn.close()
            return rows

    def add_auto_plug(self, trigger_type: str, trigger_threshold: int, plug_text: str) -> int:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("INSERT INTO auto_plugs (trigger_type, trigger_threshold, plug_text, is_active, created_at) VALUES (?, ?, ?, 1, ?)",
                        (trigger_type.strip(), int(trigger_threshold), plug_text.strip(), time.time()))
            aid = cur.lastrowid
            conn.commit()
            conn.close()
            return aid

    def delete_auto_plug(self, plug_id: int) -> bool:
        with self._lock:
            conn = self._get_conn()
            cur = conn.cursor()
            cur.execute("DELETE FROM auto_plugs WHERE id = ?", (plug_id,))
            conn.commit()
            conn.close()
            return True

db = Database()
