import { CheckCircle2, FolderOpen, Play, ShieldCheck, Trash2 } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from '../services/api';
import type { GenerationJob, ProjectDetail } from '../types/api';

export function ProjectDetailsPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [jobs, setJobs] = useState<GenerationJob[]>([]);
  const [research, setResearch] = useState<Array<{ id: string; summary: string; facts: Array<{ statement: string; source_url: string }> }>>([]);
  const [scripts, setScripts] = useState<Array<{ id: string; version: number; word_count: number; estimated_duration_sec: number; is_mock: boolean; sections: Array<{ section_number: number; title: string; narration: string }> }>>([]);
  const [storyboards, setStoryboards] = useState<Array<{ id: string; version: number; scenes: Array<{ id: string; scene_number: number; duration_sec: number; overlay_text: string; animation_spec: Record<string, unknown> }> }>>([]);
  const [reports, setReports] = useState<{ final_quality_report: Record<string, unknown> | null; cost_report: Record<string, unknown> | null; youtube_metadata: Record<string, unknown> | null; video_outputs?: Array<Record<string, unknown>> } | null>(null);
  const [tab, setTab] = useState<'overview' | 'folders' | 'research' | 'script' | 'storyboard' | 'reports' | 'jobs'>('overview');
  const [llmMode, setLlmMode] = useState<'mock' | 'ollama'>('ollama');
  const [ttsMode, setTtsMode] = useState<'local' | 'edge_tts' | 'mock'>('edge_tts');
  const [videoEngine, setVideoEngine] = useState<'cinematic' | 'remotion' | 'local_ffmpeg'>('cinematic');
  const [qualityPreset, setQualityPreset] = useState<'lightweight_480p' | 'draft_720p_cpu' | 'standard_1080p'>('draft_720p_cpu');
  const [autoApprove, setAutoApprove] = useState(true);
  const [burnSubtitles, setBurnSubtitles] = useState(false);
  const [enableWebVisuals, setEnableWebVisuals] = useState(true);
  const [enableWaveform, setEnableWaveform] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [generatedVideoPath, setGeneratedVideoPath] = useState<string | null>(null);
  const [copiedPath, setCopiedPath] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const [proj, projJobs, resDocs, scrList, sbList, rep] = await Promise.all([
        api.getProject(id),
        api.listProjectJobs(id),
        api.listResearch(id),
        api.listScripts(id),
        api.listStoryboards(id),
        api.getReports(id),
      ]);
      setProject(proj);
      setJobs(projJobs);
      setResearch(resDocs);
      setScripts(scrList);
      setStoryboards(sbList);
      setReports(rep);
      const latestOut = (rep?.video_outputs || []).slice(-1)[0];
      if (typeof latestOut?.file_path === 'string' && latestOut.file_path) {
        setGeneratedVideoPath(latestOut.file_path);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load project.');
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const handleRunPipeline = async () => {
    if (!id) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const result = await api.runPipeline(id, {
        llm_provider: llmMode,
        research_provider: llmMode === 'mock' ? 'mock' : 'free_web',
        tts_provider: ttsMode,
        video_provider: videoEngine,
        quality_preset: qualityPreset,
        auto_approve_checkpoints: autoApprove,
        burn_subtitles: burnSubtitles,
        include_subtitles: burnSubtitles,
        enable_web_visuals: enableWebVisuals,
        enable_waveform: enableWaveform,
      });
      setMessage(
        result.stopped_for_approval
          ? `Paused at approval checkpoint after: ${result.completed_stages.join(' → ')}. Review outputs, then continue.`
          : result.video_file_path
            ? `Video generated successfully! Saved at: ${result.video_file_path}`
            : `Pipeline executed stages: ${result.completed_stages.join(' → ')}.`
      );
      if (result.video_file_path) {
        setGeneratedVideoPath(result.video_file_path);
        setCopiedPath(false);
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Pipeline failed.');
    } finally {
      setBusy(false);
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
  if (!project) return <div className="text-sm text-slate-400">Loading project...</div>;

  const tabs = [
    { id: 'overview', label: 'Overview' },
    { id: 'folders', label: `Folders (${project.directory_tree.length})` },
    { id: 'research', label: `Research (${research.length})` },
    { id: 'script', label: `Script (${scripts.length})` },
    { id: 'storyboard', label: `Storyboard (${storyboards.length})` },
    { id: 'reports', label: 'Reports & Metadata' },
    { id: 'jobs', label: `Jobs (${jobs.length})` },
  ] as const;

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h2 className="text-2xl font-bold tracking-tight text-white">{project.name}</h2>
            <span className="badge-free">
              <ShieldCheck className="h-3.5 w-3.5" />${project.budget_usd.toFixed(2)}
            </span>
          </div>
          <p className="text-sm text-slate-400 mt-1">{project.topic}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select value={llmMode} onChange={(e) => setLlmMode(e.target.value as 'mock' | 'ollama')} className="text-xs" title="LLM provider">
            <option value="ollama">Ollama (Local AI)</option>
            <option value="mock">Mock LLM (Offline Dev)</option>
          </select>
          <select value={ttsMode} onChange={(e) => setTtsMode(e.target.value as 'local' | 'edge_tts' | 'mock')} className="text-xs" title="Narration TTS provider">
            <option value="local">Local TTS (OS Voices)</option>
            <option value="edge_tts">Edge TTS (Free Neural)</option>
            <option value="mock">Mock TTS (Silent WAV)</option>
          </select>
          <select value={videoEngine} onChange={(e) => setVideoEngine(e.target.value as 'cinematic' | 'remotion' | 'local_ffmpeg')} className="text-xs" title="Video rendering engine">
            <option value="cinematic">Cinematic Documentary (B-Roll + SFX)</option>
            <option value="remotion">Remotion Motion Graphics</option>
            <option value="local_ffmpeg">FFmpeg Slideshow Fallback</option>
          </select>
          <select
            value={qualityPreset}
            onChange={(e) => setQualityPreset(e.target.value as 'lightweight_480p' | 'draft_720p_cpu' | 'standard_1080p')}
            className="text-xs"
            title="Video rendering quality"
          >
            <option value="lightweight_480p">480p 24fps Fast</option>
            <option value="draft_720p_cpu">720p 24fps (8GB Default)</option>
            <option value="standard_1080p">1080p 30fps HD</option>
          </select>
          <label className="flex items-center gap-1.5 text-[11px] text-slate-300 px-2" title="Optional: burn animated subtitles into the video (leave off for clean cinema look)">
            <input
              type="checkbox"
              checked={burnSubtitles}
              onChange={(e) => setBurnSubtitles(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-900"
            />
            Subtitles (optional)
          </label>
          <label className="flex items-center gap-1.5 text-[11px] text-slate-300 px-2" title="Mix free Wikimedia Commons photos with motion graphics (auto-falls back offline)">
            <input
              type="checkbox"
              checked={enableWebVisuals}
              onChange={(e) => setEnableWebVisuals(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-900"
            />
            Web photos
          </label>
          <label className="flex items-center gap-1.5 text-[11px] text-slate-300 px-2" title="Overlay live narration-synced audio waveform">
            <input
              type="checkbox"
              checked={enableWaveform}
              onChange={(e) => setEnableWaveform(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-900"
            />
            Waveform
          </label>
          <label className="flex items-center gap-1.5 text-[11px] text-slate-300 px-2">
            <input
              type="checkbox"
              checked={autoApprove}
              onChange={(e) => setAutoApprove(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-900"
            />
            Auto-approve
          </label>
          <button type="button" onClick={handleRunPipeline} disabled={busy} className="btn-primary">
            <Play className="h-4 w-4" />
            {busy ? 'Running Pipeline...' : 'Run Zero-Cost Pipeline'}
          </button>
          <button type="button" onClick={handleDelete} className="btn-danger py-2">
            <Trash2 className="h-4 w-4" />
            Delete
          </button>
        </div>
      </div>

      {message && (
        <div className="rounded-lg border border-emerald-700/40 bg-emerald-950/30 px-4 py-3 text-xs text-emerald-200 space-y-2">
          <div>{message}</div>
          {generatedVideoPath && (
            <div className="flex flex-wrap items-center gap-2">
              <code className="flex-1 min-w-0 truncate rounded bg-slate-950 border border-emerald-800/50 px-2.5 py-1 font-mono text-[11px] text-emerald-300">
                {generatedVideoPath}
              </code>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard?.writeText(generatedVideoPath).then(() => {
                    setCopiedPath(true);
                    window.setTimeout(() => setCopiedPath(false), 2000);
                  });
                }}
                className="rounded border border-emerald-600/60 bg-emerald-900/40 px-2.5 py-1 text-[11px] font-medium text-emerald-100 hover:bg-emerald-800/50"
              >
                {copiedPath ? 'Copied!' : 'Copy Path'}
              </button>
            </div>
          )}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-700/40 bg-rose-950/30 px-4 py-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="flex flex-wrap gap-1 border-b border-slate-800">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`px-3 py-2 text-xs font-medium border-b-2 transition-colors ${
              tab === t.id ? 'border-indigo-500 text-indigo-300' : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'overview' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="card space-y-2 text-sm">
            <h3 className="font-semibold text-white mb-2">Configuration</h3>
            <Row label="Category" value={project.category} />
            <Row label="Video Type" value={project.video_type} />
            <Row label="Duration" value={`${Math.round(project.duration_target_sec / 60)} min`} />
            <Row label="Language" value={project.language} />
            <Row label="Subtitles" value={project.subtitle_language} />
            <Row label="Audience" value={project.audience} />
            <Row label="Visual Style" value={project.visual_style} />
            <Row label="Aspect Ratio" value={project.aspect_ratio} />
            <Row label="Voice" value={project.narration_voice || 'Auto local'} />
          </div>
          <div className="card space-y-3 text-sm">
            <h3 className="font-semibold text-white">Confirmed Output Folder</h3>
            <div className="rounded-lg bg-slate-950 border border-slate-800 p-3 font-mono text-xs text-slate-300 break-all">
              {project.output_dir}
            </div>
            <div className="flex items-center gap-2 text-xs text-emerald-300">
              <CheckCircle2 className="h-4 w-4" />
              Persisted for crash recovery & incremental rendering
            </div>
          </div>
        </div>
      )}

      {tab === 'folders' && (
        <div className="card grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {project.directory_tree.map((d) => (
            <div key={d.name} className="rounded-lg border border-slate-800 bg-slate-950 p-3 flex items-center justify-between">
              <div className="flex items-center gap-2.5 min-w-0">
                <FolderOpen className="h-4 w-4 text-indigo-400 shrink-0" />
                <div className="min-w-0">
                  <div className="text-sm font-medium text-slate-200 truncate">{d.name}/</div>
                  <div className="text-[11px] text-slate-500">{d.file_count} files</div>
                </div>
              </div>
              <span className={`text-[10px] font-medium px-2 py-0.5 rounded-full ${d.exists ? 'bg-emerald-500/15 text-emerald-300' : 'bg-rose-500/15 text-rose-300'}`}>
                {d.exists ? 'Ready' : 'Missing'}
              </span>
            </div>
          ))}
        </div>
      )}

      {tab === 'research' && (
        <div className="card space-y-4 text-sm">
          {research.length === 0 ? (
            <p className="text-slate-400 text-xs">No research yet. Click &ldquo;Run Zero-Cost Pipeline&rdquo; above.</p>
          ) : (
            research.map((doc) => (
              <div key={doc.id} className="space-y-2">
                <p className="text-slate-200">{doc.summary}</p>
                <ul className="list-disc pl-5 text-xs text-slate-400 space-y-1">
                  {doc.facts.map((f, i) => (
                    <li key={i}>{f.statement}</li>
                  ))}
                </ul>
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'script' && (
        <div className="card space-y-4">
          {scripts.length === 0 ? (
            <p className="text-slate-400 text-xs">No script generated yet.</p>
          ) : (
            scripts.slice(0, 1).map((s) => (
              <div key={s.id} className="space-y-3">
                <div className="flex items-center justify-between text-xs text-slate-400">
                  <span>Version {s.version} · {s.word_count} words · ~{Math.round(s.estimated_duration_sec / 60)} min</span>
                  {s.is_mock && <span className="badge-paid">MOCK LLM OUTPUT</span>}
                </div>
                {s.sections.map((sec) => (
                  <div key={sec.section_number} className="rounded-lg bg-slate-950 border border-slate-800 p-3 space-y-1">
                    <div className="text-xs font-semibold text-indigo-300">{sec.section_number}. {sec.title}</div>
                    <p className="text-xs text-slate-300 leading-relaxed">{sec.narration}</p>
                  </div>
                ))}
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'storyboard' && (
        <div className="card space-y-3">
          {storyboards.length === 0 ? (
            <p className="text-slate-400 text-xs">No storyboard generated yet.</p>
          ) : (
            storyboards[0].scenes.map((sc) => (
              <div key={sc.id} className="rounded-lg bg-slate-950 border border-slate-800 p-3 flex justify-between gap-4 text-xs">
                <div>
                  <div className="font-semibold text-white">Scene {sc.scene_number}: {sc.overlay_text}</div>
                  <div className="text-slate-400 mt-1">
                    Motion: {String(sc.animation_spec.motion_effect || 'zoom_in')} · Transition: {String(sc.animation_spec.transition || 'fade')}
                  </div>
                </div>
                <span className="text-indigo-300 font-mono shrink-0">{sc.duration_sec}s</span>
              </div>
            ))
          )}
        </div>
      )}

      {tab === 'reports' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="card space-y-2">
            <h3 className="text-sm font-semibold text-white">Final Quality Report</h3>
            <pre className="text-[11px] bg-slate-950 border border-slate-800 rounded-lg p-3 overflow-x-auto text-slate-300">
              {JSON.stringify(reports?.final_quality_report || { status: 'Not generated yet' }, null, 2)}
            </pre>
          </div>
          <div className="card space-y-2">
            <h3 className="text-sm font-semibold text-white">Cost Report & YouTube Metadata</h3>
            <pre className="text-[11px] bg-slate-950 border border-slate-800 rounded-lg p-3 overflow-x-auto text-slate-300 max-h-80">
              {JSON.stringify({ cost: reports?.cost_report, youtube: reports?.youtube_metadata }, null, 2)}
            </pre>
          </div>
        </div>
      )}

      {tab === 'jobs' && (
        <div className="card space-y-2">
          {jobs.length === 0 ? (
            <p className="text-xs text-slate-400">No jobs yet.</p>
          ) : (
            jobs.map((job) => (
              <div key={job.id} className="rounded-lg border border-slate-800 bg-slate-950 p-3 flex items-center justify-between text-xs">
                <div>
                  <span className="font-mono text-slate-400">{job.id.slice(0, 8)}</span> · {job.current_stage} ({job.progress_pct}%)
                </div>
                <Link to="/monitor" className="text-indigo-400 hover:text-indigo-300 capitalize">{job.status} →</Link>
              </div>
            ))
          )}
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
