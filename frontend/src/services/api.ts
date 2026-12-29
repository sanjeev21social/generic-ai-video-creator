import type {
  DashboardSummary,
  DirectoryBrowseResponse,
  DirectoryValidation,
  GenerationJob,
  GenerationLog,
  HealthInfo,
  MediaAsset,
  Project,
  ProjectCreateInput,
  ProjectDetail,
  ProviderConfig,
  UserSettings,
  VoiceOption,
} from '../types/api';

const BASE = '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.detail === 'string') {
        message = body.detail;
      } else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
        message = body.detail[0].msg;
      }
    } catch {
      // ignore non-JSON body
    }
    throw new Error(message);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<HealthInfo>('/health'),
  dashboard: () => request<DashboardSummary>('/dashboard'),

  // Storage / Output Folder
  getDefaultOutputDir: () =>
    request<{ default_output_dir: string }>('/storage/default'),
  selectNativeDir: () =>
    request<{
      selected: boolean;
      path: string | null;
      validation: DirectoryValidation | null;
    }>('/storage/select-native', { method: 'POST' }),
  browseDir: (path?: string) => {
    const query = path ? `?path=${encodeURIComponent(path)}` : '';
    return request<DirectoryBrowseResponse>(`/storage/browse${query}`);
  },
  createDir: (parent_path: string, folder_name: string) =>
    request<DirectoryValidation>('/storage/mkdir', {
      method: 'POST',
      body: JSON.stringify({ parent_path, folder_name }),
    }),
  validateDir: (path: string) =>
    request<DirectoryValidation>('/storage/validate', {
      method: 'POST',
      body: JSON.stringify({ path }),
    }),

  // Projects
  listProjects: () => request<Project[]>('/projects'),
  getProject: (id: string) => request<ProjectDetail>(`/projects/${id}`),
  createProject: (input: ProjectCreateInput) =>
    request<Project>('/projects', {
      method: 'POST',
      body: JSON.stringify(input),
    }),
  deleteProject: (id: string) =>
    request<void>(`/projects/${id}`, { method: 'DELETE' }),
  createProjectJob: (projectId: string, stage = 'research') =>
    request<GenerationJob>(`/projects/${projectId}/jobs`, {
      method: 'POST',
      body: JSON.stringify({ stage }),
    }),
  listProjectJobs: (projectId: string) =>
    request<GenerationJob[]>(`/projects/${projectId}/jobs`),

  // Jobs
  listJobs: (projectId?: string) => {
    const query = projectId ? `?project_id=${encodeURIComponent(projectId)}` : '';
    return request<GenerationJob[]>(`/jobs${query}`);
  },
  pauseJob: (jobId: string) =>
    request<GenerationJob>(`/jobs/${jobId}/pause`, { method: 'POST' }),
  resumeJob: (jobId: string) =>
    request<GenerationJob>(`/jobs/${jobId}/resume`, { method: 'POST' }),
  cancelJob: (jobId: string) =>
    request<GenerationJob>(`/jobs/${jobId}/cancel`, { method: 'POST' }),
  listJobLogs: (jobId: string) =>
    request<GenerationLog[]>(`/jobs/${jobId}/logs`),

  // Settings / Providers / Voices / Assets
  getSettings: () => request<UserSettings>('/settings'),
  updateSettings: (patch: Record<string, unknown>) =>
    request<UserSettings>('/settings', {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  listProviders: () => request<ProviderConfig[]>('/providers'),
  updateProvider: (id: string, patch: Record<string, unknown>) =>
    request<ProviderConfig>(`/providers/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  listVoices: (language?: string, gender?: string) => {
    const params = new URLSearchParams();
    if (language) params.set('language', language);
    if (gender) params.set('gender', gender);
    const qs = params.toString();
    return request<VoiceOption[]>(`/voices${qs ? `?${qs}` : ''}`);
  },
  listAssets: (projectId?: string) => {
    const qs = projectId ? `?project_id=${encodeURIComponent(projectId)}` : '';
    return request<MediaAsset[]>(`/assets${qs}`);
  },

  // Phases 3–9: Health, Agents, Series, Pipeline, Reports
  llmHealth: (provider?: string) =>
    request<{
      provider_name: string;
      execution_mode: string;
      available: boolean;
      model_available: boolean;
      message: string;
    }>(`/llm/health${provider ? `?provider=${encodeURIComponent(provider)}` : ''}`),
  providersHealth: () =>
    request<
      Array<{
        capability: string;
        provider_name: string;
        execution_mode: string;
        available: boolean;
        model_available: boolean;
        message: string;
      }>
    >('/providers/health'),
  getSeries: (projectId: string) =>
    request<{
      id: string;
      title: string;
      status: string;
      glossary: Record<string, string>;
      chapters: Array<{
        id: string;
        chapter_number: number;
        title: string;
        summary: string;
        key_concepts: string[];
        estimated_duration_sec: number;
        approval_status: string;
        generation_status: string;
        continuity_summary: string;
      }>;
    }>(`/projects/${projectId}/series`),
  generateRoadmap: (projectId: string, chapter_count = 10, llm_provider = 'mock', research_provider = 'mock') =>
    request(`/projects/${projectId}/series/roadmap`, {
      method: 'POST',
      body: JSON.stringify({ chapter_count, llm_provider, research_provider }),
    }),
  updateChapter: (chapterId: string, patch: Record<string, unknown>) =>
    request(`/chapters/${chapterId}`, { method: 'PATCH', body: JSON.stringify(patch) }),
  deleteChapter: (chapterId: string) =>
    request<void>(`/chapters/${chapterId}`, { method: 'DELETE' }),
  generateChapter: (
    chapterId: string,
    opts: {
      llm_provider?: string;
      research_provider?: string;
      tts_provider?: string;
      video_provider?: string;
      quality_preset?: string;
      auto_approve_checkpoints?: boolean;
    }
  ) =>
    request<{ chapter_id: string; job_id: string; completed_stages: string[] }>(
      `/chapters/${chapterId}/generate`,
      { method: 'POST', body: JSON.stringify(opts) }
    ),
  approveChapter: (chapterId: string, status: 'approved' | 'rejected' | 'pending') =>
    request(`/chapters/${chapterId}/approval`, { method: 'POST', body: JSON.stringify({ status }) }),
  approveAllChapters: (seriesId: string) =>
    request(`/series/${seriesId}/approve-all`, { method: 'POST' }),
  runPipeline: (
    projectId: string,
    opts: {
      llm_provider?: string;
      research_provider?: string;
      tts_provider?: string;
      video_provider?: string;
      quality_preset?: string;
      auto_approve_checkpoints?: boolean;
      burn_subtitles?: boolean;
      include_subtitles?: boolean;
      enable_web_visuals?: boolean;
      enable_waveform?: boolean;
      force_stages?: string[];
    }
  ) =>
    request<{
      job_id: string;
      completed_stages: string[];
      current_stage: string;
      stopped_for_approval: boolean;
      video_output_id: string | null;
      video_file_path?: string | null;
    }>(`/projects/${projectId}/pipeline/run`, {
      method: 'POST',
      body: JSON.stringify(opts),
    }),
  getReports: (projectId: string) =>
    request<{
      quality_review: Record<string, unknown> | null;
      final_quality_report: Record<string, unknown> | null;
      cost_report: Record<string, unknown> | null;
      youtube_metadata: Record<string, unknown> | null;
      licenses: Array<Record<string, unknown>> | null;
      video_outputs: Array<Record<string, unknown>>;
    }>(`/projects/${projectId}/reports`),
  listResearch: (projectId: string) =>
    request<Array<{ id: string; summary: string; facts: Array<{ statement: string; source_url: string }>; approval_status: string }>>(`/projects/${projectId}/research`),
  listScripts: (projectId: string) =>
    request<Array<{ id: string; version: number; word_count: number; estimated_duration_sec: number; is_mock: boolean; sections: Array<{ section_number: number; title: string; narration: string }> }>>(`/projects/${projectId}/scripts`),
  listStoryboards: (projectId: string) =>
    request<Array<{ id: string; version: number; scenes: Array<{ id: string; scene_number: number; duration_sec: number; overlay_text: string; narration_text: string; animation_spec: Record<string, unknown> }> }>>(`/projects/${projectId}/storyboards`),
  listSubtitles: (projectId: string) =>
    request<Array<{ id: string; language: string; format: string; sync_status: string; file_path: string }>>(`/projects/${projectId}/subtitles`),
  previewSubtitle: (subtitleId: string) =>
    request<{ id: string; content: string; format: string; language: string }>(`/subtitles/${subtitleId}/preview`),
};
