import { Layers } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import type { Project } from '../types/api';

export function ChaptersPage() {
  const [seriesProjects, setSeriesProjects] = useState<Project[]>([]);

  useEffect(() => {
    api
      .listProjects()
      .then((list) => setSeriesProjects(list.filter((p) => p.video_type === 'series')))
      .catch(() => undefined);
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-white">Chapter Management</h2>
        <p className="text-sm text-slate-400 mt-1">
          Series projects created with database continuity records. Automated chapter roadmap
          generation, editing, approval, and regeneration will be added in Phase 4.
        </p>
      </div>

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
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {seriesProjects.map((p) => (
            <Link key={p.id} to={`/projects/${p.id}`} className="card hover:border-indigo-500/50 transition-colors">
              <div className="flex items-center justify-between">
                <h3 className="font-semibold text-white">{p.name}</h3>
                <span className="text-xs rounded-full bg-indigo-500/15 text-indigo-300 px-2.5 py-0.5">
                  Series
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-1">{p.topic}</p>
              <p className="text-[11px] text-slate-500 mt-3">
                {p.category} · {p.language} · Roadmap generation arrives in Phase 4
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
