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
};
