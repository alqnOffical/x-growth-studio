"""
Unified Browser CDP Connector for X-Growth Studio
Supports two connection modes configured live in Settings (SQLite):
  1. 'adspower'   : Connect via AdsPower Local API (default)
  2. 'direct_cdp' : Connect directly to local Chrome / Edge / Chromium via --remote-debugging-port (no AdsPower required)
"""
import json
import os
import shutil
import subprocess
import time
import urllib.request

from core.config import (
    BASE_DIR,
    ADSPOWER_API_BASE,
    ADSPOWER_API_KEY,
    DEFAULT_PROFILE_ID,
    SERVER_PORT,
    SELF_HANDLE,
)
from core.db import db


def _no_proxy_opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def get_connection_settings() -> dict:
    """Read live system & browser connection settings from DB with config.py fallbacks."""
    browser_mode = (db.get_setting("browser_mode", "adspower") or "adspower").strip()
    if browser_mode not in ("adspower", "direct_cdp", "bitbrowser"):
        browser_mode = "adspower"

    adspower_base = (db.get_setting("adspower_api_base", "") or ADSPOWER_API_BASE).strip()
    adspower_key = db.get_setting("adspower_api_key", "")
    if adspower_key == "":
        adspower_key = ADSPOWER_API_KEY
    adspower_profile = (db.get_setting("adspower_profile_id", "") or DEFAULT_PROFILE_ID).strip()

    bitbrowser_base = (db.get_setting("bitbrowser_api_base", "") or "http://127.0.0.1:54345").strip()
    bitbrowser_profile = (db.get_setting("bitbrowser_profile_id", "") or "").strip()

    direct_cdp_url = (db.get_setting("direct_cdp_url", "") or "http://127.0.0.1:9222").strip()
    direct_cdp_port_str = (db.get_setting("direct_cdp_port", "") or "9222").strip()
    try:
        direct_cdp_port = max(1024, min(65535, int(direct_cdp_port_str)))
    except Exception:
        direct_cdp_port = 9222

    port_str = (db.get_setting("server_port", "") or str(SERVER_PORT)).strip()
    try:
        server_port = max(1024, min(65535, int(port_str)))
    except Exception:
        server_port = SERVER_PORT

    self_handle = (db.get_setting("profile_handle", "") or SELF_HANDLE).strip()

    return {
        "browser_mode": browser_mode,
        "adspower_api_base": adspower_base,
        "adspower_api_key": adspower_key,
        "adspower_profile_id": adspower_profile,
        "bitbrowser_api_base": bitbrowser_base,
        "bitbrowser_profile_id": bitbrowser_profile,
        "direct_cdp_url": direct_cdp_url,
        "direct_cdp_port": direct_cdp_port,
        "server_port": server_port,
        "self_handle": self_handle,
    }


def get_cdp_ws() -> str:
    """Resolve the active Playwright CDP WebSocket endpoint based on current settings."""
    cfg = get_connection_settings()
    opener = _no_proxy_opener()

    if cfg["browser_mode"] == "direct_cdp":
        target = cfg["direct_cdp_url"] or f"http://127.0.0.1:{cfg['direct_cdp_port']}"
        if target.startswith("ws://") or target.startswith("wss://"):
            return target
        candidates_base = [target.rstrip("/")]
        port_url = f"http://127.0.0.1:{cfg['direct_cdp_port']}"
        if port_url not in candidates_base:
            candidates_base.append(port_url)
        localhost_url = f"http://localhost:{cfg['direct_cdp_port']}"
        if localhost_url not in candidates_base:
            candidates_base.append(localhost_url)

        last_err = None
        for base in candidates_base:
            version_url = f"{base}/json/version"
            try:
                with opener.open(version_url, timeout=4) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    ws = data.get("webSocketDebuggerUrl")
                    if ws:
                        return ws
            except Exception as e:
                last_err = e
        raise RuntimeError(
            f"无法直连本地浏览器 (http://127.0.0.1:{cfg['direct_cdp_port']}/json/version)，请先在「设置」点击「启动调试 Chrome」或以 --remote-debugging-port={cfg['direct_cdp_port']} --remote-allow-origins=* 启动 Chrome/Edge。详情: {last_err}"
        )

    if cfg["browser_mode"] == "bitbrowser":
        bit_base = (cfg["bitbrowser_api_base"] or "http://127.0.0.1:54345").rstrip("/")
        bit_id = cfg["bitbrowser_profile_id"]

        def _bit_post(path: str, payload: dict) -> dict:
            req = urllib.request.Request(
                f"{bit_base}{path}",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req, timeout=8) as resp:
                return json.loads(resp.read().decode("utf-8"))

        if not bit_id:
            lst = _bit_post("/browser/list", {"page": 0, "pageSize": 10})
            rows = (lst.get("data") or {}).get("list") or []
            if not rows:
                raise RuntimeError("比特浏览器 (BitBrowser) 中暂无可用窗口，请先在比特浏览器中新建一个环境并登录 X。")
            bit_id = rows[0].get("id") or ""
            if bit_id:
                db.set_setting("bitbrowser_profile_id", bit_id)

        opened = _bit_post("/browser/open", {"id": bit_id})
        if not opened.get("success"):
            raise RuntimeError(f"BitBrowser API error: {opened}")
        odata = opened.get("data") or {}
        ws = odata.get("ws")
        if ws:
            return ws
        http_addr = (odata.get("http") or "").strip()
        if http_addr:
            if not http_addr.startswith("http"):
                http_addr = f"http://{http_addr}"
            with opener.open(f"{http_addr.rstrip('/')}/json/version", timeout=4) as resp:
                vdata = json.loads(resp.read().decode("utf-8"))
                if vdata.get("webSocketDebuggerUrl"):
                    return vdata["webSocketDebuggerUrl"]
        raise RuntimeError(f"BitBrowser 窗口 ({bit_id}) 已响应但未返回 CDP ws/http 地址: {opened}")

    # Default: AdsPower Local API mode
    api_base = cfg["adspower_api_base"].rstrip("/")
    profile_id = cfg["adspower_profile_id"]
    api_key = cfg["adspower_api_key"]
    if not profile_id:
        raise RuntimeError("尚未配置 AdsPower Profile ID，请前往「设置」填写或切换为「直连本地浏览器」模式。")

    url = f"{api_base}/api/v1/browser/active?user_id={profile_id}"
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    req = urllib.request.Request(url, headers=headers)
    with opener.open(req, timeout=5) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        if data.get("code") != 0 or "data" not in data:
            raise RuntimeError(f"AdsPower API error: {data}")
        ws = data["data"].get("ws", {}).get("puppeteer")
        if not ws:
            raise RuntimeError(f"AdsPower 环境 ({profile_id}) 当前未启动！请先在 AdsPower 中打开该浏览器窗口。")
        return ws


def test_browser_connection() -> tuple[bool, str]:
    """Test whether the currently configured browser endpoint is reachable."""
    cfg = get_connection_settings()
    try:
        ws = get_cdp_ws()
        mode_labels = {
            "direct_cdp": "直连本地浏览器",
            "bitbrowser": "比特浏览器 (BitBrowser)",
            "adspower": "AdsPower 指纹浏览器",
        }
        mode_label = mode_labels.get(cfg["browser_mode"], "AdsPower 指纹浏览器")
        return True, f"连接成功 ({mode_label}) · CDP 就绪"
    except Exception as e:
        return False, str(e)


def launch_debug_browser(port: int = 9222) -> tuple[bool, str]:
    """Launch local Chrome or Edge with --remote-debugging-port so users can connect without AdsPower."""
    port = int(port)
    opener = _no_proxy_opener()
    version_url = f"http://127.0.0.1:{port}/json/version"

    # If debug browser is already listening on this port, reuse it immediately
    try:
        with opener.open(version_url, timeout=1.2) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("webSocketDebuggerUrl"):
                return True, f"调试版浏览器已在端口 {port} 运行并就绪，可直接测试或启动任务！"
    except Exception:
        pass

    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("chrome") or "",
        shutil.which("msedge") or "",
    ]
    exe = next((p for p in candidates if p and os.path.exists(p)), None)
    if not exe:
        return False, "未在常见路径找到 Chrome 或 Edge，请手动使用 --remote-debugging-port 参数启动浏览器。"

    profile_dir = os.path.join(BASE_DIR, "browser_profile")
    os.makedirs(profile_dir, exist_ok=True)

    cmd = [
        exe,
        f"--remote-debugging-port={port}",
        "--remote-allow-origins=*",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "https://x.com/home",
    ]
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        browser_name = "Chrome" if "chrome" in exe.lower() else "Edge"
        for _ in range(12):
            time.sleep(0.35)
            try:
                with opener.open(version_url, timeout=1.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    if data.get("webSocketDebuggerUrl"):
                        return True, f"已启动调试版 {browser_name} (CDP 端口 {port} 已就绪)，请在该窗口登录 X 后即可运行任务！"
            except Exception:
                continue
        return True, f"已启动调试版 {browser_name} (端口 {port})，请等待窗口打开后登录 X。"
    except Exception as e:
        return False, f"启动调试浏览器失败: {e}"
