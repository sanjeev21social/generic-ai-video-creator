export type TemplateName =
  | 'space_astronomy'
  | 'planetary_system'
  | 'black_hole'
  | 'science_diagram'
  | 'equation_graph'
  | 'historical_timeline'
  | 'human_biology'
  | 'geography'
  | 'technology'
  | 'general_educational';

export type CameraMovement =
  | 'static'
  | 'push_in'
  | 'pull_out'
  | 'pan_left'
  | 'pan_right'
  | 'orbit_drift'
  | 'tilt_up';

export type TransitionType =
  | 'fade'
  | 'slide_left'
  | 'slide_right'
  | 'zoom_in'
  | 'wipe'
  | 'none';

export type BackgroundStyle =
  | 'deep_space'
  | 'nebula_cosmic'
  | 'obsidian_gold'
  | 'emerald_earth'
  | 'cyber_grid'
  | 'bio_slate'
  | 'clean_studio';

export interface SceneObjectSpec {
  id: string;
  kind: string;
  label: string;
  color: string;
  size: number;
  position: [number, number];
  properties?: Record<string, unknown>;
}

export interface MovementSpec {
  target: string;
  action: 'rotate' | 'orbit' | 'pulse' | 'float' | 'slide_in' | 'scale_up' | 'flow' | 'draw';
  speed: number;
  from_value?: number;
  to_value?: number;
}

export interface TextOverlaySpec {
  text: string;
  role: 'title' | 'label' | 'callout' | 'stat' | 'equation' | 'caption';
  start_sec: number;
  duration_sec?: number | null;
  position: 'top' | 'center' | 'left' | 'right' | 'bottom' | 'orbit';
  color?: string;
}

export interface SubtitleCueSpec {
  start_sec: number;
  end_sec: number;
  text: string;
}

export interface StructuredSceneSpec {
  scene_id: string;
  scene_number: number;
  duration_sec: number;
  narration_text: string;
  visual_description: string;
  animation_type: TemplateName;
  title: string;
  objects: SceneObjectSpec[];
  movements: MovementSpec[];
  camera_movement: CameraMovement;
  text_overlays: TextOverlaySpec[];
  background_style: BackgroundStyle;
  transition: TransitionType;
  asset_requirements: string[];
  engine_hint?: 'remotion' | 'manim_optional';
  data_points?: Array<{label: string; value: number}>;
  equation?: string;
  audio_path?: string | null;
}

export interface ScenePlanDocument extends Record<string, unknown> {
  topic: string;
  category: string;
  language: string;
  aspect_ratio: '16:9' | '9:16' | '1:1';
  width: number;
  height: number;
  fps: number;
  music_enabled: boolean;
  music_path?: string | null;
  accent_color: string;
  secondary_color: string;
  subtitles: SubtitleCueSpec[];
  scenes: StructuredSceneSpec[];
}

export interface SingleSceneProps extends Record<string, unknown> {
  scene: StructuredSceneSpec;
  topic: string;
  category: string;
  accent_color: string;
  secondary_color: string;
  width?: number;
  height?: number;
  fps?: number;
  subtitles?: SubtitleCueSpec[];
  show_progress?: boolean;
  scene_offset_sec?: number;
  total_duration_sec?: number;
}
