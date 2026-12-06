"""
Media Generator for X-Growth Studio
Supports:
1. Local zero-cost dark card image generation via Pillow (1200x675)
2. Optional OpenAI-compatible /v1/images/generations API image generation
"""
import base64
import json
import os
import textwrap
import time
import urllib.request
import uuid

from PIL import Image, ImageDraw, ImageFont

from core.config import BASE_DIR, SELF_HANDLE
from core.db import db


def _load_font(size: int, bold: bool = False):
    candidates = [
        r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int, max_lines: int = 8) -> list[str]:
    lines: list[str] = []
    for raw_para in (text or "").splitlines():
        para = raw_para.strip()
        if not para:
            if lines and lines[-1] != "":
                lines.append("")
            continue
        cur = ""
        for ch in para:
            test = cur + ch
            if draw.textlength(test, font=font) <= max_width:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = ch
                if len(lines) >= max_lines:
                    break
        if cur and len(lines) < max_lines:
            lines.append(cur)
        if len(lines) >= max_lines:
            break
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    if len(lines) == max_lines and lines[-1]:
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def generate_local_card(content: str, topic: str = "") -> str:
    """Render a clean 1200x675 dark OLED quote/data card PNG using Pillow."""
    w, h = 1200, 675
    img = Image.new("RGB", (w, h), (7, 9, 13))
    draw = ImageDraw.Draw(img)

    # Subtle outer card frame & top-left blue accent bar
    draw.rounded_rectangle([36, 36, w - 36, h - 36], radius=28, fill=(14, 17, 23), outline=(42, 48, 58), width=2)
    draw.rounded_rectangle([76, 82, 84, 130], radius=4, fill=(29, 155, 240))

    f_badge = _load_font(22, bold=True)
    f_body = _load_font(36, bold=True)
    f_footer = _load_font(22, bold=False)

    tag_text = (topic or "X-Growth Note").strip()[:28]
    draw.text((102, 90), tag_text, font=f_badge, fill=(56, 189, 248))

    # Main wrapped copy
    lines = _wrap_text(draw, content.strip(), f_body, max_width=w - 160, max_lines=7)
    y = 172
    line_h = 56
    for ln in lines:
        if ln == "":
            y += 22
            continue
        draw.text((80, y), ln, font=f_body, fill=(245, 247, 250))
        y += line_h

    # Bottom hairline + handle
    draw.line([(80, h - 108), (w - 80, h - 108)], fill=(38, 44, 54), width=2)
    handle = (db.get_setting("profile_handle", "") or SELF_HANDLE or "@XGrowthStudio").strip()
    draw.text((80, h - 84), handle, font=f_footer, fill=(148, 163, 184))
    draw.text((w - 280, h - 84), "X-Growth Studio", font=f_footer, fill=(29, 155, 240))

    media_dir = os.path.join(BASE_DIR, "media_uploads")
    os.makedirs(media_dir, exist_ok=True)
    fname = f"card_{int(time.time())}_{uuid.uuid4().hex[:6]}.png"
    out_path = os.path.join(media_dir, fname)
    img.save(out_path, format="PNG")
    return out_path


def generate_api_image(content: str, topic: str = "") -> str:
    """Generate an image via OpenAI-compatible /v1/images/generations endpoint."""
    api_base = (db.get_setting("image_api_base", "") or "https://api.openai.com/v1").strip().rstrip("/")
    api_key = (db.get_setting("image_api_key", "") or "").strip()
    model = (db.get_setting("image_api_model", "") or "dall-e-3").strip()
    if not api_key:
        raise RuntimeError("未配置生图 API Key")

    prompt = (
        f"Clean minimalist tech editorial illustration for a social post about {topic or 'technology'}. "
        f"Context: {content[:180]}. Dark sleek aesthetic, no messy text."
    )
    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "n": 1,
        "size": "1024x1024",
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{api_base}/images/generations",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    item = (data.get("data") or [{}])[0]
    img_bytes = None
    if item.get("b64_json"):
        img_bytes = base64.b64decode(item["b64_json"])
    elif item.get("url"):
        with urllib.request.urlopen(item["url"], timeout=45) as img_resp:
            img_bytes = img_resp.read()

    if not img_bytes:
        raise RuntimeError("生图接口未返回有效图片数据")

    media_dir = os.path.join(BASE_DIR, "media_uploads")
    os.makedirs(media_dir, exist_ok=True)
    fname = f"aiimg_{int(time.time())}_{uuid.uuid4().hex[:6]}.png"
    out_path = os.path.join(media_dir, fname)
    with open(out_path, "wb") as f:
        f.write(img_bytes)
    return out_path


def auto_generate_media(content: str, topic: str = "") -> list[str]:
    """Generate media automatically according to saved auto_image_mode."""
    mode = (db.get_setting("auto_image_mode", "off") or "off").strip()
    if mode == "local_card":
        try:
            return [generate_local_card(content, topic)]
        except Exception as e:
            db.log("WARN", f"[配图生成] 本地卡片生成失败: {e}")
            return []
    if mode == "api":
        try:
            return [generate_api_image(content, topic)]
        except Exception as e:
            db.log("WARN", f"[配图生成] 生图 API 失败，回退为本地卡片图: {e}")
            try:
                return [generate_local_card(content, topic)]
            except Exception:
                return []
    return []
