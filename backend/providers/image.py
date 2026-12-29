"""Zero-cost local graphics provider (8 motion-graphic templates + photo compositing + SVG + thumbnails)."""

import html
import math
from pathlib import Path
import random
import textwrap
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from backend.providers.cost_guard import PaidProviderDisabledError
from backend.providers.interfaces import (
    CostEstimate,
    ImageGenerationProvider,
    ProviderHealth,
    VisualAssetResult,
)
from backend.providers.visual_fetcher import extract_keywords, extract_stat_highlight


def _hex_to_rgb(hex_color: str, default: tuple[int, int, int] = (99, 102, 241)) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    if len(cleaned) != 6:
        return default
    try:
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    except ValueError:
        return default


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        # macOS
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        # Windows
        "C:\\Windows\\Fonts\\segoeuib.ttf" if bold else "C:\\Windows\\Fonts\\segoeui.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf" if bold else "C:\\Windows\\Fonts\\arial.ttf",
        "C:\\Windows\\Fonts\\NirmalaB.ttf" if bold else "C:\\Windows\\Fonts\\Nirmala.ttf",
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _theme_palette(
    category: str, accent_hex: str = "#6366f1"
) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    """Return (bg_top, bg_bottom, primary_accent, secondary_accent) tuned to topic category."""
    low = category.lower()
    if any(k in low for k in ("space", "science", "physics", "astronomy", "universe")):
        return (5, 8, 24), (18, 26, 66), (56, 189, 248), (245, 158, 11)
    if any(k in low for k in ("history", "mythology", "culture", "ancient")):
        return (24, 13, 10), (58, 28, 18), (245, 158, 11), (244, 63, 94)
    if any(k in low for k in ("nature", "wildlife", "geography", "earth", "climate")):
        return (5, 22, 18), (12, 52, 42), (16, 185, 129), (56, 189, 248)
    if any(k in low for k in ("business", "finance", "economy", "money", "startup")):
        return (8, 16, 26), (18, 38, 56), (16, 185, 129), (251, 191, 36)
    if any(k in low for k in ("tech", "ai", "coding", "software", "computer", "robot")):
        return (8, 12, 28), (22, 28, 62), (34, 211, 238), (168, 85, 247)
    if any(k in low for k in ("health", "biology", "medicine", "brain", "mind")):
        return (8, 18, 32), (18, 42, 68), (251, 113, 133), (56, 189, 248)
    if any(k in low for k in ("story", "drama", "mystery", "horror", "true crime")):
        return (16, 10, 20), (42, 18, 34), (244, 63, 94), (251, 191, 36)
    return (10, 14, 30), (26, 34, 68), _hex_to_rgb(accent_hex, (129, 140, 248)), (251, 191, 36)


def _draw_gradient_bg(
    width: int, height: int, c1: tuple[int, int, int], c2: tuple[int, int, int]
) -> Image.Image:
    # Build tiny 2-row gradient and resize bilinearly — 20x faster than Python row loop!
    grad = Image.new("RGB", (2, height))
    px = grad.load()
    for y in range(height):
        t = y / max(1, height - 1)
        color = (
            int(c1[0] + (c2[0] - c1[0]) * t),
            int(c1[1] + (c2[1] - c1[1]) * t),
            int(c1[2] + (c2[2] - c1[2]) * t),
        )
        px[0, y] = color
        px[1, y] = color
    return grad.resize((width, height), resample=Image.Resampling.BILINEAR)


def _draw_subtle_grid(draw: ImageDraw.ImageDraw, width: int, height: int, accent: tuple[int, int, int], step: int = 72) -> None:
    line_col = (accent[0], accent[1], accent[2], 18)
    for x in range(0, width, step):
        draw.line([(x, 0), (x, height)], fill=line_col, width=1)
    for y in range(0, height, step):
        draw.line([(0, y), (width, y)], fill=line_col, width=1)


def _draw_radial_glow(img: Image.Image, cx: int, cy: int, radius: int, color: tuple[int, int, int], strength: int = 90) -> None:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for step in range(8, 0, -1):
        rr = int(radius * (step / 8.0))
        alpha = int(strength * ((9 - step) / 8.0) ** 1.7 / 3.0)
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(color[0], color[1], color[2], min(255, alpha)))
    layer = layer.filter(ImageFilter.GaussianBlur(radius=max(8, radius // 10)))
    img.alpha_composite(layer)


def _draw_corner_hud(draw: ImageDraw.ImageDraw, width: int, height: int, accent: tuple[int, int, int]) -> None:
    pad = max(18, int(min(width, height) * 0.032))
    arm = max(20, int(min(width, height) * 0.04))
    col = (accent[0], accent[1], accent[2], 170)
    w = 3
    # Top-left
    draw.line([(pad, pad), (pad + arm, pad)], fill=col, width=w)
    draw.line([(pad, pad), (pad, pad + arm)], fill=col, width=w)
    # Top-right
    draw.line([(width - pad - arm, pad), (width - pad, pad)], fill=col, width=w)
    draw.line([(width - pad, pad), (width - pad, pad + arm)], fill=col, width=w)
    # Bottom-left
    draw.line([(pad, height - pad), (pad + arm, height - pad)], fill=col, width=w)
    draw.line([(pad, height - pad - arm), (pad, height - pad)], fill=col, width=w)
    # Bottom-right
    draw.line([(width - pad - arm, height - pad), (width - pad, height - pad)], fill=col, width=w)
    draw.line([(width - pad, height - pad - arm), (width - pad, height - pad)], fill=col, width=w)


def _compose_photo_background(
    photo_path: Path,
    width: int,
    height: int,
    bg_dark: tuple[int, int, int],
    accent: tuple[int, int, int],
) -> Image.Image | None:
    try:
        with Image.open(photo_path) as src:
            rgb = src.convert("RGB")
            fitted = ImageOps.fit(rgb, (width, height), method=Image.Resampling.LANCZOS)
            fitted = ImageEnhance.Contrast(fitted).enhance(1.12)
            fitted = ImageEnhance.Color(fitted).enhance(1.08)
            base = fitted.convert("RGBA")
    except Exception:
        return None

    # Cinematic dark gradient scrim so overlaid typography and kinetic captions pop cleanly
    scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    for y in range(height):
        t = y / max(1, height - 1)
        # Darker at top & bottom, clearer window in upper-middle to showcase the photo
        if t < 0.22:
            alpha = int(175 * (1.0 - t / 0.22) + 45)
        elif t > 0.62:
            alpha = int(55 + 185 * ((t - 0.62) / 0.38))
        else:
            alpha = 48
        sd.line([(0, y), (width, y)], fill=(bg_dark[0], bg_dark[1], bg_dark[2], min(240, alpha)))
    base.alpha_composite(scrim)

    # Subtle accent tint edge glow
    _draw_radial_glow(base, int(width * 0.15), int(height * 0.12), int(min(width, height) * 0.45), accent, strength=35)
    return base


def _draw_top_badge(
    draw: ImageDraw.ImageDraw,
    width: int,
    height: int,
    category: str,
    scene_number: int,
    accent: tuple[int, int, int],
    beat_label: str = "",
) -> None:
    f_badge = _load_font(max(13, height // 44), bold=True)
    badge_text = f"{category.upper()[:24]}  •  {beat_label or f'PART {scene_number:02d}'}"
    pad_x = int(width * 0.05)
    pad_y = int(height * 0.055)
    bbox = draw.textbbox((0, 0), badge_text, font=f_badge)
    bw = (bbox[2] - bbox[0]) + 34
    bh = max(30, (bbox[3] - bbox[1]) + 16)
    draw.rounded_rectangle(
        [pad_x, pad_y, pad_x + bw, pad_y + bh],
        radius=bh // 2,
        fill=(2, 6, 23, 205),
        outline=(accent[0], accent[1], accent[2], 210),
        width=2,
    )
    # Small live dot
    dot_r = max(4, bh // 7)
    draw.ellipse([pad_x + 12, pad_y + bh // 2 - dot_r, pad_x + 12 + dot_r * 2, pad_y + bh // 2 + dot_r], fill=accent)
    draw.text((pad_x + 18 + dot_r * 2, pad_y + bh // 2), badge_text, fill=(241, 245, 249), font=f_badge, anchor="lm")


def _draw_template_visual(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    width: int,
    height: int,
    template: str,
    title: str,
    overlay_text: str,
    keywords: list[str],
    stat: tuple[str, str] | None,
    scene_number: int,
    accent: tuple[int, int, int],
    accent2: tuple[int, int, int],
    rng: random.Random,
) -> None:
    cx, cy = width // 2, int(height * 0.45)
    base_r = int(min(width, height) * 0.21)

    if template == "hero_hook":
        # Punchy geometric burst rays + huge bold center headline
        _draw_radial_glow(img, cx, cy, int(base_r * 2.2), accent, strength=105)
        _draw_radial_glow(img, int(width * 0.72), int(height * 0.30), int(base_r * 1.4), accent2, strength=65)
        draw = ImageDraw.Draw(img, "RGBA")
        for i in range(18):
            ang = (math.pi * 2 * i) / 18 + 0.1
            r_in = int(base_r * 0.9)
            r_out = int(max(width, height) * 0.65)
            p1 = (cx + int(math.cos(ang) * r_in), cy + int(math.sin(ang) * r_in))
            p2 = (cx + int(math.cos(ang) * r_out), cy + int(math.sin(ang) * r_out))
            draw.line([p1, p2], fill=(accent[0], accent[1], accent[2], 24), width=2)
        f_big = _load_font(max(32, height // 12), bold=True)
        wrapped = textwrap.wrap(title.upper(), width=20)[:3]
        block_h = len(wrapped) * int(height // 10.5)
        y_start = cy - block_h // 2
        for i, line in enumerate(wrapped):
            y = y_start + i * int(height // 10.5)
            # Soft shadow
            draw.text((cx + 3, y + 4), line, fill=(0, 0, 0, 190), font=f_big, anchor="mm")
            draw.text((cx, y), line, fill=(255, 255, 255, 255), font=f_big, anchor="mm")
        # Underline bar
        bar_w = int(width * 0.22)
        bar_y = y_start + block_h - 6
        draw.rounded_rectangle([cx - bar_w // 2, bar_y, cx + bar_w // 2, bar_y + 7], radius=4, fill=accent2)

    elif template == "key_stat_card":
        _draw_radial_glow(img, cx, cy, int(base_r * 1.9), accent2, strength=95)
        draw = ImageDraw.Draw(img, "RGBA")
        stat_val, stat_ctx = stat if stat else (f"#{scene_number:02d}", title)
        card_w = int(width * 0.72)
        card_h = int(height * 0.44)
        x0, y0 = cx - card_w // 2, cy - card_h // 2
        draw.rounded_rectangle(
            [x0, y0, x0 + card_w, y0 + card_h],
            radius=24,
            fill=(2, 6, 23, 215),
            outline=(accent2[0], accent2[1], accent2[2], 220),
            width=4,
        )
        # Left accent strip
        draw.rounded_rectangle([x0 + 18, y0 + 26, x0 + 28, y0 + card_h - 26], radius=5, fill=accent2)
        f_stat = _load_font(max(44, height // 7), bold=True)
        f_ctx = _load_font(max(18, height // 28), bold=False)
        draw.text((cx, cy - int(card_h * 0.14)), stat_val.upper()[:16], fill=accent2, font=f_stat, anchor="mm")
        wrapped_ctx = textwrap.fill(textwrap.shorten(stat_ctx, width=88, placeholder="…"), width=38)
        draw.multiline_text((cx, cy + int(card_h * 0.20)), wrapped_ctx, fill=(226, 232, 240), font=f_ctx, anchor="mm", align="center", spacing=8)

    elif template == "infographic_bars":
        _draw_radial_glow(img, cx, cy, int(base_r * 1.8), accent, strength=65)
        draw = ImageDraw.Draw(img, "RGBA")
        labels = (keywords[:5] if keywords else ["Core", "Scale", "Impact", "Speed", "Future"])
        while len(labels) < 4:
            labels.append(f"Point {len(labels) + 1}")
        vals = [round(rng.uniform(0.32, 0.94), 2) for _ in labels]
        vals[-1] = max(vals[-1], 0.82)
        bar_w = max(46, int(width * 0.095))
        gap = max(20, int(width * 0.04))
        total_w = len(vals) * bar_w + (len(vals) - 1) * gap
        start_x = cx - total_w // 2
        base_y = int(height * 0.61)
        max_h = int(height * 0.34)
        # Baseline + dashed guide lines
        for g in range(4):
            gy = base_y - int(max_h * (g / 3.0))
            draw.line([(start_x - 24, gy), (start_x + total_w + 24, gy)], fill=(148, 163, 184, 48), width=2)
        f_lbl = _load_font(max(13, height // 44), bold=True)
        f_pct = _load_font(max(14, height // 38), bold=True)
        for i, (lbl, v) in enumerate(zip(labels, vals)):
            bh = int(max_h * v)
            bx = start_x + i * (bar_w + gap)
            col = accent2 if i == len(vals) - 1 else accent
            alpha = 185 if i == len(vals) - 1 else min(225, 130 + i * 25)
            draw.rounded_rectangle(
                [bx, base_y - bh, bx + bar_w, base_y],
                radius=12,
                fill=(col[0], col[1], col[2], alpha),
                outline=(248, 250, 252, 180),
                width=2,
            )
            draw.text((bx + bar_w // 2, base_y - bh - 16), f"{int(v * 100)}", fill=(248, 250, 252), font=f_pct, anchor="mm")
            draw.text((bx + bar_w // 2, base_y + 22), lbl[:10], fill=(203, 213, 225), font=f_lbl, anchor="mm")

    elif template == "process_timeline":
        _draw_radial_glow(img, cx, cy, int(base_r * 1.6), accent, strength=55)
        draw = ImageDraw.Draw(img, "RGBA")
        steps = (keywords[:4] if len(keywords) >= 3 else ["Start", "Build", "Test", "Result"])
        while len(steps) < 4:
            steps.append(f"Step {len(steps) + 1}")
        ly = cy
        x0, x1 = int(width * 0.14), int(width * 0.86)
        draw.line([(x0, ly), (x1, ly)], fill=(accent[0], accent[1], accent[2], 180), width=6)
        f_num = _load_font(max(20, height // 28), bold=True)
        f_step = _load_font(max(15, height // 36), bold=True)
        for i, label in enumerate(steps[:4]):
            nx = int(x0 + (x1 - x0) * (i / 3.0))
            nr = max(26, height // 22)
            node_col = accent2 if i == 3 else accent
            # Outer ring glow
            draw.ellipse([nx - nr - 8, ly - nr - 8, nx + nr + 8, ly + nr + 8], fill=(node_col[0], node_col[1], node_col[2], 65))
            draw.ellipse([nx - nr, ly - nr, nx + nr, ly + nr], fill=node_col, outline=(255, 255, 255, 240), width=3)
            draw.text((nx, ly), f"0{i + 1}", fill=(2, 6, 23), font=f_num, anchor="mm")
            # Alternating above/below labels for editorial flair
            ly_text = ly - nr - 34 if i % 2 == 0 else ly + nr + 34
            draw.text((nx, ly_text), label[:14].upper(), fill=(248, 250, 252), font=f_step, anchor="mm")

    elif template == "split_comparison":
        _draw_radial_glow(img, int(width * 0.28), cy, int(base_r * 1.4), (244, 63, 94), strength=55)
        _draw_radial_glow(img, int(width * 0.72), cy, int(base_r * 1.4), accent, strength=70)
        draw = ImageDraw.Draw(img, "RGBA")
        cw = int(width * 0.37)
        ch = int(height * 0.42)
        y0 = cy - ch // 2
        lx0 = int(width * 0.09)
        rx0 = width - lx0 - cw
        # Left card (Myth / Before)
        draw.rounded_rectangle([lx0, y0, lx0 + cw, y0 + ch], radius=20, fill=(2, 6, 23, 210), outline=(244, 63, 94, 210), width=3)
        # Right card (Reality / After)
        draw.rounded_rectangle([rx0, y0, rx0 + cw, y0 + ch], radius=20, fill=(2, 6, 23, 210), outline=(accent[0], accent[1], accent[2], 230), width=3)
        f_tag = _load_font(max(16, height // 36), bold=True)
        f_body = _load_font(max(18, height // 30), bold=True)
        draw.text((lx0 + cw // 2, y0 + 38), "COMMON IDEA", fill=(251, 113, 133), font=f_tag, anchor="mm")
        draw.text((rx0 + cw // 2, y0 + 38), "KEY REALITY", fill=accent, font=f_tag, anchor="mm")
        left_txt = keywords[0] if keywords else "Assumption"
        right_txt = keywords[1] if len(keywords) > 1 else title
        draw.multiline_text((lx0 + cw // 2, cy + 16), textwrap.fill(left_txt, width=18), fill=(226, 232, 240), font=f_body, anchor="mm", align="center")
        draw.multiline_text((rx0 + cw // 2, cy + 16), textwrap.fill(right_txt, width=18), fill=(255, 255, 255), font=f_body, anchor="mm", align="center")
        # VS badge
        draw.ellipse([cx - 28, cy - 28, cx + 28, cy + 28], fill=accent2, outline=(255, 255, 255, 240), width=3)
        draw.text((cx, cy), "VS", fill=(2, 6, 23), font=f_tag, anchor="mm")

    elif template == "network_nodes":
        _draw_radial_glow(img, cx, cy, int(base_r * 1.9), accent, strength=75)
        draw = ImageDraw.Draw(img, "RGBA")
        nodes_labels = (keywords[:5] if keywords else ["Core", "Cause", "Effect", "Proof", "Impact"])
        pts: list[tuple[int, int, str]] = []
        for i, lbl in enumerate(nodes_labels):
            ang = (math.pi * 2 * i) / max(1, len(nodes_labels)) - math.pi / 2
            rx = int(width * 0.25)
            ry = int(height * 0.19)
            pts.append((cx + int(math.cos(ang) * rx), cy + int(math.sin(ang) * ry), lbl))
        # Connecting constellation lines
        for x, y, _ in pts:
            draw.line([(cx, cy), (x, y)], fill=(accent[0], accent[1], accent[2], 145), width=3)
        for i in range(len(pts)):
            x1, y1, _ = pts[i]
            x2, y2, _ = pts[(i + 1) % len(pts)]
            draw.line([(x1, y1), (x2, y2)], fill=(148, 163, 184, 70), width=2)
        f_center = _load_font(max(18, height // 30), bold=True)
        f_node = _load_font(max(14, height // 40), bold=True)
        # Satellite nodes
        for x, y, lbl in pts:
            nw = max(106, len(lbl) * 12 + 24)
            nh = 38
            draw.rounded_rectangle([x - nw // 2, y - nh // 2, x + nw // 2, y + nh // 2], radius=19, fill=(15, 23, 42, 235), outline=(accent[0], accent[1], accent[2], 210), width=2)
            draw.text((x, y), lbl[:14], fill=(241, 245, 249), font=f_node, anchor="mm")
        # Hub node
        hr = max(50, height // 12)
        draw.ellipse([cx - hr - 8, cy - hr - 8, cx + hr + 8, cy + hr + 8], fill=(accent2[0], accent2[1], accent2[2], 60))
        draw.ellipse([cx - hr, cy - hr, cx + hr, cy + hr], fill=(2, 6, 23, 245), outline=accent2, width=4)
        short_hub = textwrap.shorten(title, width=14, placeholder="…").upper()
        draw.multiline_text((cx, cy), textwrap.fill(short_hub, width=9), fill=(255, 255, 255), font=f_center, anchor="mm", align="center")

    elif template == "quote_spotlight":
        _draw_radial_glow(img, cx, cy, int(base_r * 2.0), accent, strength=75)
        draw = ImageDraw.Draw(img, "RGBA")
        f_qmark = _load_font(max(72, height // 5), bold=True)
        f_quote = _load_font(max(24, height // 20), bold=True)
        draw.text((int(width * 0.14), int(height * 0.25)), "“", fill=(accent2[0], accent2[1], accent2[2], 140), font=f_qmark)
        snippet = textwrap.shorten(overlay_text or title, width=105, placeholder="…")
        wrapped = textwrap.fill(snippet, width=32)
        draw.multiline_text((cx, cy), wrapped, fill=(248, 250, 252), font=f_quote, anchor="mm", align="center", spacing=12)
        bar_w = int(width * 0.14)
        draw.rounded_rectangle([cx - bar_w // 2, int(height * 0.63), cx + bar_w // 2, int(height * 0.63) + 6], radius=3, fill=accent2)

    else:
        # Rich orbital_diagram (space/science focal diagram with subtle motion aesthetic)
        _draw_radial_glow(img, cx, cy, int(base_r * 2.0), accent, strength=85)
        _draw_radial_glow(img, cx, cy, int(base_r * 1.1), accent2, strength=90)
        draw = ImageDraw.Draw(img, "RGBA")
        for k in range(3):
            rx = int(base_r * (1.55 - k * 0.25))
            ry = int(base_r * (0.50 - k * 0.08))
            col = (accent2[0], accent2[1], accent2[2], 210 - k * 35) if k == 0 else (accent[0], accent[1], accent[2], 200 - k * 25)
            draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=col, width=max(4, 10 - k * 3))
        core_r = int(base_r * 0.44)
        draw.ellipse([cx - core_r - 7, cy - core_r - 7, cx + core_r + 7, cy + core_r + 7], outline=accent2, width=5)
        draw.ellipse([cx - core_r, cy - core_r, cx + core_r, cy + core_r], fill=(2, 6, 23, 255))
        f_lbl = _load_font(max(13, height // 44), bold=True)
        for i in range(4):
            angle = (math.pi * 2 * i) / 4 + scene_number * 0.55
            mx = int(cx + math.cos(angle) * base_r * 1.38)
            my = int(cy + math.sin(angle) * base_r * 0.44)
            draw.ellipse([mx - 7, my - 7, mx + 7, my + 7], fill=(255, 255, 255, 240), outline=accent, width=2)
            if i < len(keywords):
                draw.text((mx, my - 20), keywords[i][:12].upper(), fill=(226, 232, 240, 220), font=f_lbl, anchor="mm")


def _build_svg(
    width: int,
    height: int,
    scene_number: int,
    title: str,
    overlay_text: str,
    asset_type: str,
    category: str,
    accent_hex: str,
) -> str:
    safe_title = html.escape(title[:80])
    safe_overlay = html.escape(overlay_text[:140])
    safe_cat = html.escape(category.upper()[:40])
    cx, cy = width // 2, int(height * 0.46)
    rng = random.Random(scene_number * 97 + len(title))

    stars = "\n".join(
        f'<circle cx="{rng.randint(0, width)}" cy="{rng.randint(0, height)}" '
        f'r="{rng.uniform(0.8, 2.4):.1f}" fill="#e2e8f0" opacity="{rng.uniform(0.25, 0.85):.2f}" />'
        for _ in range(55)
    )

    if asset_type in {"infographic_chart", "infographic_bars"}:
        bars = []
        bar_w = int(width * 0.08)
        gap = int(width * 0.04)
        start_x = cx - int(2.5 * bar_w + 2 * gap)
        heights = [0.22, 0.34, 0.48, 0.38, 0.56]
        for i, frac in enumerate(heights):
            bh = int(height * frac * 0.65)
            bx = start_x + i * (bar_w + gap)
            by = int(height * 0.68) - bh
            bars.append(
                f'<rect x="{bx}" y="{by}" width="{bar_w}" height="{bh}" rx="8" '
                f'fill="{accent_hex}" opacity="{0.45 + i * 0.12:.2f}" />'
            )
        motif = "\n".join(bars)
    elif asset_type in {"timeline", "process_timeline"}:
        y_line = cy + 10
        nodes = []
        for i in range(4):
            nx = int(width * (0.2 + i * 0.2))
            nodes.append(
                f'<circle cx="{nx}" cy="{y_line}" r="18" fill="{accent_hex}" opacity="0.9" />'
                f'<text x="{nx}" y="{y_line + 5}" text-anchor="middle" font-size="14" fill="#fff">{i + 1}</text>'
            )
        motif = (
            f'<line x1="{int(width * 0.16)}" y1="{y_line}" x2="{int(width * 0.84)}" y2="{y_line}" '
            f'stroke="#94a3b8" stroke-width="4" stroke-dasharray="10 6" />' + "\n".join(nodes)
        )
    else:
        r1 = int(min(width, height) * 0.23)
        r2 = int(min(width, height) * 0.15)
        r3 = int(min(width, height) * 0.09)
        motif = f"""
        <ellipse cx="{cx}" cy="{cy}" rx="{int(r1 * 1.35)}" ry="{int(r1 * 0.42)}"
                 fill="none" stroke="#f59e0b" stroke-width="10" opacity="0.55" transform="rotate(-14 {cx} {cy})" />
        <ellipse cx="{cx}" cy="{cy}" rx="{int(r1 * 1.1)}" ry="{int(r1 * 0.30)}"
                 fill="none" stroke="{accent_hex}" stroke-width="5" opacity="0.85" transform="rotate(-14 {cx} {cy})" />
        <circle cx="{cx}" cy="{cy}" r="{r2}" fill="none" stroke="#fbbf24" stroke-width="3" opacity="0.6" />
        <circle cx="{cx}" cy="{cy}" r="{r3}" fill="#020617" stroke="{accent_hex}" stroke-width="4" />
        """

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#060a1c" />
      <stop offset="100%" stop-color="#172554" />
    </linearGradient>
    <radialGradient id="glow" cx="50%" cy="46%" r="42%">
      <stop offset="0%" stop-color="{accent_hex}" stop-opacity="0.35" />
      <stop offset="100%" stop-color="#020617" stop-opacity="0" />
    </radialGradient>
  </defs>
  <rect width="{width}" height="{height}" fill="url(#bg)" />
  <rect width="{width}" height="{height}" fill="url(#glow)" />
  {stars}
  {motif}
  <text x="{int(width * 0.06)}" y="{int(height * 0.11)}" font-family="Arial, sans-serif" font-size="{max(16, height // 36)}" fill="{accent_hex}" letter-spacing="2">{safe_cat} · SCENE {scene_number:02d}</text>
  <text x="{width // 2}" y="{int(height * 0.80)}" text-anchor="middle" font-family="Arial, sans-serif" font-weight="bold" font-size="{max(24, height // 20)}" fill="#f8fafc">{safe_title}</text>
  <text x="{width // 2}" y="{int(height * 0.88)}" text-anchor="middle" font-family="Arial, sans-serif" font-size="{max(16, height // 32)}" fill="#cbd5e1">{safe_overlay}</text>
</svg>"""


def _normalize_template(asset_type: str) -> str:
    mapping = {
        "title_card": "hero_hook",
        "infographic_chart": "infographic_bars",
        "timeline": "process_timeline",
        "svg_diagram": "orbital_diagram",
        "illustrated_scene": "network_nodes",
    }
    return mapping.get(asset_type, asset_type or "orbital_diagram")


class LocalGraphicsProvider(ImageGenerationProvider):
    """Generates rich multi-template motion-graphic frames, photo composites, SVGs, and thumbnails."""

    provider_name = "local_graphics"
    execution_mode = "local"
    requires_api_key = False

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=True,
            model_available=True,
            message="LocalGraphicsProvider ready (8 visual templates + Wikimedia photo compositing + SVG).",
        )

    def _draw_gradient(self, width: int, height: int, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
        return _draw_gradient_bg(width, height, c1, c2)

    def generate_scene_visual(
        self,
        output_dir: Path,
        scene_number: int,
        title: str,
        visual_prompt: str,
        asset_type: str,
        overlay_text: str,
        aspect_ratio: str,
        category: str,
        visual_style: str,
        accent_color: str = "#6366f1",
        width: int = 1280,
        height: int = 720,
        *,
        file_stem: str | None = None,
        background_image_path: Path | None = None,
        keywords: list[str] | None = None,
        stat: tuple[str, str] | None = None,
        attribution: str = "",
        beat_label: str = "",
        reserve_caption_zone: bool = False,
        minimal_text: bool = False,
        write_svg: bool = True,
    ) -> VisualAssetResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        stem = file_stem or f"scene_{scene_number:03d}"
        svg_path = output_dir / f"{stem}.svg" if write_svg else None
        png_path = output_dir / f"{stem}.png"

        c1, c2, accent, accent2 = _theme_palette(category, accent_color)
        template = _normalize_template(asset_type)
        accent_hex = _rgb_to_hex(accent)
        resolved_keywords = keywords or extract_keywords(f"{title} {overlay_text}", limit=5)
        resolved_stat = stat if stat is not None else extract_stat_highlight(overlay_text)

        if svg_path is not None:
            svg_content = _build_svg(
                width, height, scene_number, title, overlay_text, template, category, accent_hex
            )
            svg_path.write_text(svg_content, encoding="utf-8")

        rng = random.Random(scene_number * 131 + len(title) + len(stem))
        photo_used = False
        base_rgba: Image.Image | None = None
        if background_image_path and Path(background_image_path).exists():
            base_rgba = _compose_photo_background(Path(background_image_path), width, height, c1, accent)
            photo_used = base_rgba is not None

        if base_rgba is None:
            base_rgba = _draw_gradient_bg(width, height, c1, c2).convert("RGBA")
            draw_bg = ImageDraw.Draw(base_rgba, "RGBA")
            _draw_subtle_grid(draw_bg, width, height, accent, step=max(56, min(width, height) // 11))
            # Ambient depth particles (bokeh + stars)
            for i in range(85):
                sx = rng.randint(0, width)
                sy = rng.randint(0, height)
                sr = rng.randint(1, 3) if i % 7 else rng.randint(4, 7)
                alpha = rng.randint(55, 195) if sr <= 3 else rng.randint(18, 42)
                col = accent if (i % 9 == 0) else (226, 232, 240)
                draw_bg.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(col[0], col[1], col[2], alpha))

            _draw_template_visual(
                img=base_rgba,
                draw=draw_bg,
                width=width,
                height=height,
                template=template,
                title=title,
                overlay_text=overlay_text,
                keywords=resolved_keywords,
                stat=resolved_stat,
                scene_number=scene_number,
                accent=accent,
                accent2=accent2,
                rng=rng,
            )
        else:
            # Photo mode: clean punchy headline banner instead of burying the photo under diagrams
            draw_photo = ImageDraw.Draw(base_rgba, "RGBA")
            if resolved_stat and template == "key_stat_card":
                f_stat = _load_font(max(44, height // 7), bold=True)
                draw_photo.rounded_rectangle(
                    [int(width * 0.06), int(height * 0.50), int(width * 0.42), int(height * 0.68)],
                    radius=18,
                    fill=(2, 6, 23, 215),
                    outline=accent2,
                    width=3,
                )
                draw_photo.text((int(width * 0.24), int(height * 0.59)), resolved_stat[0].upper()[:12], fill=accent2, font=f_stat, anchor="mm")
            else:
                f_over = _load_font(max(26, height // 17), bold=True)
                headline_wrap = textwrap.fill(textwrap.shorten(title, width=44, placeholder="…"), width=28)
                draw_photo.multiline_text(
                    (int(width * 0.06) + 2, int(height * 0.61) + 3),
                    headline_wrap,
                    fill=(0, 0, 0, 200),
                    font=f_over,
                    anchor="lm",
                    spacing=6,
                )
                draw_photo.multiline_text(
                    (int(width * 0.06), int(height * 0.61)),
                    headline_wrap,
                    fill=(255, 255, 255, 255),
                    font=f_over,
                    anchor="lm",
                    spacing=6,
                )

        draw = ImageDraw.Draw(base_rgba, "RGBA")
        if not minimal_text:
            _draw_corner_hud(draw, width, height, accent)
            _draw_top_badge(draw, width, height, category, scene_number, accent, beat_label=beat_label)

        if minimal_text:
            # Clean cinematic visual: zero cluttered plates/badges/paragraphs
            pass
        elif not reserve_caption_zone:
            # Lower-third caption plate (used when burned-in ASS kinetic captions are disabled)
            plate_top = int(height * 0.72)
            draw.rectangle([0, plate_top, width, height], fill=(2, 6, 23, 212))
            draw.line([(0, plate_top), (width, plate_top)], fill=(accent[0], accent[1], accent[2], 210), width=3)

            f_title = _load_font(max(22, height // 21), bold=True)
            f_sub = _load_font(max(15, height // 36), bold=False)
            wrapped_title = textwrap.shorten(title, width=48, placeholder="…")
            draw.text((width // 2, int(height * 0.79)), wrapped_title, fill=(248, 250, 252), font=f_title, anchor="mm")

            caption = textwrap.fill(overlay_text or visual_prompt[:110], width=62)
            draw.multiline_text(
                (width // 2, int(height * 0.89)),
                caption,
                fill=(203, 213, 225),
                font=f_sub,
                anchor="mm",
                align="center",
                spacing=6,
            )
        elif template != "hero_hook" and not photo_used:
            # Clean minimal headline just above the kinetic caption zone (keeps lower 26% free!)
            f_head = _load_font(max(20, height // 23), bold=True)
            wrapped_head = textwrap.shorten(title, width=44, placeholder="…")
            draw.text((width // 2 + 2, int(height * 0.72) + 2), wrapped_head, fill=(0, 0, 0, 180), font=f_head, anchor="mm")
            draw.text((width // 2, int(height * 0.72)), wrapped_head, fill=(248, 250, 252), font=f_head, anchor="mm")

        if attribution and not minimal_text:
            f_attr = _load_font(max(10, height // 66), bold=False)
            draw.text(
                (width - int(width * 0.045), height - int(height * 0.032)),
                textwrap.shorten(attribution, width=54, placeholder="…"),
                fill=(226, 232, 240, 160),
                font=f_attr,
                anchor="rm",
            )

        base_rgba.convert("RGB").save(png_path, format="PNG", optimize=True)
        return VisualAssetResult(
            file_path=png_path,
            svg_path=svg_path,
            asset_type=template,
            mime_type="image/png",
            width=width,
            height=height,
            source=(
                "Wikimedia Commons + LocalGraphicsProvider composite"
                if photo_used
                else "LocalGraphicsProvider (programmatic motion-graphic PNG + SVG)"
            ),
            license="Creative Commons / Public Domain (composite)" if photo_used else "Original / Local (Zero-Cost CC0)",
            attribution=attribution or "Generated locally with no paid API or external copyrighted asset.",
            is_mock=False,
        )

    def generate_thumbnail(
        self,
        output_path: Path,
        title: str,
        subtitle: str,
        category: str,
        accent_color: str = "#f59e0b",
    ) -> VisualAssetResult:
        width, height = 1280, 720
        output_path.parent.mkdir(parents=True, exist_ok=True)
        c1, c2, accent, accent2 = _theme_palette(category, accent_color)
        img = _draw_gradient_bg(width, height, c1, c2).convert("RGBA")
        draw = ImageDraw.Draw(img, "RGBA")

        rng = random.Random(42)
        for _ in range(130):
            sx, sy = rng.randint(0, width), rng.randint(0, height)
            sr = rng.randint(1, 3)
            draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(241, 245, 249, rng.randint(80, 220)))

        # Focal glowing graphic on right side
        cx, cy = int(width * 0.76), height // 2
        _draw_radial_glow(img, cx, cy, 240, accent2, strength=105)
        _draw_radial_glow(img, cx, cy, 175, accent, strength=90)
        draw = ImageDraw.Draw(img, "RGBA")
        draw.ellipse([cx - 210, cy - 68, cx + 210, cy + 68], outline=(accent2[0], accent2[1], accent2[2], 235), width=16)
        draw.ellipse([cx - 122, cy - 122, cx + 122, cy + 122], outline=(251, 191, 36, 235), width=6)
        draw.ellipse([cx - 110, cy - 110, cx + 110, cy + 110], fill=(2, 6, 23, 255))

        # Bold left-aligned high-contrast title
        f_cat = _load_font(26, bold=True)
        f_title = _load_font(68, bold=True)
        f_sub = _load_font(30, bold=False)

        draw.rounded_rectangle([72, 118, 72 + max(180, len(category) * 18 + 36), 166], radius=24, fill=(accent2[0], accent2[1], accent2[2], 235))
        draw.text((92, 142), category.upper()[:22], fill=(2, 6, 23), font=f_cat, anchor="lm")
        wrapped = textwrap.wrap(title.upper(), width=15)[:3]
        y = 210
        for line in wrapped:
            draw.text((75, y + 4), line, fill=(0, 0, 0, 210), font=f_title)
            draw.text((72, y), line, fill=(255, 255, 255), font=f_title)
            y += 84
        draw.text((72, min(height - 86, y + 26)), textwrap.shorten(subtitle, width=38), fill=(226, 232, 240), font=f_sub)

        img.convert("RGB").save(output_path, format="PNG")
        return VisualAssetResult(
            file_path=output_path,
            svg_path=None,
            asset_type="thumbnail",
            mime_type="image/png",
            width=width,
            height=height,
            source="LocalGraphicsProvider (1280x720 Thumbnail PNG)",
            license="Original / Local (Zero-Cost CC0)",
            is_mock=False,
        )


class MockImageProvider(LocalGraphicsProvider):
    """Lightweight mock alias clearly tagged as mock for unit/CI tests."""

    provider_name = "mock"
    execution_mode = "mock"

    def generate_scene_visual(self, **kwargs: Any) -> VisualAssetResult:
        res = super().generate_scene_visual(**kwargs)
        res.is_mock = True
        return res


class _DisabledImageProvider(ImageGenerationProvider):
    requires_api_key = True

    def __init__(self, provider_name: str, display_name: str, mode: str = "paid") -> None:
        self.provider_name = provider_name
        self.display_name = display_name
        self.execution_mode = mode  # type: ignore[assignment]
        self.requires_api_key = mode == "paid"

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=False,
            model_available=False,
            message=f"{self.display_name} is disabled by default.",
        )

    def estimate_cost(self, units: float = 1.0, model_name: str = "") -> CostEstimate:
        return CostEstimate(
            provider_name=self.provider_name,
            model_name=model_name,
            execution_mode=self.execution_mode,
            estimated_usd=0.04 * units if self.execution_mode == "paid" else 0.0,
            units=units,
            unit_label="image",
        )

    def generate_scene_visual(self, **kwargs: Any) -> VisualAssetResult:
        raise PaidProviderDisabledError(f"Image provider '{self.provider_name}' is disabled.")

    def generate_thumbnail(self, **kwargs: Any) -> VisualAssetResult:
        raise PaidProviderDisabledError(f"Image provider '{self.provider_name}' is disabled.")


def ComfyUIProvider() -> ImageGenerationProvider:
    return _DisabledImageProvider("comfyui", "ComfyUI (Optional Local)", mode="local")


def OpenAIImageProvider() -> ImageGenerationProvider:
    return _DisabledImageProvider("openai_image", "OpenAI Image Generation", mode="paid")
