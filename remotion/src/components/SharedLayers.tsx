import React, {useMemo} from 'react';
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import type {
  BackgroundStyle,
  CameraMovement,
  SubtitleCueSpec,
  TextOverlaySpec,
} from '../types';

const PALETTES: Record<
  BackgroundStyle,
  {bg1: string; bg2: string; glow1: string; glow2: string; starColor: string}
> = {
  deep_space: {
    bg1: '#02040f',
    bg2: '#09122e',
    glow1: 'rgba(56, 189, 248, 0.22)',
    glow2: 'rgba(245, 158, 11, 0.16)',
    starColor: '#e2e8f0',
  },
  nebula_cosmic: {
    bg1: '#070316',
    bg2: '#1a0c38',
    glow1: 'rgba(168, 85, 247, 0.25)',
    glow2: 'rgba(56, 189, 248, 0.20)',
    starColor: '#f1f5f9',
  },
  obsidian_gold: {
    bg1: '#140b07',
    bg2: '#2d1810',
    glow1: 'rgba(245, 158, 11, 0.20)',
    glow2: 'rgba(244, 63, 94, 0.14)',
    starColor: '#fde68a',
  },
  emerald_earth: {
    bg1: '#031512',
    bg2: '#0a2f2a',
    glow1: 'rgba(16, 185, 129, 0.22)',
    glow2: 'rgba(56, 189, 248, 0.18)',
    starColor: '#a7f3d0',
  },
  cyber_grid: {
    bg1: '#04091a',
    bg2: '#0c1b3b',
    glow1: 'rgba(34, 211, 238, 0.22)',
    glow2: 'rgba(168, 85, 247, 0.18)',
    starColor: '#67e8f9',
  },
  bio_slate: {
    bg1: '#06111f',
    bg2: '#102840',
    glow1: 'rgba(251, 113, 133, 0.20)',
    glow2: 'rgba(56, 189, 248, 0.18)',
    starColor: '#fecdd3',
  },
  clean_studio: {
    bg1: '#090f24',
    bg2: '#162447',
    glow1: 'rgba(99, 102, 241, 0.22)',
    glow2: 'rgba(251, 191, 36, 0.16)',
    starColor: '#e2e8f0',
  },
};

function seeded(seed: number): () => number {
  let s = seed % 2147483647;
  if (s <= 0) s += 2147483646;
  return () => {
    s = (s * 16807) % 2147483647;
    return (s - 1) / 2147483646;
  };
}

export const AnimatedBackground: React.FC<{
  styleName: BackgroundStyle;
  seed?: number;
}> = ({styleName, seed = 42}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const pal = PALETTES[styleName] ?? PALETTES.deep_space;
  const t = frame / fps;

  const stars = useMemo(() => {
    const rand = seeded(seed * 97 + 13);
    return Array.from({length: 90}, (_, i) => ({
      x: rand() * width,
      y: rand() * height,
      r: 0.9 + rand() * 2.4,
      speed: 4 + rand() * 14,
      twinkle: rand() * Math.PI * 2,
      layer: i % 3,
    }));
  }, [seed, width, height]);

  const nebulaShiftX = Math.sin(t * 0.25) * 45;
  const nebulaShiftY = Math.cos(t * 0.2) * 28;
  const gridOffset = (frame * 0.6) % 72;

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(circle at 50% 42%, ${pal.bg2} 0%, ${pal.bg1} 75%)`,
        overflow: 'hidden',
      }}
    >
      {/* Drifting nebula / ambient glow layers */}
      <div
        style={{
          position: 'absolute',
          width: width * 0.72,
          height: width * 0.72,
          borderRadius: '50%',
          left: width * 0.14 + nebulaShiftX,
          top: height * 0.02 + nebulaShiftY,
          background: `radial-gradient(circle, ${pal.glow1} 0%, transparent 65%)`,
          filter: 'blur(36px)',
        }}
      />
      <div
        style={{
          position: 'absolute',
          width: width * 0.56,
          height: width * 0.56,
          borderRadius: '50%',
          right: -width * 0.08 - nebulaShiftX * 0.7,
          bottom: -height * 0.12 - nebulaShiftY * 0.6,
          background: `radial-gradient(circle, ${pal.glow2} 0%, transparent 65%)`,
          filter: 'blur(42px)',
        }}
      />

      {/* Subtle animated grid for tech/studio/science themes */}
      {(styleName === 'cyber_grid' || styleName === 'clean_studio' || styleName === 'bio_slate') && (
        <svg
          width={width}
          height={height}
          style={{position: 'absolute', inset: 0, opacity: 0.14}}
        >
          <defs>
            <pattern
              id={`grid-${seed}`}
              width="72"
              height="72"
              patternUnits="userSpaceOnUse"
              patternTransform={`translate(${gridOffset}, ${gridOffset * 0.5})`}
            >
              <path
                d="M 72 0 L 0 0 0 72"
                fill="none"
                stroke="#38bdf8"
                strokeWidth="1"
              />
            </pattern>
          </defs>
          <rect width={width} height={height} fill={`url(#grid-${seed})`} />
        </svg>
      )}

      {/* Parallax twinkling starfield / floating particles */}
      <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
        {stars.map((s, idx) => {
          const px = ((s.x - t * s.speed) % width + width) % width;
          const py = ((s.y + Math.sin(t * 0.4 + s.twinkle) * 4) % height + height) % height;
          const opacity = 0.28 + 0.65 * (0.5 + 0.5 * Math.sin(t * 2.1 + s.twinkle));
          return (
            <circle
              key={idx}
              cx={px}
              cy={py}
              r={s.r}
              fill={pal.starColor}
              opacity={opacity}
            />
          );
        })}
      </svg>

      {/* Subtle cinematic vignette */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'radial-gradient(ellipse at center, transparent 52%, rgba(0,0,0,0.58) 100%)',
          pointerEvents: 'none',
        }}
      />
    </AbsoluteFill>
  );
};

export const CameraRig: React.FC<{
  movement: CameraMovement;
  durationFrames: number;
  children: React.ReactNode;
}> = ({movement, durationFrames, children}) => {
  const frame = useCurrentFrame();
  const progress = interpolate(frame, [0, Math.max(1, durationFrames - 1)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  let scale = 1;
  let tx = 0;
  let ty = 0;

  switch (movement) {
    case 'push_in':
      scale = interpolate(progress, [0, 1], [1.0, 1.1]);
      break;
    case 'pull_out':
      scale = interpolate(progress, [0, 1], [1.11, 1.0]);
      break;
    case 'pan_left':
      scale = 1.08;
      tx = interpolate(progress, [0, 1], [28, -28]);
      break;
    case 'pan_right':
      scale = 1.08;
      tx = interpolate(progress, [0, 1], [-28, 28]);
      break;
    case 'tilt_up':
      scale = 1.08;
      ty = interpolate(progress, [0, 1], [22, -22]);
      break;
    case 'orbit_drift':
      scale = interpolate(progress, [0, 0.5, 1], [1.03, 1.09, 1.04]);
      tx = Math.sin(progress * Math.PI * 2) * 16;
      ty = Math.cos(progress * Math.PI * 2) * 10;
      break;
    default:
      scale = 1.0;
  }

  return (
    <AbsoluteFill
      style={{
        transform: `translate(${tx}px, ${ty}px) scale(${scale})`,
        transformOrigin: 'center center',
      }}
    >
      {children}
    </AbsoluteFill>
  );
};

export const AnimatedHeader: React.FC<{
  category: string;
  title: string;
  sceneNumber: number;
  accentColor: string;
}> = ({category, title, sceneNumber, accentColor}) => {
  const frame = useCurrentFrame();
  const {fps, height} = useVideoConfig();
  const enter = spring({frame, fps, config: {damping: 16, stiffness: 120}});
  const y = interpolate(enter, [0, 1], [-24, 0]);
  const op = interpolate(enter, [0, 1], [0, 1]);

  return (
    <div
      style={{
        position: 'absolute',
        top: Math.round(height * 0.045),
        left: Math.round(height * 0.055),
        right: Math.round(height * 0.055),
        display: 'flex',
        flexDirection: 'column',
        gap: 8,
        transform: `translateY(${y}px)`,
        opacity: op,
        pointerEvents: 'none',
      }}
    >
      <div style={{display: 'flex', alignItems: 'center', gap: 10}}>
        <span
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 8,
            padding: '5px 14px',
            borderRadius: 999,
            backgroundColor: 'rgba(2, 6, 23, 0.72)',
            border: `1.5px solid ${accentColor}`,
            color: '#e2e8f0',
            fontSize: Math.max(13, Math.round(height * 0.02)),
            fontWeight: 700,
            letterSpacing: 1.8,
            textTransform: 'uppercase',
            fontFamily: 'system-ui, -apple-system, Segoe UI, Arial, sans-serif',
          }}
        >
          <span
            style={{
              width: 8,
              height: 8,
              borderRadius: '50%',
              backgroundColor: accentColor,
            }}
          />
          {category} · PART {String(sceneNumber).padStart(2, '0')}
        </span>
      </div>
      <div
        style={{
          fontSize: Math.max(24, Math.round(height * 0.048)),
          fontWeight: 800,
          color: '#f8fafc',
          textShadow: '0 4px 18px rgba(0,0,0,0.75)',
          fontFamily: 'system-ui, -apple-system, Segoe UI, Arial, sans-serif',
          letterSpacing: -0.4,
          maxWidth: '78%',
        }}
      >
        {title}
      </div>
    </div>
  );
};

export const AnimatedLabelsLayer: React.FC<{
  overlays: TextOverlaySpec[];
}> = ({overlays}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const labels = overlays.filter((o) => o.role === 'label' || o.role === 'callout' || o.role === 'stat');
  const leftLabels = labels.filter((l) => l.position === 'left');
  const rightLabels = labels.filter((l) => l.position !== 'left');

  const renderChip = (item: TextOverlaySpec, idx: number, side: 'left' | 'right') => {
    const startFrame = Math.round(item.start_sec * fps);
    const localFrame = frame - startFrame;
    if (localFrame < 0) return null;
    const enter = spring({
      frame: localFrame,
      fps,
      config: {damping: 14, stiffness: 130},
    });
    const tx = interpolate(enter, [0, 1], [side === 'left' ? -30 : 30, 0]);
    const color = item.color || (side === 'left' ? '#38bdf8' : '#fbbf24');
    return (
      <div
        key={`${side}-${idx}`}
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: 10,
          padding: '8px 14px',
          borderRadius: 12,
          backgroundColor: 'rgba(2, 6, 23, 0.78)',
          border: `1.5px solid ${color}`,
          boxShadow: `0 0 18px ${color}33`,
          transform: `translateX(${tx}px)`,
          opacity: enter,
          maxWidth: Math.round(width * 0.25),
          color: '#f8fafc',
          fontSize: Math.max(13, Math.round(height * 0.021)),
          fontWeight: 700,
          fontFamily: 'system-ui, -apple-system, Segoe UI, Arial, sans-serif',
        }}
      >
        <span
          style={{
            width: 8,
            height: 8,
            borderRadius: '50%',
            backgroundColor: color,
            flexShrink: 0,
          }}
        />
        <span>{item.text}</span>
      </div>
    );
  };

  return (
    <>
      <div
        style={{
          position: 'absolute',
          left: Math.round(width * 0.045),
          top: Math.round(height * 0.34),
          display: 'flex',
          flexDirection: 'column',
          gap: 14,
          pointerEvents: 'none',
        }}
      >
        {leftLabels.map((l, i) => renderChip(l, i, 'left'))}
      </div>
      <div
        style={{
          position: 'absolute',
          right: Math.round(width * 0.045),
          top: Math.round(height * 0.34),
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'flex-end',
          gap: 14,
          pointerEvents: 'none',
        }}
      >
        {rightLabels.map((l, i) => renderChip(l, i, 'right'))}
      </div>
    </>
  );
};

export const SubtitleOverlay: React.FC<{
  subtitles: SubtitleCueSpec[];
  timeOffsetSec?: number;
  accentColor?: string;
}> = ({subtitles, timeOffsetSec = 0, accentColor = '#fbbf24'}) => {
  const frame = useCurrentFrame();
  const {fps, height, width} = useVideoConfig();
  const now = frame / fps + timeOffsetSec;
  const active = subtitles.find((s) => now >= s.start_sec && now <= s.end_sec + 0.08);
  if (!active) return null;

  const words = active.text.trim().split(/\s+/).filter(Boolean);
  const progress = Math.max(
    0,
    Math.min(1, (now - active.start_sec) / Math.max(0.2, active.end_sec - active.start_sec)),
  );
  const activeWordIdx = Math.min(words.length - 1, Math.floor(progress * words.length));

  return (
    <div
      style={{
        position: 'absolute',
        bottom: Math.round(height * 0.065),
        left: Math.round(width * 0.08),
        right: Math.round(width * 0.08),
        display: 'flex',
        justifyContent: 'center',
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          backgroundColor: 'rgba(2, 6, 23, 0.82)',
          border: '1px solid rgba(148, 163, 184, 0.28)',
          borderRadius: 14,
          padding: '10px 22px',
          maxWidth: '90%',
          textAlign: 'center',
          fontSize: Math.max(18, Math.round(height * 0.033)),
          lineHeight: 1.32,
          fontWeight: 800,
          fontFamily: 'system-ui, -apple-system, Segoe UI, Arial, sans-serif',
          textShadow: '0 2px 8px rgba(0,0,0,0.9)',
          boxShadow: '0 10px 30px rgba(0,0,0,0.45)',
        }}
      >
        {words.map((w, i) => (
          <span
            key={i}
            style={{
              color: i <= activeWordIdx ? (i === activeWordIdx ? accentColor : '#ffffff') : 'rgba(226,232,240,0.68)',
              marginRight: '0.28em',
            }}
          >
            {w}
          </span>
        ))}
      </div>
    </div>
  );
};

export const ProgressBar: React.FC<{
  progress: number;
  accentColor: string;
  secondaryColor: string;
}> = ({progress, accentColor, secondaryColor}) => {
  const clamped = Math.max(0, Math.min(1, progress));
  return (
    <div
      style={{
        position: 'absolute',
        left: 0,
        right: 0,
        bottom: 0,
        height: 6,
        backgroundColor: 'rgba(15, 23, 42, 0.75)',
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          width: `${clamped * 100}%`,
          height: '100%',
          background: `linear-gradient(90deg, ${accentColor}, ${secondaryColor})`,
          boxShadow: `0 0 10px ${accentColor}`,
        }}
      />
    </div>
  );
};
