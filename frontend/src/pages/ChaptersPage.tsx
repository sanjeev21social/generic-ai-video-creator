import { CheckCircle2, Layers, Pencil, Play, Sparkles, Trash2 } from 'lucide-react';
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
  const [providerMode, setProviderMode] = useState<'mock' | 'ollama'>('ollama');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [editSummary, setEditSummary] = useState('');
  const [editMinutes, setEditMinutes] = useState(5);
  const [notice, setNotice] = useState<string | null>(null);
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

      {notice && (
        <div className="rounded-lg border border-emerald-700/40 bg-emerald-950/30 px-4 py-2 text-xs text-emerald-200">
          {notice}
        </div>
      )}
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
                <div key={ch.id} className="card p-4 space-y-3">
                  {editingId === ch.id ? (
                    <div className="space-y-2">
                      <input
                        type="text"
                        value={editTitle}
                        onChange={(e) => setEditTitle(e.target.value)}
                        className="w-full"
                      />
                      <textarea
                        rows={2}
                        value={editSummary}
                        onChange={(e) => setEditSummary(e.target.value)}
                        className="w-full"
                      />
                      <div className="flex items-center gap-2">
                        <input
                          type="number"
                          min={1}
                          max={120}
                          value={editMinutes}
                          onChange={(e) => setEditMinutes(Math.max(1, Number(e.target.value) || 5))}
                          className="w-24"
                        />
                        <span className="text-xs text-slate-400">minutes</span>
                        <button
                          type="button"
                          className="btn-primary text-xs px-3 py-1 ml-auto"
                          onClick={async () => {
                            await api.updateChapter(ch.id, {
                              title: editTitle,
                              summary: editSummary,
                              estimated_duration_sec: editMinutes * 60,
                            });
                            setEditingId(null);
                            await loadSeries(selectedId);
                          }}
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          className="btn-secondary text-xs px-3 py-1"
                          onClick={() => setEditingId(null)}
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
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
                      <div className="flex flex-wrap gap-2 shrink-0">
                        <button
                          type="button"
                          className="btn-secondary text-xs px-2.5 py-1"
                          title="Edit chapter"
                          onClick={() => {
                            setEditingId(ch.id);
                            setEditTitle(ch.title);
                            setEditSummary(ch.summary);
                            setEditMinutes(Math.max(1, Math.round(ch.estimated_duration_sec / 60)));
                          }}
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </button>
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
                        {ch.approval_status === 'approved' && (
                          <button
                            type="button"
                            disabled={busy}
                            className="btn-primary text-xs px-3 py-1"
                            onClick={async () => {
                              setBusy(true);
                              setError(null);
                              setNotice(null);
                              try {
                                const res = await api.generateChapter(ch.id, {
                                  llm_provider: providerMode,
                                  research_provider: providerMode === 'mock' ? 'mock' : 'free_web',
                                  tts_provider: providerMode === 'mock' ? 'mock' : 'local',
                                  video_provider: 'local_ffmpeg',
                                  auto_approve_checkpoints: true,
                                });
                                setNotice(`Chapter ${ch.chapter_number} completed: ${res.completed_stages.join(' → ')}`);
                                await loadSeries(selectedId);
                              } catch (err) {
                                setError(err instanceof Error ? err.message : 'Chapter generation failed.');
                              } finally {
                                setBusy(false);
                              }
                            }}
                          >
                            <Play className="h-3.5 w-3.5" />
                            Generate
                          </button>
                        )}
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
                        <button
                          type="button"
                          className="btn-danger px-2"
                          title="Delete chapter"
                          onClick={async () => {
                            await api.deleteChapter(ch.id);
                            await loadSeries(selectedId);
                          }}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
