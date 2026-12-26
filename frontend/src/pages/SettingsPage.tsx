import { Lock, Save, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { OutputFolderPicker } from '../components/OutputFolderPicker';
import { api } from '../services/api';
import type { DirectoryValidation, ProviderConfig, UserSettings } from '../types/api';

export function SettingsPage() {
  const [settings, setSettings] = useState<UserSettings | null>(null);
  const [providers, setProviders] = useState<ProviderConfig[]>([]);
  const [defaultDir, setDefaultDir] = useState('');
  const [validation, setValidation] = useState<DirectoryValidation | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [defaultLang, setDefaultLang] = useState('');
  const [defaultVoice, setDefaultVoice] = useState('');
  const [health, setHealth] = useState<
    Array<{ capability: string; provider_name: string; execution_mode: string; available: boolean; message: string }>
  >([]);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.getSettings(), api.listProviders(), api.providersHealth()])
      .then(([s, p, h]) => {
        setSettings(s);
        setProviders(p);
        setHealth(h);
        setDefaultDir(s.default_output_dir);
        setDefaultLang(s.default_language);
        setDefaultVoice(s.default_voice);
      })
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load settings.'));
  }, []);

  const handleSaveDefaults = async () => {
    setError(null);
    setMessage(null);
    try {
      const updated = await api.updateSettings({
        default_output_dir: defaultDir || undefined,
        default_language: defaultLang,
        default_voice: defaultVoice,
      });
      setSettings(updated);
      setMessage('Settings saved.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save settings.');
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-white">Settings & Providers</h2>
        <p className="text-sm text-slate-400 mt-1">
          Configure default output folder, language/voice preferences, and inspect local vs. paid
          provider adapters.
        </p>
      </div>

      {message && (
        <div className="rounded-lg border border-emerald-700/40 bg-emerald-950/30 px-4 py-2 text-xs text-emerald-200">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-700/40 bg-rose-950/30 px-4 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}

      <section className="card space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">Cost Policy</h3>
          <span className="badge-free">
            <ShieldCheck className="h-3.5 w-3.5" />
            {settings?.zero_cost_mode ?? true ? 'Zero-Cost Mode ON' : 'Paid Mode Unlocked'}
          </span>
        </div>
        <p className="text-xs text-slate-400">
          Paid APIs are disabled by default. Budget defaults to{' '}
          <strong className="text-slate-200">
            ${(settings?.default_budget_usd ?? 0).toFixed(2)}
          </strong>
          . The backend rejects any attempt to enable a paid provider while Zero-Cost Mode is active.
        </p>
      </section>

      <section className="card space-y-4">
        <h3 className="text-sm font-semibold text-white">Default Output Folder</h3>
        <OutputFolderPicker
          value={defaultDir}
          confirmed={confirmed}
          validation={validation}
          onChange={(p, v, c) => {
            setDefaultDir(p);
            setValidation(v);
            setConfirmed(c);
          }}
        />
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
          <div>
            <label className="label">Preferred Default Language (Optional)</label>
            <input
              type="text"
              value={defaultLang}
              onChange={(e) => setDefaultLang(e.target.value)}
              placeholder="Leave blank to ask each project"
              className="w-full"
            />
          </div>
          <div>
            <label className="label">Preferred Local Voice</label>
            <input
              type="text"
              value={defaultVoice}
              onChange={(e) => setDefaultVoice(e.target.value)}
              placeholder="e.g., Daniel, Rishi, Lekha"
              className="w-full"
            />
          </div>
        </div>
        <div>
          <button type="button" onClick={handleSaveDefaults} className="btn-primary">
            <Save className="h-4 w-4" />
            Save Defaults
          </button>
        </div>
      </section>

      <section className="card space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">Live Provider Health Checks</h3>
          <button
            type="button"
            className="btn-secondary text-xs px-3 py-1"
            onClick={() => api.providersHealth().then(setHealth).catch(() => undefined)}
          >
            Refresh Health
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {health.map((h) => (
            <div
              key={`${h.capability}-${h.provider_name}`}
              className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs space-y-1"
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-200 uppercase">
                  {h.capability}: {h.provider_name}
                </span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-medium ${
                    h.available
                      ? 'bg-emerald-500/15 text-emerald-300'
                      : 'bg-slate-800 text-slate-400'
                  }`}
                >
                  {h.available ? 'READY' : 'UNAVAILABLE'}
                </span>
              </div>
              <p className="text-slate-400">{h.message}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="card space-y-4">
        <h3 className="text-sm font-semibold text-white">Provider Registry</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-left text-xs text-slate-400">
                <th className="py-2 pr-4 font-medium">Capability</th>
                <th className="py-2 pr-4 font-medium">Provider</th>
                <th className="py-2 pr-4 font-medium">Cost Mode</th>
                <th className="py-2 pr-4 font-medium">Status</th>
                <th className="py-2 pr-4 font-medium">Model</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {providers.map((p) => (
                <tr key={p.id}>
                  <td className="py-2.5 pr-4 uppercase text-[11px] font-medium text-slate-400">
                    {p.capability}
                  </td>
                  <td className="py-2.5 pr-4">
                    <div className="font-medium text-slate-200">{p.display_name}</div>
                    <div className="text-[11px] text-slate-500">{p.description}</div>
                  </td>
                  <td className="py-2.5 pr-4">
                    {p.execution_mode === 'paid' ? (
                      <span className="badge-paid">
                        <Lock className="h-3 w-3" />
                        PAID
                      </span>
                    ) : (
                      <span className="badge-free">
                        {p.execution_mode === 'local' ? 'LOCAL / FREE' : 'FREE WEB'}
                      </span>
                    )}
                  </td>
                  <td className="py-2.5 pr-4 text-xs">
                    {p.is_default ? (
                      <span className="text-emerald-300 font-medium">Default</span>
                    ) : p.is_enabled ? (
                      <span className="text-slate-200">Enabled</span>
                    ) : (
                      <span className="text-slate-500">Disabled</span>
                    )}
                  </td>
                  <td className="py-2.5 pr-4 font-mono text-xs text-slate-400">
                    {p.model_name || '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
