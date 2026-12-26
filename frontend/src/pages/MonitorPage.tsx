import { Activity, Pause, Play, RefreshCw, XCircle } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { api } from '../services/api';
import type { GenerationJob, GenerationLog } from '../types/api';

export function MonitorPage() {
  const [jobs, setJobs] = useState<GenerationJob[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [logs, setLogs] = useState<GenerationLog[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadJobs = useCallback(async () => {
    try {
      const list = await api.listJobs();
      setJobs(list);
      if (!selectedId && list.length > 0) setSelectedId(list[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load jobs.');
    }
  }, [selectedId]);

  useEffect(() => {
    loadJobs();
  }, [loadJobs]);

  useEffect(() => {
    if (!selectedId) {
      setLogs([]);
      return;
    }
    api.listJobLogs(selectedId).then(setLogs).catch(() => setLogs([]));
  }, [selectedId, jobs]);

  const act = async (fn: (id: string) => Promise<GenerationJob>, jobId: string) => {
    setError(null);
    try {
      await fn(jobId);
      await loadJobs();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-white">Generation Monitor</h2>
          <p className="text-sm text-slate-400 mt-1">
            Persisted job queue, pause/resume/cancel controls, and redacted logs.
          </p>
        </div>
        <button type="button" onClick={loadJobs} className="btn-secondary">
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-700/40 bg-rose-950/30 px-4 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}

      {jobs.length === 0 ? (
        <div className="card text-center py-10">
          <Activity className="h-8 w-8 text-slate-600 mx-auto mb-2" />
          <p className="text-sm text-slate-300">No generation jobs yet</p>
          <p className="text-xs text-slate-500 mt-1">
            Open any project and click &ldquo;Queue Job&rdquo; to inspect persistence and controls.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="space-y-3">
            {jobs.map((job) => (
              <div
                key={job.id}
                onClick={() => setSelectedId(job.id)}
                className={`card cursor-pointer transition-colors ${
                  selectedId === job.id ? 'border-indigo-500' : 'hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono text-slate-400">{job.id.slice(0, 8)}</span>
                  <span className="text-xs rounded-full bg-slate-800 border border-slate-700 px-2.5 py-0.5 capitalize">
                    {job.status}
                  </span>
                </div>
                <div className="text-sm font-medium text-white mt-2">
                  Stage: {job.current_stage} · Agent: {job.current_agent}
                </div>
                <div className="text-[11px] font-mono text-slate-500 truncate mt-1">
                  {job.output_dir}
                </div>
                <div className="flex gap-2 mt-3" onClick={(e) => e.stopPropagation()}>
                  {job.status === 'pending' || job.status === 'running' ? (
                    <button
                      type="button"
                      onClick={() => act(api.pauseJob, job.id)}
                      className="btn-secondary text-xs px-3 py-1"
                    >
                      <Pause className="h-3.5 w-3.5" />
                      Pause
                    </button>
                  ) : null}
                  {job.status === 'paused' || job.status === 'failed' ? (
                    <button
                      type="button"
                      onClick={() => act(api.resumeJob, job.id)}
                      className="btn-secondary text-xs px-3 py-1"
                    >
                      <Play className="h-3.5 w-3.5" />
                      Resume
                    </button>
                  ) : null}
                  {job.status !== 'cancelled' && job.status !== 'completed' ? (
                    <button
                      type="button"
                      onClick={() => act(api.cancelJob, job.id)}
                      className="btn-danger"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Cancel
                    </button>
                  ) : null}
                </div>
              </div>
            ))}
          </div>

          <div className="card space-y-3">
            <h3 className="text-sm font-semibold text-white">Job Logs</h3>
            {logs.length === 0 ? (
              <p className="text-xs text-slate-500">Select a job to inspect its logs.</p>
            ) : (
              <div className="space-y-2 max-h-96 overflow-y-auto font-mono text-xs">
                {logs.map((entry) => (
                  <div key={entry.id} className="rounded-lg bg-slate-950 border border-slate-800 p-2.5">
                    <div className="flex justify-between text-[10px] text-slate-500 mb-1">
                      <span>
                        {entry.level} · {entry.stage} / {entry.agent}
                      </span>
                      <span>{new Date(entry.created_at).toLocaleTimeString()}</span>
                    </div>
                    <div className="text-slate-200">{entry.message}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
