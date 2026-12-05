"""
launcher.py: X-Growth Studio Desktop Controller (Zero-Dependency Standalone + Source)
- Windows High-DPI Aware & Adaptive Screen Resolution
- Native Windows 11/10 Dark Titlebar
- In-process Server Engine (no external python.exe required)
- Full System Settings synced with Web UI (Server Port, Direct Chrome CDP vs AdsPower, Think Mode)
"""

import sys
import os
import threading
import time
import json
import urllib.request
import ctypes
import tkinter as tk

# Enable Per-Monitor High-DPI awareness on Windows before creating Tk root
if sys.platform == "win32":
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("xgrowth.studio.desktop.150")
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

import app as studio_app
from core.config import SERVER_HOST, SERVER_PORT, RESOURCE_DIR
from core.db import db
from core.browser_connector import get_connection_settings, launch_debug_browser as _launch_debug_browser, test_browser_connection

try:
    _saved_port = db.get_setting("server_port", "").strip()
    if _saved_port:
        SERVER_PORT = max(1024, min(65535, int(_saved_port)))
except Exception:
    pass

SERVER_URL = f"http://{SERVER_HOST}:{SERVER_PORT}"

# Palette constants (Pure Black OLED + X Blue)
COLOR_BG = "#000000"
COLOR_CARD = "#16181c"
COLOR_CARD_SUB = "#0d0e10"
COLOR_BORDER = "#2f3336"
COLOR_TEXT_MAIN = "#e7e9ea"
COLOR_TEXT_MUTED = "#71767b"
COLOR_BLUE = "#1d9bf0"
COLOR_BLUE_HOVER = "#1a8cd8"
COLOR_RED = "#f4212e"
COLOR_RED_HOVER = "#d31027"
COLOR_GREEN = "#00ba7c"
COLOR_YELLOW = "#f59e0b"
FONT_FAMILY = "Microsoft YaHei UI"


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
    """Geometric X app badge."""
    def __init__(self, parent, size=44, fg="#ffffff", bg=COLOR_BG):
        super().__init__(parent, width=size, height=size, bg=bg, bd=0, highlightthickness=0)
        self.size = size
        self.fg = fg
        self._draw_logo()

    def _draw_logo(self):
        s = self.size
        r = int(s * 0.25)
        pad = 2
        w, h = s - pad, s - pad
        points = [
            pad + r, pad, w - r, pad, w, pad, w, pad + r,
            w, h - r, w, h, w - r, h, pad + r, h,
            pad, h, pad, h - r, pad, pad + r, pad, pad
        ]
        self.create_polygon(points, smooth=True, fill="#121417", outline="#2f3336", width=1.5)
        # Growth-Arrow X Logo matching app_icon.ico & website SVG
        m = s * 0.28
        right = s - m
        bottom = s - m
        sw = max(2.2, s * 0.095)
        self.create_line(m, m, right, bottom, fill=self.fg, width=sw, capstyle=tk.ROUND)
        self.create_line(m, bottom, right - 1, m + 1, fill="#1d9bf0", width=sw, capstyle=tk.ROUND)
        ah = s * 0.19
        self.create_line(right - ah, m, right, m, right, m + ah, fill="#60d5ff", width=max(2, sw * 0.9), capstyle=tk.ROUND, joinstyle=tk.ROUND)


class PillButton(tk.Canvas):
    """Responsive pill-shaped button that redraws cleanly on any DPI/resize."""
    def __init__(self, parent, text, command=None, width=160, height=38,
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
        self.is_hovered = False

        self._draw_pill(self.bg_color)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, event):
        if event.width > 20 and event.height > 10:
            self.w = event.width
            self.h = event.height
            self._draw_pill(self.hover_color if self.is_hovered else self.bg_color)

    def _draw_pill(self, fill_color):
        self.delete("all")
        r = min(self.h // 2, self.w // 2)
        w, h = self.w, self.h
        points = [
            r, 1, w - r, 1, w - 1, 1, w - 1, r,
            w - 1, h - r, w - 1, h - 1, w - r, h - 1, r, h - 1,
            1, h - 1, 1, h - r, 1, r, 1, 1
        ]
        self.create_polygon(points, smooth=True, fill=fill_color, outline="", width=0)
        self.create_text(w // 2, h // 2, text=self.text, fill=self.fg_color, font=self.font)

    def _on_enter(self, _):
        self.is_hovered = True
        self._draw_pill(self.hover_color)

    def _on_leave(self, _):
        self.is_hovered = False
        self._draw_pill(self.bg_color)

    def _on_click(self, _):
        if self.command:
            self.command()

    def set_text(self, text, bg_color=None, hover_color=None):
        self.text = text
        if bg_color:
            self.bg_color = bg_color
        if hover_color:
            self.hover_color = hover_color
        self._draw_pill(self.hover_color if self.is_hovered else self.bg_color)


class XGrowthLauncher:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("X-Growth Studio")

        # Sync Tk font/widget scaling to actual Windows DPI
        try:
            dpi = self.root.winfo_fpixels("1i")
            if dpi > 0:
                self.root.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            pass

        # Adaptive geometry scaled for current screen & DPI
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        win_w = min(640, max(520, int(sw * 0.42)))
        win_h = min(780, max(620, sh - 90))
        pos_x = max(0, (sw - win_w) // 2)
        pos_y = max(0, (sh - win_h) // 2)
        self.root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
        self.root.minsize(500, 580)
        self.root.configure(bg=COLOR_BG)

        set_dark_titlebar(self.root)

        icon_path = os.path.join(RESOURCE_DIR, "app_icon.ico")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_icon.ico")
        if os.path.exists(icon_path):
            try:
                self.root.iconbitmap(icon_path)
            except Exception:
                pass

        self._monitoring = True
        self._server_thread = None
        self._opened_app_once = False

        self._build_ui()
        self._load_settings_into_ui()

        self.monitor_thread = threading.Thread(target=self._telemetry_loop, daemon=True)
        self.monitor_thread.start()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        container = tk.Frame(self.root, bg=COLOR_BG, padx=22, pady=18)
        container.pack(fill=tk.BOTH, expand=True)

        # 1. Header
        header = tk.Frame(container, bg=COLOR_BG)
        header.pack(fill=tk.X, pady=(0, 14))

        logo = XLogoCanvas(header, size=42, fg="#ffffff", bg=COLOR_BG)
        logo.pack(side=tk.LEFT, padx=(0, 12))

        title_box = tk.Frame(header, bg=COLOR_BG)
        title_box.pack(side=tk.LEFT)
        tk.Label(
            title_box, text="X-Growth Studio",
            font=(FONT_FAMILY, 15, "bold"), fg=COLOR_TEXT_MAIN, bg=COLOR_BG
        ).pack(anchor="w")
        tk.Label(
            title_box, text="本地 X 增长工作台 · 免 Python 绿色版",
            font=(FONT_FAMILY, 9), fg=COLOR_TEXT_MUTED, bg=COLOR_BG
        ).pack(anchor="w")

        self.status_badge = tk.Label(
            header, text="● 启动中",
            font=(FONT_FAMILY, 9, "bold"),
            fg=COLOR_YELLOW, bg="#201a08",
            padx=11, pady=4, relief="flat", bd=0
        )
        self.status_badge.pack(side=tk.RIGHT, pady=4)

        # 2. Address Card
        addr_card = tk.Frame(container, bg=COLOR_CARD, padx=14, pady=10, highlightbackground=COLOR_BORDER, highlightthickness=1)
        addr_card.pack(fill=tk.X, pady=(0, 12))

        self.lbl_addr_title = tk.Label(
            addr_card, text=f"控制台监听地址 (端口 {SERVER_PORT})",
            font=(FONT_FAMILY, 9, "bold"), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD
        )
        self.lbl_addr_title.pack(anchor="w")

        addr_row = tk.Frame(addr_card, bg=COLOR_CARD)
        addr_row.pack(fill=tk.X, pady=(6, 0))

        self.url_box = tk.Entry(
            addr_row, font=("Consolas", 11, "bold"), fg=COLOR_BLUE, bg=COLOR_CARD_SUB,
            readonlybackground=COLOR_CARD_SUB, relief="flat", bd=0,
            highlightbackground=COLOR_BORDER, highlightthickness=1
        )
        self.url_box.insert(0, SERVER_URL)
        self.url_box.configure(state="readonly")
        self.url_box.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0, 8))

        self.btn_copy = PillButton(
            addr_row, text="复制地址", command=self.copy_url,
            width=96, height=34, bg_color="#272c30", hover_color="#3a4046",
            fg_color="#ffffff", font_size=9, parent_bg=COLOR_CARD
        )
        self.btn_copy.pack(side=tk.RIGHT)

        # 3. 2x2 Telemetry Cards
        grid = tk.Frame(container, bg=COLOR_BG)
        grid.pack(fill=tk.X, pady=(0, 12))

        c1 = tk.Frame(grid, bg=COLOR_CARD, padx=12, pady=9, highlightbackground=COLOR_BORDER, highlightthickness=1)
        c1.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=(0, 6))
        tk.Label(c1, text="后端引擎状态", font=(FONT_FAMILY, 8, "bold"), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.val_server = tk.Label(c1, text="启动中...", font=(FONT_FAMILY, 11, "bold"), fg=COLOR_TEXT_MAIN, bg=COLOR_CARD)
        self.val_server.pack(anchor="w", pady=(2, 0))

        c2 = tk.Frame(grid, bg=COLOR_CARD, padx=12, pady=9, highlightbackground=COLOR_BORDER, highlightthickness=1)
        c2.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=(0, 6))
        tk.Label(c2, text="累计回复数", font=(FONT_FAMILY, 8, "bold"), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.val_replied = tk.Label(c2, text="0", font=(FONT_FAMILY, 12, "bold"), fg=COLOR_GREEN, bg=COLOR_CARD)
        self.val_replied.pack(anchor="w", pady=(2, 0))

        c3 = tk.Frame(grid, bg=COLOR_CARD, padx=12, pady=9, highlightbackground=COLOR_BORDER, highlightthickness=1)
        c3.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(6, 0))
        tk.Label(c3, text="原创发帖 / 粉丝互动", font=(FONT_FAMILY, 8, "bold"), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.val_posts = tk.Label(c3, text="0 / 0", font=(FONT_FAMILY, 11, "bold"), fg=COLOR_BLUE, bg=COLOR_CARD)
        self.val_posts.pack(anchor="w", pady=(2, 0))

        c4 = tk.Frame(grid, bg=COLOR_CARD, padx=12, pady=9, highlightbackground=COLOR_BORDER, highlightthickness=1)
        c4.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(6, 0))
        tk.Label(c4, text="当前思考模式", font=(FONT_FAMILY, 8, "bold"), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.val_mode = tk.Label(c4, text="本地思考", font=(FONT_FAMILY, 11, "bold"), fg=COLOR_YELLOW, bg=COLOR_CARD)
        self.val_mode.pack(anchor="w", pady=(2, 0))

        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)

        # 4. System Settings Card (Synced with Web UI Settings)
        cfg_card = tk.Frame(container, bg=COLOR_CARD, padx=14, pady=12, highlightbackground=COLOR_BORDER, highlightthickness=1)
        cfg_card.pack(fill=tk.X, pady=(0, 12))

        cfg_head = tk.Frame(cfg_card, bg=COLOR_CARD)
        cfg_head.pack(fill=tk.X, pady=(0, 8))
        tk.Label(
            cfg_head, text="系统设置（端口与浏览器接入 · 与网页端同步）",
            font=(FONT_FAMILY, 9, "bold"), fg=COLOR_TEXT_MAIN, bg=COLOR_CARD
        ).pack(side=tk.LEFT)

        row1 = tk.Frame(cfg_card, bg=COLOR_CARD)
        row1.pack(fill=tk.X, pady=(0, 8))

        # Server Port
        f_port = tk.Frame(row1, bg=COLOR_CARD)
        f_port.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        tk.Label(f_port, text="控制台端口", font=(FONT_FAMILY, 8), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.ent_server_port = tk.Entry(
            f_port, font=("Consolas", 10), fg=COLOR_TEXT_MAIN, bg=COLOR_CARD_SUB,
            insertbackground="#fff", relief="flat", highlightbackground=COLOR_BORDER, highlightthickness=1
        )
        self.ent_server_port.pack(fill=tk.X, ipady=4, pady=(2, 0))

        # Think Mode (Clean segmented buttons)
        f_think = tk.Frame(row1, bg=COLOR_CARD)
        f_think.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        tk.Label(f_think, text="思考模式", font=(FONT_FAMILY, 8), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.var_think_mode = tk.StringVar(value="local")
        seg_t = tk.Frame(f_think, bg=COLOR_CARD_SUB, highlightbackground=COLOR_BORDER, highlightthickness=1)
        seg_t.pack(fill=tk.X, pady=(2, 0))
        self.btn_t_local = tk.Button(seg_t, text="本地", relief="flat", bd=0, font=(FONT_FAMILY, 8, "bold"), command=lambda: self._set_think_seg("local"))
        self.btn_t_api = tk.Button(seg_t, text="API", relief="flat", bd=0, font=(FONT_FAMILY, 8, "bold"), command=lambda: self._set_think_seg("api"))
        self.btn_t_local.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=3)
        self.btn_t_api.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=3)

        # Browser Mode (Clean segmented buttons)
        f_bmode = tk.Frame(row1, bg=COLOR_CARD)
        f_bmode.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(f_bmode, text="浏览器接入", font=(FONT_FAMILY, 8), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.var_browser_mode = tk.StringVar(value="direct_cdp")
        seg_b = tk.Frame(f_bmode, bg=COLOR_CARD_SUB, highlightbackground=COLOR_BORDER, highlightthickness=1)
        seg_b.pack(fill=tk.X, pady=(2, 0))
        self.btn_b_cdp = tk.Button(seg_b, text="直连Chrome", relief="flat", bd=0, font=(FONT_FAMILY, 8, "bold"), command=lambda: self._set_browser_seg("direct_cdp"))
        self.btn_b_ads = tk.Button(seg_b, text="AdsPower", relief="flat", bd=0, font=(FONT_FAMILY, 8, "bold"), command=lambda: self._set_browser_seg("adspower"))
        self.btn_b_cdp.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=3)
        self.btn_b_ads.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=3)

        # Row 2: Browser connection params
        row2 = tk.Frame(cfg_card, bg=COLOR_CARD)
        row2.pack(fill=tk.X, pady=(0, 10))

        f_cdp = tk.Frame(row2, bg=COLOR_CARD)
        f_cdp.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        tk.Label(f_cdp, text="Chrome CDP 端口", font=(FONT_FAMILY, 8), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.ent_cdp_port = tk.Entry(
            f_cdp, font=("Consolas", 10), fg=COLOR_TEXT_MAIN, bg=COLOR_CARD_SUB,
            insertbackground="#fff", relief="flat", highlightbackground=COLOR_BORDER, highlightthickness=1
        )
        self.ent_cdp_port.pack(fill=tk.X, ipady=4, pady=(2, 0))

        f_ads = tk.Frame(row2, bg=COLOR_CARD)
        f_ads.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        tk.Label(f_ads, text="AdsPower Profile ID", font=(FONT_FAMILY, 8), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.ent_ads_id = tk.Entry(
            f_ads, font=("Consolas", 10), fg=COLOR_TEXT_MAIN, bg=COLOR_CARD_SUB,
            insertbackground="#fff", relief="flat", highlightbackground=COLOR_BORDER, highlightthickness=1
        )
        self.ent_ads_id.pack(fill=tk.X, ipady=4, pady=(2, 0))

        f_ads_url = tk.Frame(row2, bg=COLOR_CARD)
        f_ads_url.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(f_ads_url, text="AdsPower API", font=(FONT_FAMILY, 8), fg=COLOR_TEXT_MUTED, bg=COLOR_CARD).pack(anchor="w")
        self.ent_ads_base = tk.Entry(
            f_ads_url, font=("Consolas", 10), fg=COLOR_TEXT_MAIN, bg=COLOR_CARD_SUB,
            insertbackground="#fff", relief="flat", highlightbackground=COLOR_BORDER, highlightthickness=1
        )
        self.ent_ads_base.pack(fill=tk.X, ipady=4, pady=(2, 0))

        # Settings action buttons
        row3 = tk.Frame(cfg_card, bg=COLOR_CARD)
        row3.pack(fill=tk.X)

        self.btn_save_cfg = PillButton(
            row3, text="保存设置并应用", command=self.save_settings,
            width=155, height=32, bg_color=COLOR_BLUE, hover_color=COLOR_BLUE_HOVER,
            fg_color="#ffffff", font_size=9, parent_bg=COLOR_CARD
        )
        self.btn_save_cfg.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        self.btn_launch_cdp = PillButton(
            row3, text="启动调试 Chrome", command=self.launch_debug_browser,
            width=155, height=32, bg_color="#272c30", hover_color="#3a4046",
            fg_color="#ffffff", font_size=9, parent_bg=COLOR_CARD
        )
        self.btn_launch_cdp.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        self.btn_test_conn = PillButton(
            row3, text="测试连接", command=self.test_connection,
            width=110, height=32, bg_color="#272c30", hover_color="#3a4046",
            fg_color="#ffffff", font_size=9, parent_bg=COLOR_CARD
        )
        self.btn_test_conn.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # 5. Primary Action Buttons
        actions = tk.Frame(container, bg=COLOR_BG)
        actions.pack(fill=tk.X, pady=(0, 10))

        self.btn_toggle = PillButton(
            actions, text="▶ 启动后台服务", command=self.toggle_server,
            width=540, height=40, bg_color=COLOR_BLUE, hover_color=COLOR_BLUE_HOVER,
            fg_color="#ffffff", font_size=10, parent_bg=COLOR_BG
        )
        self.btn_toggle.pack(fill=tk.X, pady=(0, 8))

        self.btn_chrome = PillButton(
            actions, text="🌐 打开网页控制台", command=self.open_chrome,
            width=540, height=38, bg_color="#202327", hover_color="#2f3336",
            fg_color="#ffffff", font_size=10, parent_bg=COLOR_BG
        )
        self.btn_chrome.pack(fill=tk.X)

        # 6. Live Event Console Box
        log_header = tk.Frame(container, bg=COLOR_BG)
        log_header.pack(fill=tk.X, pady=(8, 4))
        tk.Label(
            log_header, text="控制中心事件终端",
            font=(FONT_FAMILY, 9, "bold"), fg=COLOR_TEXT_MUTED, bg=COLOR_BG
        ).pack(side=tk.LEFT)

        self.console = tk.Text(
            container, bg=COLOR_CARD_SUB, fg="#b0b6be", font=("Consolas", 9), relief="flat", bd=0,
            highlightbackground=COLOR_BORDER, highlightthickness=1, height=5, wrap="word"
        )
        self.console.pack(fill=tk.BOTH, expand=True)

        self.log("X-Growth Studio 控制中心初始化就绪，正在自动启动本地服务...")
        self.root.after(200, self._auto_boot_server)

    def _load_settings_into_ui(self):
        cfg = get_connection_settings()
        self.ent_server_port.delete(0, tk.END)
        self.ent_server_port.insert(0, str(SERVER_PORT))
        self.var_think_mode.set(db.get_setting("think_mode", "local") or "local")
        self.var_browser_mode.set(cfg.get("browser_mode", "direct_cdp"))
        self.ent_cdp_port.delete(0, tk.END)
        self.ent_cdp_port.insert(0, str(cfg.get("direct_cdp_port", "9222")))
        self.ent_ads_id.delete(0, tk.END)
        self.ent_ads_id.insert(0, str(cfg.get("adspower_profile_id", "")))
        self.ent_ads_base.delete(0, tk.END)
        self.ent_ads_base.insert(0, str(cfg.get("adspower_api_base", "http://127.0.0.1:50325")))
        self._set_think_seg(self.var_think_mode.get())
        self._set_browser_seg(self.var_browser_mode.get())

    def _set_think_seg(self, mode: str):
        self.var_think_mode.set(mode)
        self.btn_t_local.configure(bg=COLOR_BLUE if mode == "local" else COLOR_CARD_SUB, fg="#fff" if mode == "local" else COLOR_TEXT_MUTED)
        self.btn_t_api.configure(bg=COLOR_BLUE if mode == "api" else COLOR_CARD_SUB, fg="#fff" if mode == "api" else COLOR_TEXT_MUTED)

    def _set_browser_seg(self, mode: str):
        self.var_browser_mode.set(mode)
        self.btn_b_cdp.configure(bg=COLOR_BLUE if mode == "direct_cdp" else COLOR_CARD_SUB, fg="#fff" if mode == "direct_cdp" else COLOR_TEXT_MUTED)
        self.btn_b_ads.configure(bg=COLOR_BLUE if mode == "adspower" else COLOR_CARD_SUB, fg="#fff" if mode == "adspower" else COLOR_TEXT_MUTED)
        self._toggle_browser_fields()

    def _toggle_browser_fields(self):
        is_cdp = self.var_browser_mode.get() == "direct_cdp"
        self.ent_cdp_port.configure(state="normal" if is_cdp else "disabled")
        self.ent_ads_id.configure(state="disabled" if is_cdp else "normal")
        self.ent_ads_base.configure(state="disabled" if is_cdp else "normal")

    def save_settings(self):
        global SERVER_PORT, SERVER_URL
        try:
            new_port = max(1024, min(65535, int(self.ent_server_port.get().strip() or SERVER_PORT)))
            cdp_port = max(1024, min(65535, int(self.ent_cdp_port.get().strip() or "9222")))
            bmode = self.var_browser_mode.get()
            tmode = self.var_think_mode.get()
            ads_id = self.ent_ads_id.get().strip()
            ads_base = self.ent_ads_base.get().strip() or "http://127.0.0.1:50325"

            port_changed = (new_port != SERVER_PORT)
            db.set_setting("server_port", str(new_port))
            db.set_setting("think_mode", tmode)
            db.set_setting("browser_mode", bmode)
            db.set_setting("direct_cdp_port", str(cdp_port))
            db.set_setting("direct_cdp_url", f"http://127.0.0.1:{cdp_port}")
            db.set_setting("adspower_profile_id", ads_id)
            db.set_setting("adspower_api_base", ads_base)

            self.log(f"✔ 设置已保存 (端口={new_port}, 浏览器={bmode}, 思考={tmode})")
            if port_changed:
                SERVER_PORT = new_port
                SERVER_URL = f"http://{SERVER_HOST}:{new_port}"
                self._refresh_url_display()
                self.log("端口已变更，正在重启本地服务...")
                threading.Thread(target=self._restart_server_backend, daemon=True).start()
        except Exception as e:
            self.log(f"✖ 保存设置失败: {e}")

    def _restart_server_backend(self):
        self._stop_server_backend()
        time.sleep(0.3)
        self._start_server_backend()

    def launch_debug_browser(self):
        try:
            cdp_port = max(1024, min(65535, int(self.ent_cdp_port.get().strip() or "9222")))
            db.set_setting("browser_mode", "direct_cdp")
            db.set_setting("direct_cdp_port", str(cdp_port))
            db.set_setting("direct_cdp_url", f"http://127.0.0.1:{cdp_port}")
            self.var_browser_mode.set("direct_cdp")
            self._toggle_browser_fields()
            ok, msg = _launch_debug_browser(cdp_port)
            self.log(("✔ " if ok else "✖ ") + msg)
        except Exception as e:
            self.log(f"✖ 启动调试 Chrome 失败: {e}")

    def test_connection(self):
        def _run():
            ok, msg = test_browser_connection()
            self.root.after(0, lambda: self.log(("✔ " if ok else "✖ ") + msg))
        threading.Thread(target=_run, daemon=True).start()

    def _refresh_url_display(self):
        self.lbl_addr_title.config(text=f"控制台监听地址 (端口 {SERVER_PORT})")
        self.url_box.configure(state="normal")
        self.url_box.delete(0, tk.END)
        self.url_box.insert(0, SERVER_URL)
        self.url_box.configure(state="readonly")

    def _auto_boot_server(self):
        if not self.is_server_running():
            threading.Thread(target=self._start_server_backend, daemon=True).start()
        else:
            self.log(f"✔ 检测到本地服务已在运行: {SERVER_URL}")

    def log(self, text: str):
        t_str = time.strftime("%H:%M:%S")
        self.console.insert(tk.END, f"[{t_str}] {text}\n")
        self.console.see(tk.END)

    def copy_url(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(SERVER_URL)
        self.btn_copy.set_text("✔ 已复制", bg_color=COLOR_GREEN, hover_color="#009663")
        self.root.after(1600, lambda: self.btn_copy.set_text("复制地址", bg_color="#272c30", hover_color="#3a4046"))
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
            self.log("正在启动后台引擎服务...")
            threading.Thread(target=self._start_server_backend, daemon=True).start()

    def _start_server_backend(self):
        global SERVER_PORT, SERVER_URL
        try:
            def _on_ready(bound_port: int):
                global SERVER_PORT, SERVER_URL
                SERVER_PORT = bound_port
                SERVER_URL = f"http://{SERVER_HOST}:{bound_port}"
                self.root.after(0, self._refresh_url_display)
                self.root.after(0, lambda: self.log(f"✔ 本地引擎已在 {SERVER_URL} 就绪（免 Python 依赖 · OCR 已内置）"))
                if not self._opened_app_once:
                    self._opened_app_once = True
                    self.root.after(200, self.open_chrome)

            if studio_app.SERVER_INSTANCE is None:
                self._server_thread = threading.Thread(
                    target=studio_app.run_app,
                    kwargs={"on_ready": _on_ready},
                    daemon=True,
                )
                self._server_thread.start()
            for _ in range(15):
                time.sleep(0.4)
                if self.is_server_running():
                    return
            self.log("⚠ 服务启动指令已发送，等待端口响应...")
        except Exception as e:
            self.log(f"✖ 启动服务失败: {e}")

    def _stop_server_backend(self):
        try:
            studio_app.stop_server()
            try:
                req = urllib.request.Request(f"{SERVER_URL}/api/shutdown_app", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
                urllib.request.urlopen(req, timeout=1.0)
            except Exception:
                pass
            time.sleep(0.4)
            self.log("✔ 后台服务已完全停止释放")
        except Exception as e:
            self.log(f"停止服务异常: {e}")

    def open_chrome(self):
        import subprocess
        app_browsers = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ]
        try:
            for p in app_browsers:
                if os.path.exists(p):
                    subprocess.Popen([p, f"--app={SERVER_URL}", "--window-size=1280,860"])
                    self.log(f"已打开独立工作台窗口: {SERVER_URL}")
                    return
            import webbrowser
            webbrowser.open(SERVER_URL)
            self.log(f"已通过默认浏览器打开: {SERVER_URL}")
        except Exception as e:
            self.log(f"打开工作台失败: {e}")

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
        self.status_badge.config(text="● 运行中", fg=COLOR_GREEN, bg="#052619")
        self.btn_toggle.set_text("⏹ 停止后台服务", bg_color=COLOR_RED, hover_color=COLOR_RED_HOVER)

        st = data.get("status", {})
        db_stats = st.get("db_stats", {})
        worker_st = st.get("state", "IDLE")
        self.val_server.config(text=f"在线 ({worker_st})", fg=COLOR_GREEN)
        self.val_replied.config(text=str(db_stats.get("total_replied", 0)))

        posted_cnt = db_stats.get("total_posted", 0)
        notif_cnt = db_stats.get("total_notified", 0)
        self.val_posts.config(text=f"{posted_cnt} / {notif_cnt}")

        mode = data.get("think_mode", "local")
        mode_text = "API 驱动" if mode == "api" else "本地思考"
        self.val_mode.config(text=mode_text, fg=COLOR_BLUE if mode == "api" else COLOR_GREEN)

    def _update_ui_dead(self):
        self.status_badge.config(text="● 已离线", fg=COLOR_TEXT_MUTED, bg=COLOR_CARD)
        self.btn_toggle.set_text("▶ 启动后台服务", bg_color=COLOR_BLUE, hover_color=COLOR_BLUE_HOVER)
        self.val_server.config(text="已停止", fg=COLOR_TEXT_MUTED)
        self.val_replied.config(text="--")
        self.val_posts.config(text="-- / --")
        self.val_mode.config(text="未连接", fg=COLOR_TEXT_MUTED)

    def _on_close(self):
        self._monitoring = False
        try:
            studio_app.stop_server()
        except Exception:
            pass
        self.root.destroy()


def main():
    root = tk.Tk()
    XGrowthLauncher(root)
    root.mainloop()


if __name__ == "__main__":
    main()
