import { CheckCircle2, Layers, Sparkles } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import type { Project } from '../types/api';

interface ChapterItem {
  id: string;
  chapter_number: number;
  title: string;
  summary: string;
  estimated_duration_sec: number;
  approval_status: string;
  generation_status: string;
  continuity_summary: string;
}

export function ChaptersPage() {
  const [seriesProjects, setSeriesProjects] = useState<Project[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');
  const [seriesId, setSeriesId] = useState<string>('');
  const [chapters, setChapters] = useState<ChapterItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [providerMode, setProviderMode] = useState<'mock' | 'ollama'>('mock');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listProjects()
      .then((list) => {
        const s = list.filter((p) => p.video_type === 'series');
        setSeriesProjects(s);
        if (s.length > 0 && !selectedId) setSelectedId(s[0].id);
      })
      .catch(() => undefined);
  }, [selectedId]);

  const loadSeries = useCallback(async (projectId: string) => {
    if (!projectId) return;
    try {
      const data = await api.getSeries(projectId);
      setSeriesId(data.id);
      setChapters(data.chapters);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load series.');
    }
  }, []);

  useEffect(() => {
    if (selectedId) loadSeries(selectedId);
  }, [selectedId, loadSeries]);

  const handleGenerate = async () => {
    if (!selectedId) return;
    setBusy(true);
    setError(null);
    try {
      await api.generateRoadmap(selectedId, 10, providerMode, providerMode === 'mock' ? 'mock' : 'free_web');
      await loadSeries(selectedId);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Roadmap generation failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-white">Chapter Management</h2>
          <p className="text-sm text-slate-400 mt-1">
            Generate, edit, approve, and track multi-chapter series roadmaps with continuity summaries.
          </p>
        </div>
        {seriesProjects.length > 0 && (
          <div className="flex items-center gap-2">
            <select
              value={providerMode}
              onChange={(e) => setProviderMode(e.target.value as 'mock' | 'ollama')}
              className="text-xs"
            >
              <option value="mock">Mock LLM (Offline Dev)</option>
              <option value="ollama">Ollama (Local AI)</option>
            </select>
            <button type="button" onClick={handleGenerate} disabled={busy} className="btn-primary">
              <Sparkles className="h-4 w-4" />
              {busy ? 'Generating...' : 'Generate Roadmap'}
            </button>
          </div>
        )}
      </div>

      {error && (
        <div className="rounded-lg border border-rose-700/40 bg-rose-950/30 px-4 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}

      {seriesProjects.length === 0 ? (
        <div className="card text-center py-10">
          <Layers className="h-8 w-8 text-slate-600 mx-auto mb-2" />
          <p className="text-sm text-slate-300">No series projects yet</p>
          <p className="text-xs text-slate-500 mt-1">
            Create a project with Video Type set to &ldquo;Chapter-Wise Series&rdquo;.
          </p>
          <Link to="/create" className="btn-primary mt-4">
            Create Series Project
          </Link>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <select
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              className="min-w-[260px]"
            >
              {seriesProjects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.language})
                </option>
              ))}
            </select>
            {seriesId && chapters.length > 0 && (
              <button
                type="button"
                className="btn-secondary text-xs"
                onClick={async () => {
                  await api.approveAllChapters(seriesId);
                  await loadSeries(selectedId);
                }}
              >
                <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                Approve All Chapters
              </button>
            )}
          </div>

          {chapters.length === 0 ? (
            <div className="card text-sm text-slate-400">
              No chapters yet. Click &ldquo;Generate Roadmap&rdquo; to create a structured 10-chapter series plan.
            </div>
          ) : (
            <div className="space-y-2.5">
              {chapters.map((ch) => (
                <div key={ch.id} className="card p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono text-indigo-300">Ch {ch.chapter_number}</span>
                      <span className="font-semibold text-white">{ch.title}</span>
                      <span className="text-[11px] rounded-full bg-slate-800 px-2 py-0.5 capitalize text-slate-300">
                        {ch.approval_status}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 mt-1">{ch.summary}</p>
                    <p className="text-[11px] text-slate-500 mt-1">
                      Est. {Math.round(ch.estimated_duration_sec / 60)} min · Status: {ch.generation_status}
                    </p>
                  </div>
                  <div className="flex gap-2 shrink-0">
                    <button
                      type="button"
                      className="btn-secondary text-xs px-3 py-1"
                      onClick={async () => {
                        await api.approveChapter(ch.id, 'approved');
                        await loadSeries(selectedId);
                      }}
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      className="btn-danger"
                      onClick={async () => {
                        await api.approveChapter(ch.id, 'rejected');
                        await loadSeries(selectedId);
                      }}
                    >
                      Reject
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
