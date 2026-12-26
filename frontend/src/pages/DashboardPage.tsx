import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Film,
  FolderKanban,
  PlusCircle,
  ShieldCheck,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import type { DashboardSummary } from '../types/api';

function formatDuration(sec: number) {
  const m = Math.round(sec / 60);
  return `${m} min`;
}

export function DashboardPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .dashboard()
      .then(setSummary)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load dashboard.'));
  }, []);

  const kpis = [
    {
      label: 'Total Projects',
      value: summary?.total_projects ?? 0,
      icon: FolderKanban,
      color: 'text-indigo-400',
    },
    {
      label: 'Videos Generated',
      value: summary?.videos_generated ?? 0,
      icon: Film,
      color: 'text-emerald-400',
    },
    {
      label: 'Active Jobs',
      value: summary?.active_jobs ?? 0,
      icon: Activity,
      color: 'text-sky-400',
    },
    {
      label: 'Completed Projects',
      value: summary?.completed_projects ?? 0,
      icon: CheckCircle2,
      color: 'text-teal-400',
    },
    {
      label: 'Failed Jobs',
      value: summary?.failed_jobs ?? 0,
      icon: AlertTriangle,
      color: 'text-rose-400',
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-white">Dashboard</h2>
          <p className="text-sm text-slate-400 mt-1">
            Phase 2 studio foundation — projects, folder validation, jobs, and zero-cost controls.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span className="badge-free">
            <ShieldCheck className="h-3.5 w-3.5" />
            {summary?.zero_cost_mode ?? true ? 'ZERO-COST MODE ($0.00)' : 'CUSTOM BUDGET'}
          </span>
          <Link to="/create" className="btn-primary">
            <PlusCircle className="h-4 w-4" />
            Create Video
          </Link>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-700/50 bg-rose-950/30 px-4 py-3 text-sm text-rose-200">
          {error} — make sure the FastAPI backend is running on port 8000.
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        {kpis.map(({ label, value, icon: Icon, color }) => (
          <div key={label} className="card p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs text-slate-400">{label}</span>
              <Icon className={`h-4 w-4 ${color}`} />
            </div>
            <div className="text-2xl font-bold text-white mt-2">{value}</div>
          </div>
        ))}
      </div>

      <div className="card space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-semibold text-white">Recent Projects</h3>
          <Link to="/create" className="text-xs text-indigo-400 hover:text-indigo-300">
            New project →
          </Link>
        </div>

        {summary && summary.recent_projects.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-700 p-8 text-center">
            <Film className="h-8 w-8 text-slate-600 mx-auto mb-2" />
            <p className="text-sm text-slate-300">No video projects yet</p>
            <p className="text-xs text-slate-500 mt-1">
              Create your first project to configure inputs, language, style, and output folder.
            </p>
            <Link to="/create" className="btn-primary mt-4">
              <PlusCircle className="h-4 w-4" />
              Create Your First Project
            </Link>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-800 text-left text-xs text-slate-400">
                  <th className="py-2 pr-4 font-medium">Project</th>
                  <th className="py-2 pr-4 font-medium">Category</th>
                  <th className="py-2 pr-4 font-medium">Type</th>
                  <th className="py-2 pr-4 font-medium">Language</th>
                  <th className="py-2 pr-4 font-medium">Duration</th>
                  <th className="py-2 pr-4 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {summary?.recent_projects.map((proj) => (
                  <tr key={proj.id} className="hover:bg-slate-800/40">
                    <td className="py-3 pr-4">
                      <Link
                        to={`/projects/${proj.id}`}
                        className="font-medium text-indigo-300 hover:text-indigo-200"
                      >
                        {proj.name}
                      </Link>
                      <div className="text-xs text-slate-500 truncate max-w-xs">
                        {proj.topic}
                      </div>
                    </td>
                    <td className="py-3 pr-4 text-slate-300">{proj.category}</td>
                    <td className="py-3 pr-4 capitalize text-slate-300">{proj.video_type}</td>
                    <td className="py-3 pr-4 text-slate-300">{proj.language}</td>
                    <td className="py-3 pr-4 text-slate-300">
                      {formatDuration(proj.duration_target_sec)}
                    </td>
                    <td className="py-3 pr-4">
                      <span className="rounded-full bg-slate-800 border border-slate-700 px-2.5 py-0.5 text-xs capitalize text-slate-200">
                        {proj.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
