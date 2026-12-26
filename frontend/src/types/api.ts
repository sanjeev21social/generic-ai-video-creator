export type VideoType = 'individual' | 'series';
export type AspectRatio = '16:9' | '9:16' | '1:1';

export interface DirectoryValidation {
  path: string;
  exists: boolean;
  is_directory: boolean;
  is_writable: boolean;
  free_space_gb: number;
  is_valid: boolean;
  error: string | null;
}

export interface DirectoryBrowseEntry {
  name: string;
  path: string;
  writable: boolean;
}

export interface DirectoryBrowseResponse {
  current_path: string;
  parent_path: string | null;
  home_path: string;
  entries: DirectoryBrowseEntry[];
}

export interface DirectoryTreeItem {
  name: string;
  path: string;
  exists: boolean;
  file_count: number;
}

export interface Project {
  id: string;
  name: string;
  slug: string;
  topic: string;
  category: string;
  video_type: VideoType;
  duration_target_sec: number;
  language: string;
  subtitle_language: string;
  audience: string;
  narration_voice: string;
  accent: string;
  visual_style: string;
  aspect_ratio: AspectRatio;
  music_enabled: boolean;
  music_track_id: string | null;
  additional_instructions: string;
  output_base_dir: string;
  output_dir: string;
  output_dir_confirmed: boolean;
  zero_cost_mode: boolean;
  budget_usd: number;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface ProjectDetail extends Project {
  directory_tree: DirectoryTreeItem[];
  job_count: number;
  asset_count: number;
  chapter_count: number;
}

export interface ProjectCreateInput {
  name: string;
  topic: string;
  category: string;
  video_type: VideoType;
  duration_target_sec: number;
  language: string;
  subtitle_language?: string;
  audience: string;
  narration_voice: string;
  accent: string;
  visual_style: string;
  aspect_ratio: AspectRatio;
  music_enabled: boolean;
  music_track_id?: string | null;
  additional_instructions: string;
  output_base_dir: string;
  output_dir_confirmed: boolean;
  zero_cost_mode: boolean;
  budget_usd: number;
}

export interface GenerationJob {
  id: string;
  project_id: string;
  chapter_id: string | null;
  current_stage: string;
  current_agent: string;
  status: string;
  progress_pct: number;
  checkpoint_ref: string | null;
  output_dir: string;
  error_message: string | null;
  retry_count: number;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface GenerationLog {
  id: string;
  job_id: string;
  stage: string;
  agent: string;
  level: string;
  message: string;
  details_json: Record<string, unknown>;
  created_at: string;
}

export interface UserSettings {
  id: string;
  default_output_dir: string;
  default_language: string;
  default_subtitle_language: string;
  default_voice: string;
  default_aspect_ratio: AspectRatio;
  zero_cost_mode: boolean;
  allow_paid_providers: boolean;
  default_budget_usd: number;
  theme: 'dark' | 'light';
  hardware_profile_json: Record<string, unknown>;
  updated_at: string;
}

export interface ProviderConfig {
  id: string;
  capability: string;
  provider_name: string;
  display_name: string;
  execution_mode: 'local' | 'free_remote' | 'paid';
  requires_api_key: boolean;
  is_enabled: boolean;
  is_default: boolean;
  model_name: string;
  description: string;
  config_json: Record<string, unknown>;
}

export interface VoiceOption {
  id: string;
  provider: string;
  voice_id: string;
  display_name: string;
  language: string;
  accent: string;
  gender: string;
}

export interface MediaAsset {
  id: string;
  project_id: string;
  scene_id: string | null;
  asset_type: string;
  file_path: string;
  mime_type: string;
  source: string;
  license: string;
  width: number | null;
  height: number | null;
  duration_sec: number | null;
  approval_status: string;
  created_at: string;
}

export interface DashboardSummary {
  total_projects: number;
  videos_generated: number;
  active_jobs: number;
  completed_projects: number;
  failed_jobs: number;
  zero_cost_mode: boolean;
  default_output_dir: string;
  recent_projects: Project[];
}

export interface HealthInfo {
  status: string;
  app: string;
  phase: number;
  zero_cost_mode: boolean;
  database: string;
  local_voices_detected: number;
}
