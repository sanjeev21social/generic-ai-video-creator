import {
  CheckCircle2,
  FolderOpen,
  Play,
  ShieldCheck,
  Trash2,
} from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from '../services/api';
import type { GenerationJob, ProjectDetail } from '../types/api';

export function ProjectDetailsPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [jobs, setJobs] = useState<GenerationJob[]>([]);
  const [tab, setTab] = useState<'overview' | 'folders' | 'jobs' | 'pipeline'>('overview');
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const [proj, projJobs] = await Promise.all([
        api.getProject(id),
        api.listProjectJobs(id),
      ]);
      setProject(proj);
      setJobs(projJobs);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load project.');
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const handleQueueJob = async () => {
    if (!id) return;
    setError(null);
    setMessage(null);
    try {
      await api.createProjectJob(id, 'research');
      setMessage(
        'Generation job queued and persisted with confirmed output folder. Automated agent execution starts in Phase 3+.'
      );
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to queue job.');
    }
  };

  const handleDelete = async () => {
    if (!id || !window.confirm('Delete this project record from the database? (Output folder files are kept.)')) {
      return;
    }
    await api.deleteProject(id);
    navigate('/');
  };

  if (error && !project) {
    return (
      <div className="card text-rose-300 text-sm">
        {error} <Link to="/" className="underline ml-2">Return to Dashboard</Link>
      </div>
    );
  }

  if (!project) {
    return <div className="text-sm text-slate-400">Loading project...</div>;
  }

  const tabs = [
    { id: 'overview', label: 'Overview' },
    { id: 'folders', label: `Output Folders (${project.directory_tree.length})` },
    { id: 'jobs', label: `Jobs (${jobs.length})` },
    { id: 'pipeline', label: 'Pipeline Stages' },
  ] as const;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-2xl font-bold tracking-tight text-white">{project.name}</h2>
            <span className="badge-free">
              <ShieldCheck className="h-3.5 w-3.5" />
              ${project.budget_usd.toFixed(2)}
            </span>
          </div>
          <p className="text-sm text-slate-400 mt-1">{project.topic}</p>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" onClick={handleQueueJob} className="btn-primary">
            <Play className="h-4 w-4" />
            Queue Job
          </button>
          <button type="button" onClick={handleDelete} className="btn-danger py-2">
            <Trash2 className="h-4 w-4" />
            Delete
          </button>
        </div>
      </div>

      {message && (
        <div className="rounded-lg border border-emerald-700/40 bg-emerald-950/30 px-4 py-3 text-xs text-emerald-200">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-700/40 bg-rose-950/30 px-4 py-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="flex gap-1 border-b border-slate-800">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              tab === t.id
                ? 'border-indigo-500 text-indigo-300'
                : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'overview' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="card space-y-2.5 text-sm">
            <h3 className="font-semibold text-white mb-2">Configuration</h3>
            <Row label="Category" value={project.category} />
            <Row label="Video Type" value={project.video_type} />
            <Row label="Target Duration" value={`${Math.round(project.duration_target_sec / 60)} min`} />
            <Row label="Language" value={project.language} />
            <Row label="Subtitle Language" value={project.subtitle_language} />
            <Row label="Audience" value={project.audience} />
            <Row label="Visual Style" value={project.visual_style} />
            <Row label="Aspect Ratio" value={project.aspect_ratio} />
            <Row label="Narration Voice" value={project.narration_voice || 'Auto local'} />
            <Row label="Accent" value={project.accent || 'Default'} />
            <Row label="Background Music" value={project.music_enabled ? (project.music_track_id || 'Enabled') : 'Disabled'} />
          </div>
          <div className="card space-y-3 text-sm">
            <h3 className="font-semibold text-white">Output Location</h3>
            <div className="rounded-lg bg-slate-950 border border-slate-800 p-3 font-mono text-xs text-slate-300 break-all">
              {project.output_dir}
            </div>
            <div className="flex items-center gap-2 text-xs text-emerald-300">
              <CheckCircle2 className="h-4 w-4" />
              Confirmed & persisted for crash recovery
            </div>
            {project.additional_instructions && (
              <div className="pt-2">
                <h4 className="text-xs font-medium text-slate-400 mb-1">Additional Instructions</h4>
                <p className="text-xs text-slate-300 whitespace-pre-wrap">
                  {project.additional_instructions}
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'folders' && (
        <div className="card grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {project.directory_tree.map((d) => (
            <div
              key={d.name}
              className="rounded-lg border border-slate-800 bg-slate-950 p-3 flex items-center justify-between"
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <FolderOpen className="h-4 w-4 text-indigo-400 shrink-0" />
                <div className="min-w-0">
                  <div className="text-sm font-medium text-slate-200 truncate">{d.name}/</div>
                  <div className="text-[11px] text-slate-500">{d.file_count} files</div>
                </div>
              </div>
              <span
                className={`text-[10px] font-medium px-2 py-0.5 rounded-full ${
                  d.exists
                    ? 'bg-emerald-500/15 text-emerald-300'
                    : 'bg-rose-500/15 text-rose-300'
                }`}
              >
                {d.exists ? 'Ready' : 'Missing'}
              </span>
            </div>
          ))}
        </div>
      )}

      {tab === 'jobs' && (
        <div className="card space-y-3">
          {jobs.length === 0 ? (
            <p className="text-sm text-slate-400">
              No jobs queued yet. Click &ldquo;Queue Job&rdquo; to test output-folder validation and
              job persistence.
            </p>
          ) : (
            <div className="space-y-2">
              {jobs.map((job) => (
                <div
                  key={job.id}
                  className="rounded-lg border border-slate-800 bg-slate-950 p-3 flex items-center justify-between text-sm"
                >
                  <div>
                    <div className="font-mono text-xs text-slate-400">{job.id}</div>
                    <div className="text-slate-200 mt-0.5">
                      Stage: <span className="font-medium">{job.current_stage}</span> · Agent:{' '}
                      <span className="text-slate-400">{job.current_agent}</span>
                    </div>
                  </div>
                  <Link to="/monitor" className="text-xs text-indigo-400 hover:text-indigo-300">
                    {job.status} →
                  </Link>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'pipeline' && (
        <div className="card space-y-3 text-sm">
          <p className="text-xs text-slate-400">
            In Phase 2, database tables and folder structure are live. AI agent stages come online
            incrementally across Phases 3–8:
          </p>
          {[
            ['Research & Topic Planner (Ollama)', 'Phase 3'],
            ['Chapter Roadmap & Continuity', 'Phase 4'],
            ['Script Writer, Storyboard & Local Graphics', 'Phase 3–5'],
            ['Local TTS Narration & SRT/VTT Subtitles', 'Phase 6'],
            ['FFmpeg Motion Rendering (16:9 / 9:16 / 1:1)', 'Phase 7'],
            ['LangGraph Approval Checkpoints & Final QA', 'Phase 8'],
          ].map(([label, phase]) => (
            <div
              key={label}
              className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950 px-3 py-2"
            >
              <span className="text-slate-200">{label}</span>
              <span className="text-xs rounded-full bg-slate-800 px-2.5 py-0.5 text-slate-400">
                {phase}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-slate-800/60 pb-1.5">
      <span className="text-xs text-slate-400">{label}</span>
      <span className="text-xs font-medium text-slate-200 capitalize">{value}</span>
    </div>
  );
}
