#
# Copyright (C) 2021-2022 by TheAloneteam@Github, < https://github.com/TheAloneTeam >.
#
# This file is part of < https://github.com/TheAloneTeam/AloneMusic > project,
# and is released under the "GNU v3.0 License Agreement".
# Please see < https://github.com/TheAloneTeam/AloneMusic/blob/master/LICENSE >
#
# All rights reserved.
import asyncio
import os
import re
from io import BytesIO

import aiohttp
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps
from py_yt import VideosSearch


# ================= FONTS =================
def load_fonts():
    try:
        return {
            "title": ImageFont.truetype("AloneMusic/assets/font.ttf", 40),
            "channel": ImageFont.truetype("AloneMusic/assets/cfont.ttf", 30),
            "small": ImageFont.truetype("AloneMusic/assets/cfont.ttf", 26),
        }
    except Exception:
        return {
            "title": ImageFont.load_default(),
            "channel": ImageFont.load_default(),
            "small": ImageFont.load_default(),
        }


FONTS = load_fonts()


# ================= CLEAN =================
def clean_text(text, limit=25):
    if not text:
        return ""
    text = text.strip()
    return text[:limit]


# ================= FETCH =================
async def fetch_image(url):
    if not url:
        return Image.new("RGBA", (1920, 1080), (30, 30, 30))
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    return Image.open(BytesIO(data)).convert("RGBA")
    except Exception:
        pass
    return None


# ================= LETTERBOX TRIM & ROUNDED COVER =================
def trim_black_bars(img, threshold=15):
    """Trims black letterbox/pillarbox borders often present in YouTube thumbnails."""
    try:
        rgb = img.convert("RGB")
        w, h = rgb.size

        top = 0
        for y in range(h):
            row = [rgb.getpixel((x, y)) for x in range(0, w, max(1, w // 30))]
            if sum(sum(p) for p in row) / (len(row) * 3) > threshold:
                top = y
                break

        bottom = h
        for y in range(h - 1, -1, -1):
            row = [rgb.getpixel((x, y)) for x in range(0, w, max(1, w // 30))]
            if sum(sum(p) for p in row) / (len(row) * 3) > threshold:
                bottom = y + 1
                break

        left = 0
        for x in range(w):
            col = [rgb.getpixel((x, y)) for y in range(0, h, max(1, h // 30))]
            if sum(sum(p) for p in col) / (len(col) * 3) > threshold:
                left = x
                break

        right = w
        for x in range(w - 1, -1, -1):
            col = [rgb.getpixel((x, y)) for y in range(0, h, max(1, h // 30))]
            if sum(sum(p) for p in col) / (len(col) * 3) > threshold:
                right = x + 1
                break

        if (
            (top > 0 or bottom < h or left > 0 or right < w)
            and (right - left > w * 0.5)
            and (bottom - top > h * 0.5)
        ):
            return img.crop((left, top, right, bottom))
    except Exception:
        pass
    return img


def make_cover(img, size=(270, 270), radius=25):
    # Trim any black borders from raw thumbnail before fitting
    img = trim_black_bars(img)
    # Center crop into square and resize
    cover = ImageOps.fit(img, size, Image.Resampling.LANCZOS)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, *size), radius=radius, fill=255)
    rounded = Image.new("RGBA", size, (0, 0, 0, 0))
    rounded.paste(cover, (0, 0), mask)
    return rounded


# ================= UI =================
def _render_thumb(img, title, channel, duration, path):
    # Canvas size 1920x1080
    bg = ImageOps.fit(img, (1920, 1080), Image.Resampling.LANCZOS)
    bg = bg.filter(ImageFilter.GaussianBlur(60))

    # Center card (size 1000x700, radius 60)
    card_box = (460, 190, 1460, 890)
    region = bg.crop(card_box)

    dark = ImageEnhance.Brightness(region).enhance(0.28)

    mask = Image.new("L", (1000, 700), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 1000, 700), radius=60, fill=255)

    bg.paste(dark, (460, 190), mask)

    # Controls placed at (502, 600)
    try:
        controls = Image.open("AloneMusic/assets/controls.png").convert("RGBA")
        bg.paste(controls, (502, 600), controls)
    except Exception:
        pass

    cover = make_cover(img, size=(270, 270), radius=25)
    bg.paste(cover, (535, 275), cover)

    draw = ImageDraw.Draw(bg)

    # Title
    draw.text(
        (836, 355),
        title,
        fill=(255, 255, 255),
        font=FONTS["title"],
    )

    # Channel Name
    if channel:
        draw.text(
            (839, 420),
            channel,
            fill=(220, 220, 220),
            font=FONTS["channel"],
        )

    # Duration
    draw.text(
        (1343, 625),
        duration,
        fill=(230, 230, 230),
        font=FONTS["small"],
    )

    # Final Look enhancements
    bg = ImageEnhance.Contrast(bg).enhance(1.15)
    bg = ImageEnhance.Color(bg).enhance(1.2)

    bg.save(path)
    return path


# ================= MAIN =================
async def get_thumb(
    videoid: str,
    title: str | None = None,
    duration: str | None = None,
    thumb_url: str | None = None,
    channel: str | None = None,
):
    if not re.match(r"^[a-zA-Z0-9_-]{11}$", videoid):
        return ""

    os.makedirs("database/photos", exist_ok=True)
    path = f"database/photos/{videoid}.png"

    # Quick disk cache check
    if os.path.isfile(path) and os.path.getsize(path) > 0:
        return path

    clean_title = clean_text(title, limit=25) if title else ""
    clean_duration = str(duration) if duration else ""
    clean_channel = clean_text(channel, limit=35) if channel else ""

    img = None
    # 1. Try provided thumbnail URL
    if thumb_url:
        img = await fetch_image(thumb_url.split("?")[0])

    # 2. Try YouTube high-res / standard direct CDNs
    if img is None:
        img = await fetch_image(
            f"https://img.youtube.com/vi/{videoid}/maxresdefault.jpg"
        )
    if img is None:
        img = await fetch_image(f"https://img.youtube.com/vi/{videoid}/hqdefault.jpg")

    # 3. If title or duration are missing, or images failed, fallback to VideosSearch
    if not clean_title or not clean_duration or img is None:
        try:
            data = (
                await VideosSearch(
                    f"https://youtube.com/watch?v={videoid}", limit=1
                ).next()
            )["result"][0]
            if not clean_title:
                clean_title = clean_text(data.get("title", "Unknown"), limit=25)
            if not clean_channel:
                clean_channel = clean_text(
                    (
                        data.get("channel", {}).get("name", "")
                        if isinstance(data.get("channel"), dict)
                        else ""
                    ),
                    limit=35,
                )
            if not clean_duration:
                clean_duration = data.get("duration", "0:00")
            if img is None:
                yt_thumb = data.get("thumbnails", [{}])[0].get("url", "").split("?")[0]
                img = await fetch_image(yt_thumb)
        except Exception:
            pass

    if not clean_title:
        clean_title = "Unknown"
    if not clean_duration:
        clean_duration = "0:00"
    if img is None:
        img = Image.new("RGBA", (1920, 1080), (30, 30, 30))

    await asyncio.to_thread(
        _render_thumb,
        img,
        clean_title,
        clean_channel,
        clean_duration,
        path,
    )

    return path
