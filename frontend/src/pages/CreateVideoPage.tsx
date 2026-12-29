import { AlertCircle, CheckCircle2, ShieldCheck } from 'lucide-react';
import { FormEvent, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { OutputFolderPicker } from '../components/OutputFolderPicker';
import { api } from '../services/api';
import type { AspectRatio, DirectoryValidation, VideoType, VoiceOption } from '../types/api';

const CATEGORY_PRESETS = [
  'Space and Science',
  'History',
  'Mythology',
  'Technology and Artificial Intelligence',
  'Education',
  'Business and Finance',
  'Geography',
  'Nature and Wildlife',
  'Documentaries',
  'Storytelling',
  'Custom',
];

const LANGUAGE_PRESETS = [
  'English',
  'Hindi',
  'Hinglish',
  'Spanish',
  'French',
  'German',
  'Japanese',
  'Bengali',
  'Tamil',
  'Telugu',
  'Custom',
];

const VISUAL_STYLES = [
  { value: 'animated_educational_documentary', label: 'Animated Educational Documentary' },
  { value: '2d_animation', label: '2D Animation & Diagrams' },
  { value: '3d_motion_graphics', label: '3D-Style Motion Graphics' },
  { value: 'documentary', label: 'Documentary' },
  { value: 'infographic', label: 'Infographic & Data Visuals' },
  { value: 'realistic', label: 'Realistic (Licensed Media)' },
  { value: 'storytelling_illustrated', label: 'Illustrated Storytelling' },
];

export function CreateVideoPage() {
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [topic, setTopic] = useState('');
  const [categoryPreset, setCategoryPreset] = useState('Space and Science');
  const [customCategory, setCustomCategory] = useState('');
  const [videoType, setVideoType] = useState<VideoType>('individual');
  const [durationMin, setDurationMin] = useState(5);
  const [languagePreset, setLanguagePreset] = useState('Hindi');
  const [customLanguage, setCustomLanguage] = useState('');
  const [subtitleSame, setSubtitleSame] = useState(true);
  const [subtitleLanguage, setSubtitleLanguage] = useState('');
  const [audience, setAudience] = useState('general');
  const [voices, setVoices] = useState<VoiceOption[]>([]);
  const [narrationVoice, setNarrationVoice] = useState('');
  const [accent, setAccent] = useState('');
  const [visualStyle, setVisualStyle] = useState('animated_educational_documentary');
  const [aspectRatio, setAspectRatio] = useState<AspectRatio>('16:9');
  const [musicEnabled, setMusicEnabled] = useState(false);
  const [musicTrackId, setMusicTrackId] = useState('');
  const [additionalInstructions, setAdditionalInstructions] = useState('');
  const [useExactScript, setUseExactScript] = useState(false);
  const [outputDir, setOutputDir] = useState('');
  const [outputValidation, setOutputValidation] = useState<DirectoryValidation | null>(null);
  const [outputConfirmed, setOutputConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getDefaultOutputDir()
      .then((res) => {
        if (res.default_output_dir) {
          setOutputDir(res.default_output_dir);
          api
            .validateDir(res.default_output_dir)
            .then((v) => {
              setOutputValidation(v);
              setOutputConfirmed(v.is_valid);
            })
            .catch(() => undefined);
        }
      })
      .catch(() => undefined);

    api
      .listVoices()
      .then((list) => setVoices(list))
      .catch(() => undefined);
  }, []);

  const effectiveCategory =
    categoryPreset === 'Custom' ? customCategory.trim() : categoryPreset;
  const effectiveLanguage =
    languagePreset === 'Custom' ? customLanguage.trim() : languagePreset.trim();
  const effectiveSubtitleLang = subtitleSame
    ? effectiveLanguage
    : subtitleLanguage.trim() || effectiveLanguage;

  const canSubmit =
    Boolean(name.trim()) &&
    Boolean(topic.trim()) &&
    Boolean(effectiveCategory) &&
    Boolean(effectiveLanguage) &&
    Boolean(outputValidation?.is_valid) &&
    !submitting;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!outputValidation?.is_valid) {
      setError('Please select a valid writable output folder before proceeding.');
      return;
    }
    setSubmitting(true);
    try {
      const created = await api.createProject({
        name: name.trim(),
        topic: topic.trim(),
        category: effectiveCategory,
        video_type: videoType,
        duration_target_sec: Math.max(30, durationMin * 60),
        language: effectiveLanguage,
        subtitle_language: effectiveSubtitleLang,
        audience,
        narration_voice: narrationVoice,
        accent,
        visual_style: visualStyle,
        aspect_ratio: aspectRatio,
        music_enabled: musicEnabled,
        music_track_id: musicEnabled && musicTrackId ? musicTrackId : null,
        additional_instructions:
          useExactScript && additionalInstructions.trim()
            ? `[USE_EXACT_SCRIPT]\n${additionalInstructions.trim()}`
            : additionalInstructions.trim(),
        output_base_dir: outputValidation.path,
        output_dir_confirmed: true,
        zero_cost_mode: true,
        budget_usd: 0,
      });
      navigate(`/projects/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create project.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-white">Create Video Project</h2>
          <p className="text-sm text-slate-400 mt-1">
            Configure all inputs, dynamic language settings, and mandatory local output folder.
          </p>
        </div>
        <span className="badge-free">
          <ShieldCheck className="h-3.5 w-3.5" />
          Budget: $0.00 (Zero-Cost Mode)
        </span>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-lg border border-rose-700/50 bg-rose-950/40 px-4 py-3 text-sm text-rose-200">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {/* 1. Core Topic & Category */}
      <section className="card space-y-4">
        <h3 className="text-sm font-semibold text-white">1. Project & Content</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="label">Project Name *</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Space and Science"
              className="w-full"
            />
          </div>
          <div>
            <label className="label">Video Type *</label>
            <select
              value={videoType}
              onChange={(e) => setVideoType(e.target.value as VideoType)}
              className="w-full"
            >
              <option value="individual">Individual Video</option>
              <option value="series">Chapter-Wise Series</option>
            </select>
          </div>
          <div className="md:col-span-2">
            <label className="label">Topic / Subject *</label>
            <input
              type="text"
              required
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="Enter any topic — e.g., Understanding Black Holes, History of the Silk Road..."
              className="w-full"
            />
          </div>
          <div>
            <label className="label">Category *</label>
            <select
              value={categoryPreset}
              onChange={(e) => setCategoryPreset(e.target.value)}
              className="w-full"
            >
              {CATEGORY_PRESETS.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>
          {categoryPreset === 'Custom' ? (
            <div>
              <label className="label">Custom Category *</label>
              <input
                type="text"
                required
                value={customCategory}
                onChange={(e) => setCustomCategory(e.target.value)}
                placeholder="Enter custom category..."
                className="w-full"
              />
            </div>
          ) : (
            <div>
              <label className="label">Target Duration (minutes) *</label>
              <div className="flex gap-2">
                {[5, 10, 15, 20].map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setDurationMin(m)}
                    className={`flex-1 rounded-lg border px-2 py-2 text-xs font-medium transition-colors ${
                      durationMin === m
                        ? 'bg-indigo-600/30 border-indigo-500 text-indigo-200'
                        : 'bg-slate-900 border-slate-700 text-slate-400 hover:text-white'
                    }`}
                  >
                    {m}m
                  </button>
                ))}
                <input
                  type="number"
                  min={1}
                  max={120}
                  value={durationMin}
                  onChange={(e) => setDurationMin(Math.max(1, Number(e.target.value) || 5))}
                  className="w-20 text-center"
                />
              </div>
            </div>
          )}
          {categoryPreset === 'Custom' && (
            <div>
              <label className="label">Target Duration (minutes) *</label>
              <input
                type="number"
                min={1}
                max={120}
                value={durationMin}
                onChange={(e) => setDurationMin(Math.max(1, Number(e.target.value) || 5))}
                className="w-full"
              />
            </div>
          )}
        </div>
      </section>

      {/* 2. Dynamic Language, Audience & Narration */}
      <section className="card space-y-4">
        <h3 className="text-sm font-semibold text-white">
          2. Language, Audience & Narration
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="label">Video Language *</label>
            <select
              required
              value={languagePreset}
              onChange={(e) => setLanguagePreset(e.target.value)}
              className="w-full"
            >
              <option value="">Select a language...</option>
              {LANGUAGE_PRESETS.map((lang) => (
                <option key={lang} value={lang}>
                  {lang}
                </option>
              ))}
            </select>
          </div>
          {languagePreset === 'Custom' ? (
            <div>
              <label className="label">Custom Language *</label>
              <input
                type="text"
                required
                value={customLanguage}
                onChange={(e) => setCustomLanguage(e.target.value)}
                placeholder="e.g., Marathi, Arabic, Portuguese..."
                className="w-full"
              />
            </div>
          ) : (
            <div>
              <label className="label">Target Audience *</label>
              <select
                value={audience}
                onChange={(e) => setAudience(e.target.value)}
                className="w-full"
              >
                <option value="children">Children</option>
                <option value="beginners">Beginners</option>
                <option value="general">General Audience</option>
                <option value="professionals">Professionals</option>
              </select>
            </div>
          )}
          <div>
            <label className="label">Narration Voice (Local Offline)</label>
            <select
              value={narrationVoice}
              onChange={(e) => {
                const chosen = voices.find((v) => v.voice_id === e.target.value);
                setNarrationVoice(e.target.value);
                if (chosen) setAccent(chosen.accent);
              }}
              className="w-full"
            >
              <option value="">Auto-select available local voice</option>
              {voices.map((v) => (
                <option key={v.id} value={v.voice_id}>
                  {v.display_name} ({v.accent} · {v.gender})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label">Accent</label>
            <input
              type="text"
              value={accent}
              onChange={(e) => setAccent(e.target.value)}
              placeholder="e.g., en_US, en_GB, en_IN, hi_IN"
              className="w-full"
            />
          </div>
          <div className="md:col-span-2 flex flex-col sm:flex-row sm:items-center gap-4">
            <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={subtitleSame}
                onChange={(e) => setSubtitleSame(e.target.checked)}
                className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-indigo-600"
              />
              Subtitle language matches video language
            </label>
            {!subtitleSame && (
              <input
                type="text"
                value={subtitleLanguage}
                onChange={(e) => setSubtitleLanguage(e.target.value)}
                placeholder="Subtitle language (e.g., English, Spanish, Hindi)"
                className="flex-1"
              />
            )}
          </div>
        </div>
      </section>

      {/* 3. Visual Style, Format & Music */}
      <section className="card space-y-4">
        <h3 className="text-sm font-semibold text-white">
          3. Visual Style, Format & Background Music
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="label">Visual Style</label>
            <select
              value={visualStyle}
              onChange={(e) => setVisualStyle(e.target.value)}
              className="w-full"
            >
              {VISUAL_STYLES.map((style) => (
                <option key={style.value} value={style.value}>
                  {style.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label">Aspect Ratio</label>
            <div className="flex gap-2">
              {(['16:9', '9:16', '1:1'] as AspectRatio[]).map((ratio) => (
                <button
                  key={ratio}
                  type="button"
                  onClick={() => setAspectRatio(ratio)}
                  className={`flex-1 rounded-lg border py-2 text-xs font-medium transition-colors ${
                    aspectRatio === ratio
                      ? 'bg-indigo-600/30 border-indigo-500 text-indigo-200'
                      : 'bg-slate-900 border-slate-700 text-slate-400 hover:text-white'
                  }`}
                >
                  {ratio}
                </button>
              ))}
            </div>
          </div>
          <div className="md:col-span-2 flex flex-col sm:flex-row sm:items-center gap-4">
            <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={musicEnabled}
                onChange={(e) => setMusicEnabled(e.target.checked)}
                className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-indigo-600"
              />
              Enable copyright-safe background music (optional)
            </label>
            {musicEnabled && (
              <input
                type="text"
                value={musicTrackId}
                onChange={(e) => setMusicTrackId(e.target.value)}
                placeholder="Track ID or filename (local music library)"
                className="flex-1"
              />
            )}
          </div>
          <div className="md:col-span-2 space-y-2">
            <label className="label">Optional Content / Context / Script (Recommended for Best Accuracy)</label>
            <textarea
              rows={5}
              value={additionalInstructions}
              onChange={(e) => setAdditionalInstructions(e.target.value)}
              placeholder="Paste your topic notes, key facts, story outline, or full script (in Hindi, Hinglish, English, or any language). Leave blank to let AI research automatically."
              className="w-full"
            />
            <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={useExactScript}
                onChange={(e) => setUseExactScript(e.target.checked)}
                className="h-4 w-4 rounded border-slate-600 bg-slate-900 text-indigo-600"
              />
              Use my text directly as the spoken narration (skips AI rewriting — keeps 100% exact wording & language)
            </label>
          </div>
        </div>
      </section>

      {/* 4. Mandatory Output Folder */}
      <section className="card space-y-3 border-indigo-500/40">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">
            4. Mandatory Output Folder *
          </h3>
          {outputConfirmed && outputValidation?.is_valid && (
            <span className="badge-free">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Confirmed
            </span>
          )}
        </div>
        <p className="text-xs text-slate-400">
          Every project stores research, scripts, storyboards, images, audio, subtitles, scenes,
          thumbnails, final MP4, metadata, and reports inside this selected local folder.
        </p>
        <OutputFolderPicker
          value={outputDir}
          confirmed={outputConfirmed}
          validation={outputValidation}
          onChange={(path, val, conf) => {
            setOutputDir(path);
            setOutputValidation(val);
            setOutputConfirmed(conf);
          }}
        />
      </section>

      {/* 5. Cost & Submission */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 card">
        <div className="text-xs text-slate-400">
          <span className="text-emerald-300 font-semibold">Zero-Cost Mode enforced.</span> Paid
          providers are disabled globally and require explicit activation in Settings.
        </div>
        <button type="submit" disabled={!canSubmit} className="btn-primary px-6 py-2.5">
          {submitting ? 'Creating Project...' : 'Create Project & Folders'}
        </button>
      </div>
    </form>
  );
}
