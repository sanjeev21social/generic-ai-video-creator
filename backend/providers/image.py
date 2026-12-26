"""Zero-cost local graphics provider (SVG diagrams + Pillow PNGs + thumbnails)."""

import html
import math
from pathlib import Path
import random
import textwrap
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from backend.providers.cost_guard import PaidProviderDisabledError
from backend.providers.interfaces import (
    CostEstimate,
    ImageGenerationProvider,
    ProviderHealth,
    VisualAssetResult,
)


def _hex_to_rgb(hex_color: str, default: tuple[int, int, int] = (99, 102, 241)) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    if len(cleaned) != 6:
        return default
    try:
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    except ValueError:
        return default


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        # macOS
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        # Windows
        "C:\\Windows\\Fonts\\segoeuib.ttf" if bold else "C:\\Windows\\Fonts\\segoeui.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf" if bold else "C:\\Windows\\Fonts\\arial.ttf",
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


def _theme_colors(category: str, accent_hex: str) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    low = category.lower()
    if any(k in low for k in ("space", "science", "physics", "astronomy")):
        return (6, 10, 28), (18, 28, 68), _hex_to_rgb(accent_hex, (99, 102, 241))
    if any(k in low for k in ("history", "mythology", "culture")):
        return (26, 16, 12), (58, 34, 20), _hex_to_rgb("#d97706")
    if any(k in low for k in ("nature", "wildlife", "geography")):
        return (6, 24, 20), (14, 52, 42), _hex_to_rgb("#10b981")
    if any(k in low for k in ("business", "finance", "tech", "ai")):
        return (10, 15, 30), (20, 34, 62), _hex_to_rgb("#38bdf8")
    return (12, 16, 32), (28, 36, 68), _hex_to_rgb(accent_hex, (129, 140, 248))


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

    if asset_type == "infographic_chart":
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
    elif asset_type == "timeline":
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
        # Animated-style orbital / black hole / diagram motif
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


class LocalGraphicsProvider(ImageGenerationProvider):
    """Generates real SVG diagrams, PNG visual frames, and 1280x720 thumbnails locally."""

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
            message="LocalGraphicsProvider ready (Pillow + SVG programmatic renderer).",
        )

    def _draw_gradient(self, width: int, height: int, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
        img = Image.new("RGB", (width, height), c1)
        draw = ImageDraw.Draw(img)
        for y in range(height):
            t = y / max(1, height - 1)
            r = int(c1[0] + (c2[0] - c1[0]) * t)
            g = int(c1[1] + (c2[1] - c1[1]) * t)
            b = int(c1[2] + (c2[2] - c1[2]) * t)
            draw.line([(0, y), (width, y)], fill=(r, g, b))
        return img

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
    ) -> VisualAssetResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        svg_path = output_dir / f"scene_{scene_number:03d}.svg"
        png_path = output_dir / f"scene_{scene_number:03d}.png"

        svg_content = _build_svg(
            width, height, scene_number, title, overlay_text, asset_type, category, accent_color
        )
        svg_path.write_text(svg_content, encoding="utf-8")

        c1, c2, accent = _theme_colors(category, accent_color)
        img = self._draw_gradient(width, height, c1, c2)
        draw = ImageDraw.Draw(img, "RGBA")

        rng = random.Random(scene_number * 131 + len(title))
        # Subtle procedural starfield / particle backdrop
        for _ in range(95):
            sx = rng.randint(0, width)
            sy = rng.randint(0, height)
            sr = rng.randint(1, 3)
            alpha = rng.randint(70, 210)
            draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(226, 232, 240, alpha))

        cx, cy = width // 2, int(height * 0.44)
        base_r = int(min(width, height) * 0.22)

        # Ambient glow rings
        for ring in range(4, 0, -1):
            rr = int(base_r * (1.0 + ring * 0.22))
            draw.ellipse(
                [cx - rr, cy - rr, cx + rr, cy + rr],
                fill=(accent[0], accent[1], accent[2], 14),
            )

        if asset_type == "infographic_chart":
            vals = [0.32, 0.54, 0.78, 0.62, 0.90]
            bar_w = max(36, int(width * 0.08))
            gap = max(18, int(width * 0.04))
            total_w = len(vals) * bar_w + (len(vals) - 1) * gap
            start_x = cx - total_w // 2
            base_y = int(height * 0.66)
            for i, v in enumerate(vals):
                bh = int(height * 0.34 * v)
                bx = start_x + i * (bar_w + gap)
                draw.rounded_rectangle(
                    [bx, base_y - bh, bx + bar_w, base_y],
                    radius=10,
                    fill=(accent[0], accent[1], accent[2], 150 + i * 20),
                    outline=(248, 250, 252, 160),
                    width=2,
                )
        elif asset_type == "timeline":
            ly = cy
            x0, x1 = int(width * 0.16), int(width * 0.84)
            draw.line([(x0, ly), (x1, ly)], fill=(148, 163, 184, 220), width=5)
            f_node = _load_font(max(18, height // 32), bold=True)
            for i in range(4):
                nx = int(x0 + (x1 - x0) * (i / 3.0))
                nr = max(20, height // 24)
                draw.ellipse([nx - nr, ly - nr, nx + nr, ly + nr], fill=accent, outline=(255, 255, 255, 220), width=3)
                draw.text((nx, ly), str(i + 1), fill="white", font=f_node, anchor="mm")
        else:
            # Dramatic documentary focal diagram (accretion rings / orbital geometry)
            for k in range(3):
                rx = int(base_r * (1.45 - k * 0.22))
                ry = int(base_r * (0.48 - k * 0.08))
                color = (245, 158, 11, 180 - k * 35) if k == 0 else (accent[0], accent[1], accent[2], 190 - k * 25)
                draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=color, width=max(4, 10 - k * 3))
            core_r = int(base_r * 0.46)
            draw.ellipse(
                [cx - core_r - 6, cy - core_r - 6, cx + core_r + 6, cy + core_r + 6],
                outline=(251, 191, 36, 210),
                width=4,
            )
            draw.ellipse([cx - core_r, cy - core_r, cx + core_r, cy + core_r], fill=(2, 6, 23, 255))

            # Orbital markers
            for i in range(6):
                angle = (math.pi * 2 * i) / 6 + scene_number * 0.35
                mx = int(cx + math.cos(angle) * base_r * 1.18)
                my = int(cy + math.sin(angle) * base_r * 0.40)
                draw.ellipse([mx - 5, my - 5, mx + 5, my + 5], fill=(248, 250, 252, 220))

        # Top pill badge
        f_badge = _load_font(max(14, height // 40), bold=True)
        badge_text = f"{category.upper()}  •  SCENE {scene_number:02d}"
        draw.rounded_rectangle(
            [int(width * 0.05), int(height * 0.05), int(width * 0.05) + len(badge_text) * max(9, height // 66) + 28, int(height * 0.05) + max(32, height // 20)],
            radius=16,
            fill=(15, 23, 42, 200),
            outline=(accent[0], accent[1], accent[2], 160),
            width=2,
        )
        draw.text(
            (int(width * 0.05) + 16, int(height * 0.05) + max(16, height // 40)),
            badge_text,
            fill=(226, 232, 240),
            font=f_badge,
            anchor="lm",
        )

        # Lower-third caption plate
        plate_top = int(height * 0.72)
        draw.rectangle([0, plate_top, width, height], fill=(2, 6, 23, 210))
        draw.line([(0, plate_top), (width, plate_top)], fill=(accent[0], accent[1], accent[2], 190), width=3)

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

        img.save(png_path, format="PNG")
        return VisualAssetResult(
            file_path=png_path,
            svg_path=svg_path,
            asset_type=asset_type,
            mime_type="image/png",
            width=width,
            height=height,
            source="LocalGraphicsProvider (programmatic SVG + Pillow PNG)",
            license="Original / Local (Zero-Cost CC0)",
            attribution="Generated locally with no paid API or external copyrighted asset.",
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
        c1, c2, accent = _theme_colors(category, accent_color)
        img = self._draw_gradient(width, height, c1, c2)
        draw = ImageDraw.Draw(img, "RGBA")

        rng = random.Random(42)
        for _ in range(130):
            sx, sy = rng.randint(0, width), rng.randint(0, height)
            sr = rng.randint(1, 3)
            draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(241, 245, 249, rng.randint(80, 220)))

        # Focal black-hole / glowing orb graphic on right side
        cx, cy = int(width * 0.76), height // 2
        for ring in range(5, 0, -1):
            rr = 110 + ring * 26
            draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(accent[0], accent[1], accent[2], 20))
        draw.ellipse([cx - 210, cy - 68, cx + 210, cy + 68], outline=(245, 158, 11, 225), width=16)
        draw.ellipse([cx - 122, cy - 122, cx + 122, cy + 122], outline=(251, 191, 36, 230), width=6)
        draw.ellipse([cx - 110, cy - 110, cx + 110, cy + 110], fill=(2, 6, 23, 255))

        # Bold left-aligned title
        f_cat = _load_font(26, bold=True)
        f_title = _load_font(68, bold=True)
        f_sub = _load_font(30, bold=False)

        draw.text((72, 130), category.upper(), fill=(251, 191, 36), font=f_cat)
        wrapped = textwrap.wrap(title.upper(), width=15)[:3]
        y = 200
        for line in wrapped:
            draw.text((72, y), line, fill=(255, 255, 255), font=f_title)
            y += 82
        draw.text((72, min(height - 90, y + 28)), textwrap.shorten(subtitle, width=38), fill=(203, 213, 225), font=f_sub)

        img.save(output_path, format="PNG")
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
