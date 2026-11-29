"""
launcher.py: High-Fidelity 𝕏 (Twitter) Dark Mode Desktop Controller
Authentic X styling:
- Native Windows 11 Dark Titlebar (DWMWA_USE_IMMERSIVE_DARK_MODE)
- Authentic 𝕏 Vector Logo rendered with smooth geometric polygons
- Rounded Card Panels & Rounded Buttons (Canvas anti-aliased pills with radius 9999px)
- Exact X Color Palette:
    * Background: #000000 (Pure Black)
    * Panel Surface: #16181c
    * Panel Hover/Sub: #202327
    * Borders: #2f3336
    * Accent Blue: #1d9bf0 (Hover: #1a8cd8)
    * Accent Red: #f4212e (Hover: #d31027)
    * Accent Green: #00ba7c
    * Text Primary: #e7e9ea
    * Text Secondary: #71767b
- Fonts: "Segoe UI", "Segoe UI Variable Text", "Helvetica Neue", "Arial"
- Full control features:
    * Start / Stop / Restart backend app.py server
    * Copy address with feedback
    * Open in Google Chrome
    * Open Antigravity Workspace
    * Real-time metrics polling (Port ping, status badge, replies, mode)
"""

import sys
import os
import subprocess
import threading
import time
import json
import urllib.request
import ctypes
import tkinter as tk
from tkinter import messagebox

SERVER_HOST = "127.0.0.1"
SERVER_PORT = int(os.getenv("PORT", "8899"))
SERVER_URL = f"http://{SERVER_HOST}:{SERVER_PORT}"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# When frozen by PyInstaller, sys.executable points to X-Growth-Launcher.exe, NOT python.exe!
# We find system python or pythonw to launch app.py:
def _find_python_exe():
    import shutil
    for py in ["pythonw", "python", "python3"]:
        path = shutil.which(py)
        if path:
            return path
    return sys.executable

PYTHON_EXE = _find_python_exe()
# In frozen mode, app.py is in the parent directory of launcher or alongside it
APP_PY = os.path.join(BASE_DIR, "app.py")
if not os.path.exists(APP_PY):
    # If compiled into X-Growth-Launcher subdirectory
    parent_app = os.path.abspath(os.path.join(BASE_DIR, "..", "app.py"))
    if os.path.exists(parent_app):
        APP_PY = parent_app
        BASE_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))

ANTIGRAVITY_EXE = os.path.expandvars(r"%LOCALAPPDATA%\Programs\antigravity\Antigravity.exe")
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

# Palette constants
COLOR_BG = "#000000"
COLOR_CARD = "#16181c"
COLOR_CARD_HOVER = "#1c1f23"
COLOR_BORDER = "#2f3336"
COLOR_TEXT_MAIN = "#e7e9ea"
COLOR_TEXT_MUTED = "#71767b"
COLOR_BLUE = "#1d9bf0"
COLOR_BLUE_HOVER = "#1a8cd8"
COLOR_RED = "#f4212e"
COLOR_RED_HOVER = "#d31027"
COLOR_GREEN = "#00ba7c"
COLOR_YELLOW = "#f59e0b"
FONT_FAMILY = "Segoe UI"


def set_dark_titlebar(window: tk.Tk):
    """Enforce native Windows 11 / 10 immersive dark mode on title bar."""
    if sys.platform != "win32":
        return
    try:
        window.update()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        value = ctypes.c_int(2)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(value), ctypes.sizeof(value)
        )
    except Exception:
        pass


class XLogoCanvas(tk.Canvas):
    """
    Authentic official 𝕏 app badge:
    Draws a dark-surfaced rounded rectangle badge with subtle hairline border,
    and the crisp mathematical 𝕏 glyph centered with precise proportions.
    """
    def __init__(self, parent, size=48, fg="#ffffff", bg=COLOR_BG):
        super().__init__(parent, width=size, height=size, bg=bg, bd=0, highlightthickness=0)
        self.size = size
        self.fg = fg
        self._draw_logo()

    def _draw_logo(self):
        s = self.size
        # 1. Outer rounded container box (Official X App icon look)
        r = int(s * 0.26)
        pad = 2
        w, h = s - pad, s - pad
        points = [
            pad + r, pad,
            w - r, pad,
            w, pad,
            w, pad + r,
            w, h - r,
            w, h,
            w - r, h,
            pad + r, h,
            pad, h,
            pad, h - r,
            pad, pad + r,
            pad, pad
        ]
        self.create_polygon(points, smooth=True, fill="#16181c", outline="#2f3336", width=1)

        # 2. Official 𝕏 glyph centered within the badge
        glyph_pad = s * 0.22
        avail = s * 0.56
        def t(x, y):
            return (glyph_pad + (x / 24.0) * avail, glyph_pad + (y / 24.0) * avail)

        # Official X polygon 1 (Thin diagonal line with top-left & bottom-right slants)
        p1 = [t(18.244, 2.25), t(21.552, 2.25), t(4.07, 21.75), t(0.76, 21.75)]
        # Official X polygon 2 (Thick cross bar)
        p2 = [t(3.5, 2.25), t(8.5, 2.25), t(20.5, 21.75), t(15.5, 21.75)]

        self.create_polygon(p1, fill=self.fg, smooth=False)
        self.create_polygon(p2, fill=self.fg, smooth=False)


class RoundedCard(tk.Canvas):
    """A rounded rectangular card container mimicking modern X cards."""
    def __init__(self, parent, width=460, height=80, radius=16, bg=COLOR_BG, fill=COLOR_CARD, border=COLOR_BORDER):
        super().__init__(parent, width=width, height=height, bg=bg, bd=0, highlightthickness=0)
        self.radius = radius
        self.fill = fill
        self.border = border
        self.w = width
        self.h = height
        self._shape = None
        self.draw()

    def draw(self):
        self.delete("all")
        r = self.radius
        w, h = self.w, self.h
        points = [
            r, 1,
            w - r, 1,
            w - 1, 1,
            w - 1, r,
            w - 1, h - r,
            w - 1, h - 1,
            w - r, h - 1,
            r, h - 1,
            1, h - 1,
            1, h - r,
            1, r,
            1, 1
        ]
        self._shape = self.create_polygon(
            points,
            smooth=True,
            fill=self.fill,
            outline=self.border,
            width=1
        )


class PillButton(tk.Canvas):
    """Full pill-shaped modern button (border-radius: 9999px) with hover states."""
    def __init__(self, parent, text, command=None, width=140, height=40,
                 bg_color=COLOR_BLUE, hover_color=COLOR_BLUE_HOVER, fg_color="#ffffff",
                 font_size=10, font_weight="bold", parent_bg=COLOR_BG):
        super().__init__(parent, width=width, height=height, bg=parent_bg, bd=0, highlightthickness=0, cursor="hand2")
        self.text = text
        self.command = command
        self.w = width
        self.h = height
        self.bg_color = bg_color
        self.hover_color = hover_color
        self.fg_color = fg_color
        self.font = (FONT_FAMILY, font_size, font_weight)
        self.parent_bg = parent_bg
        self.is_hovered = False

        self._draw_pill(self.bg_color)

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def _draw_pill(self, fill_color):
        self.delete("all")
        r = self.h // 2
        w, h = self.w, self.h
        # Draw smooth pill capsule
        points = [
            r, 1,
            w - r, 1,
            w - 1, 1,
            w - 1, r,
            w - 1, h - r,
            w - 1, h - 1,
            w - r, h - 1,
            r, h - 1,
            1, h - 1,
            1, h - r,
            1, r,
            1, 1
        ]
        self.create_polygon(points, smooth=True, fill=fill_color, outline="", width=0)
        self.create_text(w // 2, h // 2, text=self.text, fill=self.fg_color, font=self.font)

    def _on_enter(self, event):
        self.is_hovered = True
        self._draw_pill(self.hover_color)

    def _on_leave(self, event):
        self.is_hovered = False
        self._draw_pill(self.bg_color)

    def _on_click(self, event):
        if self.command:
            self.command()

    def set_text(self, text, bg_color=None, hover_color=None):
        self.text = text
        if bg_color:
            self.bg_color = bg_color
        if hover_color:
            self.hover_color = hover_color
        current_fill = self.hover_color if self.is_hovered else self.bg_color
        self._draw_pill(current_fill)


class XGrowthLauncher:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("𝕏-Growth Studio")
        self.root.geometry("540x670")
        self.root.minsize(520, 640)
        self.root.configure(bg=COLOR_BG)

        # Force Windows 11 immersive dark title bar
        set_dark_titlebar(self.root)

        # Set official X window icon
        icon_path = os.path.join(BASE_DIR, "app_icon.ico")
        if os.path.exists(icon_path):
            try:
                self.root.iconbitmap(icon_path)
            except Exception:
                pass

        self.server_process = None
        self._monitoring = True

        self._build_ui()

        # Telemetry loop in background thread
        self.monitor_thread = threading.Thread(target=self._telemetry_loop, daemon=True)
        self.monitor_thread.start()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        container = tk.Frame(self.root, bg=COLOR_BG, padx=28, pady=24)
        container.pack(fill=tk.BOTH, expand=True)

        # -------------------------------------------------------------
        # Header: Authentic 𝕏 Brand Row
        # -------------------------------------------------------------
        header = tk.Frame(container, bg=COLOR_BG)
        header.pack(fill=tk.X, pady=(0, 20))

        # Vector X Logo with rounded app badge sleeve
        logo = XLogoCanvas(header, size=46, fg="#ffffff", bg=COLOR_BG)
        logo.pack(side=tk.LEFT, padx=(0, 14))

        title_box = tk.Frame(header, bg=COLOR_BG)
        title_box.pack(side=tk.LEFT)

        lbl_app = tk.Label(
            title_box, text="X-Growth Studio",
            font=(FONT_FAMILY, 17, "bold"), fg=COLOR_TEXT_MAIN, bg=COLOR_BG
        )
        lbl_app.pack(anchor="w")

        lbl_tag = tk.Label(
            title_box, text="全域高情商抢评 · 极速模式 · 独立发帖与互动",
            font=(FONT_FAMILY, 9), fg=COLOR_TEXT_MUTED, bg=COLOR_BG
        )
        lbl_tag.pack(anchor="w", pady=(1, 0))

        # Status Pill Badge on the right
        self.status_badge = tk.Label(
            header, text="● 检查中",
            font=(FONT_FAMILY, 9, "bold"),
            fg=COLOR_YELLOW, bg="#201a08",
            padx=12, pady=5, relief="flat", bd=0
        )
        self.status_badge.pack(side=tk.RIGHT, pady=6)

        # -------------------------------------------------------------
        # Address & Copy Card
        # -------------------------------------------------------------
        addr_card = tk.Frame(container, bg=COLOR_CARD, padx=16, pady=12, highlightbackground=COLOR_BORDER, highlightthickness=1)
        addr_card.pack(fill=tk.X, pady=(0, 16))

        tk.Label(
            addr_card, text=f"服务监听地址 (本地端口 {SERVER_PORT})",
            font=(FONT_FAMILY, 9, "bold"), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD
        ).pack(anchor="w")

        addr_row = tk.Frame(addr_card, bg=COLOR_CARD)
        addr_row.pack(fill=tk.X, pady=(8, 2))

        self.url_box = tk.Entry(
            addr_row, font=("Consolas", 11, "bold"), fg=COLOR_BLUE, bg="#0d0e10",
            insertbackground="#ffffff", relief="flat", bd=0, highlightbackground=COLOR_BORDER, highlightthickness=1
        )
        self.url_box.insert(0, SERVER_URL)
        self.url_box.configure(state="readonly")
        self.url_box.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=7, padx=(0, 10))

        self.btn_copy = PillButton(
            addr_row, text="📋 复制地址", command=self.copy_url,
            width=110, height=36, bg_color="#272c30", hover_color="#3a4046",
            fg_color="#ffffff", font_size=9, parent_bg=COLOR_CARD
        )
        self.btn_copy.pack(side=tk.RIGHT)

        # -------------------------------------------------------------
        # 2x2 Telemetry Cards Grid
        # -------------------------------------------------------------
        grid = tk.Frame(container, bg=COLOR_BG)
        grid.pack(fill=tk.X, pady=(0, 18))

        # Card 1: Server Engine State
        c1 = tk.Frame(grid, bg=COLOR_CARD, padx=14, pady=12, highlightbackground=COLOR_BORDER, highlightthickness=1)
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 8))
        tk.Label(c1, text="后端引擎状态", font=(FONT_FAMILY, 8, "bold"), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.val_server = tk.Label(c1, text="探测中...", font=(FONT_FAMILY, 13, "bold"), fg=COLOR_TEXT_MAIN, bg=COLOR_CARD)
        self.val_server.pack(anchor="w", pady=(3, 0))

        # Card 2: Total Replies
        c2 = tk.Frame(grid, bg=COLOR_CARD, padx=14, pady=12, highlightbackground=COLOR_BORDER, highlightthickness=1)
        c2.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 8))
        tk.Label(c2, text="已回复推文累计", font=(FONT_FAMILY, 8, "bold"), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.val_replied = tk.Label(c2, text="0", font=(FONT_FAMILY, 14, "bold"), fg=COLOR_GREEN, bg=COLOR_CARD)
        self.val_replied.pack(anchor="w", pady=(3, 0))

        # Card 3: Post & Notif Count
        c3 = tk.Frame(grid, bg=COLOR_CARD, padx=14, pady=12, highlightbackground=COLOR_BORDER, highlightthickness=1)
        c3.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(8, 0))
        tk.Label(c3, text="独立原创 / 粉丝互动", font=(FONT_FAMILY, 8, "bold"), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.val_posts = tk.Label(c3, text="0 / 0", font=(FONT_FAMILY, 13, "bold"), fg=COLOR_BLUE, bg=COLOR_CARD)
        self.val_posts.pack(anchor="w", pady=(3, 0))

        # Card 4: Current Think Mode
        c4 = tk.Frame(grid, bg=COLOR_CARD, padx=14, pady=12, highlightbackground=COLOR_BORDER, highlightthickness=1)
        c4.grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=(8, 0))
        tk.Label(c4, text="当前思考引擎", font=(FONT_FAMILY, 8, "bold"), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.val_mode = tk.Label(c4, text="本地思考", font=(FONT_FAMILY, 13, "bold"), fg=COLOR_YELLOW, bg=COLOR_CARD)
        self.val_mode.pack(anchor="w", pady=(3, 0))

        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        # -------------------------------------------------------------
        # Action Buttons (Full X Pill Styling)
        # -------------------------------------------------------------
        actions = tk.Frame(container, bg=COLOR_BG)
        actions.pack(fill=tk.X, pady=(0, 14))

        # Primary Toggle Pill (Start / Stop Server)
        self.btn_toggle = PillButton(
            actions, text="▶ 启动后台服务", command=self.toggle_server,
            width=484, height=44, bg_color=COLOR_BLUE, hover_color=COLOR_BLUE_HOVER,
            fg_color="#ffffff", font_size=11, parent_bg=COLOR_BG
        )
        self.btn_toggle.pack(fill=tk.X, pady=(0, 10))

        # Secondary Pill Row
        sub_actions = tk.Frame(actions, bg=COLOR_BG)
        sub_actions.pack(fill=tk.X)

        self.btn_chrome = PillButton(
            sub_actions, text="🌐 使用 Chrome 打开", command=self.open_chrome,
            width=236, height=40, bg_color="#202327", hover_color="#2f3336",
            fg_color="#ffffff", font_size=10, parent_bg=COLOR_BG
        )
        self.btn_chrome.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        self.btn_anti = PillButton(
            sub_actions, text="🚀 打开 Antigravity", command=self.open_antigravity,
            width=236, height=40, bg_color="#202327", hover_color="#2f3336",
            fg_color="#ffffff", font_size=10, parent_bg=COLOR_BG
        )
        self.btn_anti.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(6, 0))

        # -------------------------------------------------------------
        # Live Event Console Box
        # -------------------------------------------------------------
        log_header = tk.Frame(container, bg=COLOR_BG)
        log_header.pack(fill=tk.X, pady=(10, 4))
        tk.Label(
            log_header, text="🖥️ 控制中心事件终端",
            font=(FONT_FAMILY, 9, "bold"), fg=COLOR_TEXT_MUTED, bg=COLOR_BG
        ).pack(side=tk.LEFT)

        self.console = tk.Text(
            container, bg="#0d0e10", fg="#b0b6be", font=("Consolas", 9), relief="flat", bd=0,
            highlightbackground=COLOR_BORDER, highlightthickness=1, height=6, wrap="word"
        )
        self.console.pack(fill=tk.BOTH, expand=True)

        self.log("𝕏 控制中心初始化就绪，正在探测服务...")

    def log(self, text: str):
        t_str = time.strftime("%H:%M:%S")
        self.console.insert(tk.END, f"[{t_str}] {text}\n")
        self.console.see(tk.END)

    def copy_url(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(SERVER_URL)
        self.btn_copy.set_text("✔ 已复制！", bg_color=COLOR_GREEN, hover_color="#009663")
        self.root.after(1600, lambda: self.btn_copy.set_text("📋 复制地址", bg_color="#272c30", hover_color="#3a4046"))
        self.log(f"已复制本地服务地址: {SERVER_URL}")

    def is_server_running(self) -> bool:
        try:
            req = urllib.request.Request(f"{SERVER_URL}/api/status")
            with urllib.request.urlopen(req, timeout=1.4) as resp:
                return resp.status == 200
        except Exception:
            return False

    def toggle_server(self):
        if self.is_server_running():
            self.log("正在停止后台服务进程...")
            threading.Thread(target=self._stop_server_backend, daemon=True).start()
        else:
            self.log("正在启动后台 app.py 引擎服务...")
            threading.Thread(target=self._start_server_backend, daemon=True).start()

    def _start_server_backend(self):
        try:
            # Force clean up any dead/zombie process holding target port
            if sys.platform == "win32":
                subprocess.run(
                    f'powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-NetTCPConnection -LocalPort {SERVER_PORT} -ErrorAction SilentlyContinue | Where-Object {{ $_.OwningProcess -gt 0 }} | ForEach-Object {{ Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }}"',
                    shell=True, capture_output=True
                )
            cmd = [PYTHON_EXE, APP_PY]
            flags = 0
            if sys.platform == "win32":
                flags = subprocess.CREATE_NO_WINDOW
            self.server_process = subprocess.Popen(
                cmd, cwd=BASE_DIR, creationflags=flags
            )
            for _ in range(6):
                time.sleep(0.8)
                if self.is_server_running():
                    self.log(f"✔ 后台服务已成功启动并在端口 {SERVER_PORT} 就绪！")
                    return
            self.log("⚠ 服务启动指令已发送，等待端口完全响应...")
        except Exception as e:
            self.log(f"✖ 启动服务失败: {e}")

    def _stop_server_backend(self):
        try:
            # Gracefully call shutdown endpoint first
            try:
                req = urllib.request.Request(f"{SERVER_URL}/api/shutdown_app", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
                urllib.request.urlopen(req, timeout=1.2)
            except Exception:
                pass
            if sys.platform == "win32":
                subprocess.run(
                    f'powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-NetTCPConnection -LocalPort {SERVER_PORT} -ErrorAction SilentlyContinue | Where-Object {{ $_.OwningProcess -gt 0 }} | ForEach-Object {{ Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }}; Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like \'*x-growth-studio*app.py*\' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}"',
                    shell=True, capture_output=True
                )
            if self.server_process:
                try:
                    self.server_process.kill()
                except Exception:
                    pass
                self.server_process = None
            time.sleep(0.8)
            self.log("✔ 后台服务已完全停止释放")
        except Exception as e:
            self.log(f"停止服务异常: {e}")

    def open_chrome(self):
        try:
            if os.path.exists(CHROME_PATH):
                subprocess.Popen([CHROME_PATH, SERVER_URL])
                self.log(f"已使用 Google Chrome 打开: {SERVER_URL}")
            else:
                import webbrowser
                webbrowser.open(SERVER_URL)
                self.log(f"已通过默认浏览器打开: {SERVER_URL}")
        except Exception as e:
            self.log(f"打开浏览器失败: {e}")

    def open_antigravity(self):
        try:
            if os.path.exists(ANTIGRAVITY_EXE):
                subprocess.Popen([ANTIGRAVITY_EXE, BASE_DIR])
                self.log(f"已启动 Antigravity IDE: {BASE_DIR}")
            else:
                subprocess.Popen(["antigravity", BASE_DIR], shell=True)
                self.log(f"已发送指令打开 Antigravity: {BASE_DIR}")
        except Exception as e:
            self.log(f"打开 Antigravity 异常: {e}")

    def _telemetry_loop(self):
        while self._monitoring:
            try:
                req = urllib.request.Request(f"{SERVER_URL}/api/status")
                with urllib.request.urlopen(req, timeout=1.8) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    self.root.after(0, self._update_ui_alive, data)
            except Exception:
                self.root.after(0, self._update_ui_dead)
            time.sleep(1.8)

    def _update_ui_alive(self, data: dict):
        self.status_badge.config(text="● 服务运行中", fg=COLOR_GREEN, bg="#052619")
        self.btn_toggle.set_text("⏹ 停止后台服务", bg_color=COLOR_RED, hover_color=COLOR_RED_HOVER)

        st = data.get("status", {})
        pst = data.get("post_status", {})
        nst = data.get("notif_status", {})
        db_stats = st.get("db_stats", {})

        worker_st = st.get("state", "IDLE")
        self.val_server.config(text=f"在线 ({worker_st})", fg=COLOR_GREEN)

        replied_count = db_stats.get("total_replied", 0)
        self.val_replied.config(text=str(replied_count))

        posted_cnt = db_stats.get("total_posted", 0)
        notif_cnt = db_stats.get("total_notified", 0)
        self.val_posts.config(text=f"{posted_cnt} 发布 / {notif_cnt} 互动")

        mode = data.get("think_mode", "local")
        mode_text = "⚡ API 驱动" if mode == "api" else "🧠 本地思考"
        self.val_mode.config(text=mode_text, fg=COLOR_BLUE if mode == "api" else COLOR_GREEN)

    def _update_ui_dead(self):
        self.status_badge.config(text="● 服务已离线", fg=COLOR_TEXT_MUTED, bg=COLOR_CARD)
        self.btn_toggle.set_text("▶ 启动后台服务", bg_color=COLOR_BLUE, hover_color=COLOR_BLUE_HOVER)
        self.val_server.config(text="已停止", fg=COLOR_TEXT_MUTED)
        self.val_replied.config(text="--")
        self.val_posts.config(text="-- / --")
        self.val_mode.config(text="未连接", fg=COLOR_TEXT_MUTED)

    def _on_close(self):
        self._monitoring = False
        self.root.destroy()


def main():
    root = tk.Tk()
    app = XGrowthLauncher(root)
    root.mainloop()


if __name__ == "__main__":
    main()
