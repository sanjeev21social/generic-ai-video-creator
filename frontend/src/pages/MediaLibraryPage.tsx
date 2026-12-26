import { FolderOpen } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '../services/api';
import type { MediaAsset } from '../types/api';

export function MediaLibraryPage() {
  const [assets, setAssets] = useState<MediaAsset[]>([]);

  useEffect(() => {
    api.listAssets().then(setAssets).catch(() => undefined);
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold tracking-tight text-white">Media Library</h2>
        <p className="text-sm text-slate-400 mt-1">
          Filesystem-backed assets, sources, and licenses stored in SQLite metadata. Visual,
          audio, subtitle, and MP4 generation start in Phases 5–7.
        </p>
      </div>

      {assets.length === 0 ? (
        <div className="card text-center py-10">
          <FolderOpen className="h-8 w-8 text-slate-600 mx-auto mb-2" />
          <p className="text-sm text-slate-300">No generated assets yet</p>
          <p className="text-xs text-slate-500 mt-1">
            Generated SVGs, diagrams, narration clips, subtitles, and final MP4 videos will appear here.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {assets.map((asset) => (
            <div key={asset.id} className="card space-y-1 text-xs">
              <div className="font-semibold text-white capitalize">{asset.asset_type}</div>
              <div className="font-mono text-slate-400 truncate">{asset.file_path}</div>
              <div className="text-slate-500">License: {asset.license}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
