"""Optional Manim Community scientific animation provider.

Security rule: NEVER executes arbitrary LLM-generated Python code.
Only dispatches strictly predefined, audited Manim Community scene templates for
physics demonstrations, gravitational fields, spacetime curvature, and equations.
"""

from pathlib import Path
import shutil
import subprocess
from typing import Literal

from backend.providers.interfaces import BaseProvider, ProviderHealth

ManimTemplate = Literal[
    "spacetime_curvature",
    "gravitational_field",
    "equation_reveal",
]

# Predefined, safe, audited Manim Community scripts (parameterized only by safe titles/labels)
_MANIM_TEMPLATES: dict[str, str] = {
    "spacetime_curvature": '''from manim import *

class GeneratedScene(ThreeDScene):
    def construct(self):
        self.set_camera_orientation(phi=65 * DEGREES, theta=-45 * DEGREES)
        title = Text({title_repr}, font_size=34, color=WHITE).to_edge(UP)
        self.add_fixed_in_frame_mobjects(title)
        grid = Surface(
            lambda u, v: np.array([u, v, -1.8 / (0.35 + u*u + v*v)]),
            u_range=[-3.2, 3.2],
            v_range=[-3.2, 3.2],
            resolution=(24, 24),
        )
        grid.set_style(fill_opacity=0.35, stroke_color=BLUE_B, stroke_width=1.2)
        core = Sphere(radius=0.38, color=BLACK).move_to([0, 0, -1.6])
        self.play(Write(title), Create(grid), FadeIn(core), run_time=2.5)
        self.begin_ambient_camera_rotation(rate=0.25)
        self.wait({wait_sec})
        self.stop_ambient_camera_rotation()
''',
    "gravitational_field": '''from manim import *

class GeneratedScene(Scene):
    def construct(self):
        title = Text({title_repr}, font_size=36, color=YELLOW).to_edge(UP)
        func = lambda pos: -1.8 * pos / (np.linalg.norm(pos)**2 + 0.5)
        field = ArrowVectorField(func, x_range=[-5, 5, 1], y_range=[-3, 3, 1], color=BLUE_B)
        mass = Circle(radius=0.55, color=YELLOW, fill_color=BLACK, fill_opacity=1.0)
        label = Text("Event Horizon", font_size=22, color=BLUE_A).next_to(mass, DOWN)
        self.play(Write(title), FadeIn(mass), FadeIn(label), run_time=1.5)
        self.play(Create(field), run_time=2.0)
        self.wait({wait_sec})
''',
    "equation_reveal": '''from manim import *

class GeneratedScene(Scene):
    def construct(self):
        title = Text({title_repr}, font_size=36, color=WHITE).to_edge(UP)
        eq = Text({eq_repr}, font_size=52, color=YELLOW)
        box = SurroundingRectangle(eq, color=BLUE_B, buff=0.35)
        self.play(Write(title), run_time=1.2)
        self.play(Write(eq), Create(box), run_time=2.0)
        self.wait({wait_sec})
''',
}


class OptionalManimProvider(BaseProvider):
    """Optional scientific animation adapter; gracefully reports unavailable when Manim isn't installed."""

    capability = "scientific_animation"
    provider_name = "manim_optional"
    execution_mode = "local"
    requires_api_key = False

    def is_available(self) -> bool:
        return bool(shutil.which("manim"))

    def health_check(self) -> ProviderHealth:
        ok = self.is_available()
        return ProviderHealth(
            provider_name=self.provider_name,
            capability=self.capability,
            execution_mode=self.execution_mode,
            available=ok,
            model_available=ok,
            message=(
                "Manim Community available for optional scientific/math animations."
                if ok
                else "Manim Community not installed (optional). Remotion remains the primary motion-graphics engine."
            ),
            details={"manim_found": ok, "templates": sorted(_MANIM_TEMPLATES.keys())},
        )

    def render_template(
        self,
        template: ManimTemplate,
        title: str,
        output_path: Path,
        work_dir: Path,
        duration_sec: float = 8.0,
        equation: str = "Rs = 2GM / c^2",
        quality_flag: str = "-ql",
    ) -> Path | None:
        """Render one predefined Manim template to MP4. Returns None if Manim is not installed."""
        if not self.is_available() or template not in _MANIM_TEMPLATES:
            return None

        work_dir.mkdir(parents=True, exist_ok=True)
        script_path = work_dir / f"manim_{template}.py"
        wait_sec = max(1.0, round(duration_sec - 3.5, 2))
        code = _MANIM_TEMPLATES[template].format(
            title_repr=repr(title[:60]),
            eq_repr=repr(equation[:60]),
            wait_sec=wait_sec,
        )
        script_path.write_text(code, encoding="utf-8")

        cmd = [
            "manim",
            quality_flag,
            "--format=mp4",
            "--media_dir",
            str(work_dir / "media"),
            "-o",
            output_path.name,
            str(script_path),
            "GeneratedScene",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=300)
        if res.returncode != 0:
            return None

        for candidate in (work_dir / "media").rglob(output_path.name):
            output_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(candidate, output_path)
            return output_path
        return None
