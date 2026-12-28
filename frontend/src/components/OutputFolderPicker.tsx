import {
  AlertCircle,
  CheckCircle2,
  Folder,
  FolderPlus,
  FolderSearch,
  Home,
  ArrowUp,
  X,
} from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { api } from '../services/api';
import type { DirectoryBrowseResponse, DirectoryValidation } from '../types/api';

interface OutputFolderPickerProps {
  value: string;
  confirmed: boolean;
  validation: DirectoryValidation | null;
  onChange: (path: string, validation: DirectoryValidation | null, confirmed: boolean) => void;
}

export function OutputFolderPicker({
  value,
  validation,
  onChange,
}: OutputFolderPickerProps) {
  const [busy, setBusy] = useState(false);
  const [browserOpen, setBrowserOpen] = useState(false);
  const [browseData, setBrowseData] = useState<DirectoryBrowseResponse | null>(null);
  const [newFolderName, setNewFolderName] = useState('');
  const [browserError, setBrowserError] = useState<string | null>(null);
  const debounceRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (debounceRef.current !== null) {
        window.clearTimeout(debounceRef.current);
      }
    };
  }, []);

  const validatePath = async (target: string) => {
    const trimmed = target.trim();
    if (!trimmed) {
      onChange('', null, false);
      return;
    }
    setBusy(true);
    try {
      const result = await api.validateDir(trimmed);
      onChange(result.path || trimmed, result, result.is_valid);
    } catch (err) {
      onChange(
        trimmed,
        {
          path: trimmed,
          exists: false,
          is_directory: false,
          is_writable: false,
          free_space_gb: 0,
          is_valid: false,
          error: err instanceof Error ? err.message : 'Validation failed.',
        },
        false
      );
    } finally {
      setBusy(false);
    }
  };

  const handleInputChange = (next: string) => {
    onChange(next, null, false);
    if (debounceRef.current !== null) {
      window.clearTimeout(debounceRef.current);
    }
    if (next.trim()) {
      debounceRef.current = window.setTimeout(() => {
        validatePath(next);
      }, 450);
    }
  };

  const handleNativePick = async () => {
    setBusy(true);
    try {
      const res = await api.selectNativeDir();
      if (res.selected && res.path) {
        if (res.validation) {
          onChange(res.path, res.validation, res.validation.is_valid);
        } else {
          await validatePath(res.path);
        }
      }
    } catch {
      // Fallback gracefully to in-app browser
      await openBrowser(value || undefined);
    } finally {
      setBusy(false);
    }
  };

  const openBrowser = async (path?: string) => {
    setBrowserError(null);
    setBrowserOpen(true);
    try {
      const data = await api.browseDir(path);
      setBrowseData(data);
    } catch (err) {
      setBrowserError(err instanceof Error ? err.message : 'Unable to browse directory.');
    }
  };

  const handleCreateFolder = async () => {
    if (!browseData || !newFolderName.trim()) return;
    setBrowserError(null);
    try {
      const created = await api.createDir(browseData.current_path, newFolderName.trim());
      setNewFolderName('');
      const refreshed = await api.browseDir(created.path);
      setBrowseData(refreshed);
    } catch (err) {
      setBrowserError(err instanceof Error ? err.message : 'Could not create folder.');
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-col sm:flex-row gap-2">
        <input
          type="text"
          value={value}
          onChange={(e) => handleInputChange(e.target.value)}
          placeholder="C:\Users\you\Videos\AI-Videos"
          className="flex-1 font-mono text-xs"
        />
        <button
          type="button"
          onClick={() => validatePath(value)}
          disabled={busy || !value.trim()}
          className="btn-secondary shrink-0"
        >
          {busy ? 'Checking...' : 'Validate'}
        </button>
        <button
          type="button"
          onClick={handleNativePick}
          disabled={busy}
          className="btn-secondary shrink-0"
        >
          <FolderSearch className="h-4 w-4" />
          Choose Folder
        </button>
        <button
          type="button"
          onClick={() => openBrowser(value || undefined)}
          className="btn-secondary shrink-0"
        >
          <Folder className="h-4 w-4" />
          Browse
        </button>
      </div>

      {validation && (
        <div
          className={`flex items-start gap-2.5 rounded-lg border px-3 py-2 text-xs ${
            validation.is_valid
              ? 'bg-emerald-950/30 border-emerald-700/40 text-emerald-200'
              : 'bg-rose-950/30 border-rose-700/40 text-rose-200'
          }`}
        >
          {validation.is_valid ? (
            <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5 text-emerald-400" />
          ) : (
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-rose-400" />
          )}
          <div className="min-w-0">
            {validation.is_valid ? (
              <span>
                Writable directory confirmed ({validation.free_space_gb} GB free). Project
                subfolders will be created under{' '}
                <code className="font-mono text-emerald-300">{validation.path}</code>.
              </span>
            ) : (
              <span>{validation.error || 'Directory is invalid or not writable.'}</span>
            )}
          </div>
        </div>
      )}

      {browserOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-2xl rounded-xl border border-slate-700 bg-slate-900 shadow-2xl overflow-hidden">
            <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Folder className="h-4 w-4 text-indigo-400" />
                Select or Create Output Folder
              </div>
              <button
                type="button"
                onClick={() => setBrowserOpen(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="p-4 space-y-3">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => browseData?.home_path && openBrowser(browseData.home_path)}
                  className="btn-secondary px-2.5 py-1.5"
                  title="Home"
                >
                  <Home className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  disabled={!browseData?.parent_path}
                  onClick={() =>
                    browseData?.parent_path && openBrowser(browseData.parent_path)
                  }
                  className="btn-secondary px-2.5 py-1.5"
                  title="Parent folder"
                >
                  <ArrowUp className="h-4 w-4" />
                </button>
                <div className="flex-1 truncate rounded-lg bg-slate-950 border border-slate-800 px-3 py-1.5 font-mono text-xs text-slate-300">
                  {browseData?.current_path || 'Loading...'}
                </div>
              </div>

              {browserError && (
                <div className="rounded-lg bg-rose-950/40 border border-rose-700/40 px-3 py-2 text-xs text-rose-200">
                  {browserError}
                </div>
              )}

              <div className="h-60 overflow-y-auto rounded-lg border border-slate-800 bg-slate-950 divide-y divide-slate-800/70">
                {browseData?.entries.length === 0 && (
                  <p className="p-4 text-xs text-slate-500">No visible subfolders here.</p>
                )}
                {browseData?.entries.map((entry) => (
                  <button
                    key={entry.path}
                    type="button"
                    onClick={() => openBrowser(entry.path)}
                    className="w-full flex items-center justify-between px-3 py-2 text-left text-sm hover:bg-slate-800/60 transition-colors"
                  >
                    <span className="flex items-center gap-2 truncate">
                      <Folder className="h-4 w-4 text-indigo-400 shrink-0" />
                      <span className="truncate">{entry.name}</span>
                    </span>
                    {!entry.writable && (
                      <span className="text-[10px] text-rose-400">Read-only</span>
                    )}
                  </button>
                ))}
              </div>

              <div className="flex gap-2">
                <input
                  type="text"
                  value={newFolderName}
                  onChange={(e) => setNewFolderName(e.target.value)}
                  placeholder="New folder name..."
                  className="flex-1"
                />
                <button
                  type="button"
                  onClick={handleCreateFolder}
                  disabled={!newFolderName.trim()}
                  className="btn-secondary"
                >
                  <FolderPlus className="h-4 w-4" />
                  Create Folder
                </button>
              </div>
            </div>

            <div className="flex justify-end gap-2 px-4 py-3 border-t border-slate-800 bg-slate-900/80">
              <button
                type="button"
                onClick={() => setBrowserOpen(false)}
                className="btn-secondary"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!browseData}
                onClick={async () => {
                  if (!browseData) return;
                  await validatePath(browseData.current_path);
                  setBrowserOpen(false);
                }}
                className="btn-primary"
              >
                Use This Folder
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
