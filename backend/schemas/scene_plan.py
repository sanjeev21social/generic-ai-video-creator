"""Validated structured scene plan schema for Remotion & optional Manim motion graphics.

Security rule: LLMs NEVER emit executable code. Every scene maps strictly to a
predefined, validated template name, camera preset, background style, and transition.
"""

from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator

TemplateName = Literal[
    "space_astronomy",
    "planetary_system",
    "black_hole",
    "science_diagram",
    "equation_graph",
    "historical_timeline",
    "human_biology",
    "geography",
    "technology",
    "general_educational",
]

CameraMovement = Literal[
    "static",
    "push_in",
    "pull_out",
    "pan_left",
    "pan_right",
    "orbit_drift",
    "tilt_up",
]

TransitionType = Literal[
    "fade",
    "slide_left",
    "slide_right",
    "zoom_in",
    "wipe",
    "none",
]

BackgroundStyle = Literal[
    "deep_space",
    "nebula_cosmic",
    "obsidian_gold",
    "emerald_earth",
    "cyber_grid",
    "bio_slate",
    "clean_studio",
]

ALLOWED_TEMPLATES: tuple[str, ...] = (
    "space_astronomy",
    "planetary_system",
    "black_hole",
    "science_diagram",
    "equation_graph",
    "historical_timeline",
    "human_biology",
    "geography",
    "technology",
    "general_educational",
)

MANIM_COMPATIBLE_TEMPLATES: frozenset[str] = frozenset(
    {"black_hole", "science_diagram", "equation_graph"}
)


class SceneObjectSpec(BaseModel):
    id: str = Field(default="obj_1", max_length=64)
    kind: str = Field(default="body", max_length=48)
    label: str = Field(default="", max_length=80)
    color: str = Field(default="#38bdf8", max_length=24)
    size: float = Field(default=1.0, ge=0.2, le=4.0)
    position: tuple[float, float] = (0.5, 0.5)
    properties: dict[str, Any] = Field(default_factory=dict)


class MovementSpec(BaseModel):
    target: str = Field(default="primary", max_length=64)
    action: Literal[
        "rotate",
        "orbit",
        "pulse",
        "float",
        "slide_in",
        "scale_up",
        "flow",
        "draw",
    ] = "float"
    speed: float = Field(default=1.0, ge=0.1, le=5.0)
    from_value: float = 0.0
    to_value: float = 1.0


class TextOverlaySpec(BaseModel):
    text: str = Field(..., min_length=1, max_length=160)
    role: Literal["title", "label", "callout", "stat", "equation", "caption"] = "label"
    start_sec: float = Field(default=0.0, ge=0.0)
    duration_sec: float | None = Field(default=None, ge=0.5)
    position: Literal["top", "center", "left", "right", "bottom", "orbit"] = "top"
    color: str = Field(default="#f8fafc", max_length=24)


class StructuredSceneSpec(BaseModel):
    """Complete validated instruction set for one animated scene."""

    scene_id: str = Field(..., min_length=1, max_length=48)
    scene_number: int = Field(..., ge=1)
    duration_sec: float = Field(..., ge=2.0, le=300.0)
    narration_text: str = Field(default="", max_length=4000)
    visual_description: str = Field(default="", max_length=600)
    animation_type: TemplateName = "general_educational"
    title: str = Field(default="", max_length=120)
    objects: list[SceneObjectSpec] = Field(default_factory=list)
    movements: list[MovementSpec] = Field(default_factory=list)
    camera_movement: CameraMovement = "push_in"
    text_overlays: list[TextOverlaySpec] = Field(default_factory=list)
    background_style: BackgroundStyle = "deep_space"
    transition: TransitionType = "fade"
    asset_requirements: list[str] = Field(default_factory=list)
    engine_hint: Literal["remotion", "manim_optional"] = "remotion"
    # Optional rich fields consumed directly by Remotion templates
    data_points: list[dict[str, Any]] = Field(default_factory=list)
    equation: str = ""
    audio_path: str | None = None

    @field_validator("animation_type", mode="before")
    @classmethod
    def _coerce_template(cls, value: Any) -> str:
        low = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
        if low in ALLOWED_TEMPLATES:
            return low
        aliases = {
            "blackhole": "black_hole",
            "black_holes": "black_hole",
            "accretion_disk": "black_hole",
            "event_horizon": "black_hole",
            "gravitational_lensing": "black_hole",
            "planets": "planetary_system",
            "solar_system": "planetary_system",
            "orbit": "planetary_system",
            "space": "space_astronomy",
            "universe": "space_astronomy",
            "galaxy": "space_astronomy",
            "cosmos": "space_astronomy",
            "timeline": "historical_timeline",
            "history": "historical_timeline",
            "biology": "human_biology",
            "anatomy": "human_biology",
            "cell": "human_biology",
            "map": "geography",
            "earth": "geography",
            "tech": "technology",
            "ai": "technology",
            "network": "technology",
            "math": "equation_graph",
            "equation": "equation_graph",
            "graph": "equation_graph",
            "chart": "general_educational",
            "infographic": "general_educational",
            "diagram": "science_diagram",
            "physics": "science_diagram",
            "scientific": "science_diagram",
        }
        for key, mapped in aliases.items():
            if key in low:
                return mapped
        return "general_educational"

    @field_validator("camera_movement", mode="before")
    @classmethod
    def _coerce_camera(cls, value: Any) -> str:
        low = str(value or "").strip().lower().replace("-", "_")
        valid = {"static", "push_in", "pull_out", "pan_left", "pan_right", "orbit_drift", "tilt_up"}
        if low in valid:
            return low
        if "zoom_out" in low or "pull" in low:
            return "pull_out"
        if "pan_left" in low:
            return "pan_left"
        if "pan_right" in low:
            return "pan_right"
        if "orbit" in low or "drift" in low:
            return "orbit_drift"
        if "tilt" in low or "up" in low:
            return "tilt_up"
        return "push_in"

    @field_validator("transition", mode="before")
    @classmethod
    def _coerce_transition(cls, value: Any) -> str:
        low = str(value or "").strip().lower().replace("-", "_")
        valid = {"fade", "slide_left", "slide_right", "zoom_in", "wipe", "none"}
        if low in valid:
            return low
        if "slideleft" in low:
            return "slide_left"
        if "slideright" in low:
            return "slide_right"
        if "wipe" in low:
            return "wipe"
        if "zoom" in low:
            return "zoom_in"
        return "fade"

    @field_validator("background_style", mode="before")
    @classmethod
    def _coerce_bg(cls, value: Any) -> str:
        low = str(value or "").strip().lower().replace("-", "_")
        valid = {
            "deep_space",
            "nebula_cosmic",
            "obsidian_gold",
            "emerald_earth",
            "cyber_grid",
            "bio_slate",
            "clean_studio",
        }
        return low if low in valid else "deep_space"


class ScenePlanDocument(BaseModel):
    """Top-level JSON passed directly as Remotion inputProps."""

    topic: str
    category: str = "Education"
    language: str = "English"
    aspect_ratio: Literal["16:9", "9:16", "1:1"] = "16:9"
    width: int = 1280
    height: int = 720
    fps: int = 24
    music_enabled: bool = True
    music_path: str | None = None
    accent_color: str = "#38bdf8"
    secondary_color: str = "#f59e0b"
    subtitles: list[dict[str, Any]] = Field(default_factory=list)
    scenes: list[StructuredSceneSpec] = Field(default_factory=list)


def select_template_for_content(
    topic: str,
    category: str,
    scene_title: str,
    narration: str,
    scene_index: int,
) -> tuple[TemplateName, BackgroundStyle]:
    """Deterministically select a fitting animated template and palette for ANY topic/category."""
    combined = f"{topic} {category} {scene_title} {narration}".lower()

    if any(k in combined for k in ("black hole", "event horizon", "accretion disk", "singularity", "hawking", "gravitational lens")):
        return "black_hole", "deep_space"
    if any(k in combined for k in ("solar system", "planet", "orbit", "exoplanet", "jupiter", "mars", "moon", "earth orbit")):
        return "planetary_system", "deep_space"
    if any(k in combined for k in ("timeline", "century", "era", "ancient", "empire", "history", "founded", "war ", "revolution")):
        return "historical_timeline", "obsidian_gold"
    if any(k in combined for k in ("dna", "cell", "brain", "neuron", "heart", "blood", "biology", "organ", "immune", "human body")):
        return "human_biology", "bio_slate"
    if any(k in combined for k in ("continent", "ocean", "climate", "mountain", "river", "geography", "latitude", "equator", "tectonic")):
        return "geography", "emerald_earth"
    if any(k in combined for k in ("algorithm", "neural network", "ai ", "artificial intelligence", "software", "chip", "cpu", "blockchain", "cyber", "internet", "technology")):
        return "technology", "cyber_grid"
    if any(k in combined for k in ("equation", "formula", "e=mc", "calculus", "gravity law", "relativity", "wave function", "math", "theorem", "curve")):
        return "equation_graph", "deep_space"
    if any(k in combined for k in ("universe", "galaxy", "big bang", "nebula", "star", "cosmos", "space", "astronomy", "light-year")):
        cycle: list[TemplateName] = ["space_astronomy", "planetary_system", "science_diagram", "equation_graph"]
        return cycle[scene_index % len(cycle)], "nebula_cosmic"
    if any(k in combined for k in ("force", "atom", "electron", "quantum", "energy", "physics", "chemistry", "molecule", "experiment", "science")):
        return "science_diagram", "deep_space"
    return "general_educational", "clean_studio"


def build_fallback_scene_spec(
    scene_number: int,
    duration_sec: float,
    title: str,
    narration: str,
    topic: str,
    category: str,
    keywords: list[str] | None = None,
) -> StructuredSceneSpec:
    """Create a rich, validated StructuredSceneSpec without relying on fragile LLM JSON."""
    template, bg = select_template_for_content(topic, category, title, narration, scene_number - 1)
    cameras: list[CameraMovement] = ["push_in", "orbit_drift", "pull_out", "pan_right", "pan_left", "tilt_up"]
    transitions: list[TransitionType] = ["fade", "slide_left", "zoom_in", "wipe", "slide_right"]
    kws = [k for k in (keywords or []) if k][:5]

    objects: list[SceneObjectSpec] = [
        SceneObjectSpec(
            id=f"primary_{scene_number}",
            kind=template,
            label=title[:60],
            color="#38bdf8" if bg != "obsidian_gold" else "#f59e0b",
            size=1.0,
            position=(0.5, 0.48),
        )
    ]
    for i, kw in enumerate(kws[:4]):
        objects.append(
            SceneObjectSpec(
                id=f"label_{scene_number}_{i}",
                kind="label_node",
                label=kw[:40],
                color="#fbbf24" if i % 2 else "#38bdf8",
                size=0.8,
                position=(0.2 + i * 0.2, 0.72 if i % 2 else 0.28),
            )
        )

    movements: list[MovementSpec] = [
        MovementSpec(target="primary", action="rotate", speed=1.0),
        MovementSpec(target="orbiters", action="orbit", speed=0.85),
        MovementSpec(target="labels", action="slide_in", speed=1.0),
    ]

    overlays: list[TextOverlaySpec] = [
        TextOverlaySpec(text=title[:80] or topic[:80], role="title", start_sec=0.0, position="top"),
    ]
    for i, kw in enumerate(kws[:3]):
        overlays.append(
            TextOverlaySpec(
                text=kw[:50],
                role="label",
                start_sec=round(min(duration_sec * 0.65, 1.0 + i * max(1.2, duration_sec * 0.2)), 2),
                position="left" if i % 2 == 0 else "right",
                color="#38bdf8" if i % 2 == 0 else "#fbbf24",
            )
        )

    data_points = [
        {"label": kw[:18], "value": 40 + ((i * 23 + scene_number * 11) % 58)}
        for i, kw in enumerate(kws[:5])
    ]
    equation = ""
    if template == "equation_graph":
        if "black hole" in f"{topic} {title}".lower() or "horizon" in narration.lower():
            equation = "Rs = 2GM / c²"
        elif "energy" in narration.lower() or "relativity" in narration.lower():
            equation = "E = mc²"
        else:
            equation = "F = G · (m₁m₂) / r²"

    return StructuredSceneSpec(
        scene_id=f"scene_{scene_number:03d}",
        scene_number=scene_number,
        duration_sec=max(2.0, round(float(duration_sec), 3)),
        narration_text=narration,
        visual_description=f"Animated {template.replace('_', ' ')} explaining '{title}' for '{topic}' ({category}).",
        animation_type=template,
        title=title[:100] or topic[:100],
        objects=objects,
        movements=movements,
        camera_movement=cameras[(scene_number - 1) % len(cameras)],
        text_overlays=overlays,
        background_style=bg,
        transition=transitions[(scene_number - 1) % len(transitions)],
        asset_requirements=["procedural_svg", "tts_audio", "subtitles"],
        engine_hint="manim_optional" if template in MANIM_COMPATIBLE_TEMPLATES else "remotion",
        data_points=data_points,
        equation=equation,
    )
