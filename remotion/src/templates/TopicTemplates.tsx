import React from 'react';
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import type {StructuredSceneSpec} from '../types';

export const ScienceDiagramScene: React.FC<{scene: StructuredSceneSpec}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const t = frame / fps;
  const cx = width * 0.5;
  const cy = height * 0.53;
  const rOrbit = Math.min(width, height) * 0.24;
  const nodes = scene.objects.filter((o) => o.kind === 'label_node').slice(0, 4);
  const labels = nodes.length ? nodes.map((n) => n.label) : ['Input', 'Force', 'Energy', 'Output'];

  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width={width} height={height}>
        {/* Rotating orbital rings mimicking atomic/force diagram */}
        {[0, 60, -60].map((deg, idx) => (
          <ellipse
            key={idx}
            cx={cx}
            cy={cy}
            rx={rOrbit * 1.15}
            ry={rOrbit * 0.42}
            fill="none"
            stroke={idx === 0 ? '#38bdf8' : idx === 1 ? '#fbbf24' : '#a855f7'}
            strokeWidth={2.5}
            opacity={0.55}
            transform={`rotate(${deg + t * (10 + idx * 5)} ${cx} ${cy})`}
          />
        ))}
        {/* Pulsing central nucleus */}
        <circle cx={cx} cy={cy} r={44 + Math.sin(t * 4) * 5} fill="rgba(56,189,248,0.18)" />
        <circle cx={cx} cy={cy} r={30} fill="#020617" stroke="#38bdf8" strokeWidth={4} />
        <text
          x={cx}
          y={cy + 6}
          fill="#f8fafc"
          textAnchor="middle"
          fontSize={16}
          fontWeight={800}
          fontFamily="system-ui, Segoe UI, Arial, sans-serif"
        >
          CORE
        </text>
        {/* Satellite concept nodes */}
        {labels.map((lbl, idx) => {
          const ang = (idx * Math.PI * 2) / labels.length + t * 0.55;
          const x = cx + Math.cos(ang) * rOrbit * 1.3;
          const y = cy + Math.sin(ang) * rOrbit * 0.72;
          return (
            <g key={idx}>
              <line x1={cx} y1={cy} x2={x} y2={y} stroke="rgba(148,163,184,0.45)" strokeWidth={2} strokeDasharray="6 6" />
              <circle cx={x} cy={y} r={14} fill={idx % 2 === 0 ? '#38bdf8' : '#fbbf24'} />
              <text
                x={x}
                y={y + 32}
                fill="#e2e8f0"
                textAnchor="middle"
                fontSize={16}
                fontWeight={700}
                fontFamily="system-ui, Segoe UI, Arial, sans-serif"
              >
                {lbl.slice(0, 18)}
              </text>
            </g>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};

export const EquationGraphScene: React.FC<{scene: StructuredSceneSpec}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {width, height, durationInFrames} = useVideoConfig();
  const progress = interpolate(frame, [0, Math.max(1, durationInFrames * 0.7)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const gx = width * 0.16;
  const gy = height * 0.7;
  const gw = width * 0.68;
  const gh = height * 0.36;

  // Build smooth asymptotic gravitational/exponential curve
  const pts: Array<[number, number]> = [];
  for (let i = 0; i <= 40; i++) {
    const u = i / 40;
    const val = Math.min(1, 0.08 + Math.pow(u, 2.2) * 0.9);
    pts.push([gx + u * gw, gy - val * gh]);
  }
  const pathD = pts.map(([x, y], i) => `${i === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`).join(' ');
  const tracerIdx = Math.min(pts.length - 1, Math.floor(progress * (pts.length - 1)));
  const [tx, ty] = pts[tracerIdx];
  const eq = scene.equation || 'Rs = 2GM / c²';

  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width={width} height={height}>
        {/* Axes */}
        <line x1={gx} y1={gy} x2={gx + gw + 18} y2={gy} stroke="#94a3b8" strokeWidth={3} />
        <line x1={gx} y1={gy} x2={gx} y2={gy - gh - 18} stroke="#94a3b8" strokeWidth={3} />
        {/* Faint grid */}
        {[0.25, 0.5, 0.75, 1].map((f, i) => (
          <line key={i} x1={gx} y1={gy - f * gh} x2={gx + gw} y2={gy - f * gh} stroke="rgba(148,163,184,0.18)" strokeWidth={1.5} />
        ))}
        {/* Animated drawn curve */}
        <path
          d={pathD}
          fill="none"
          stroke="#38bdf8"
          strokeWidth={5}
          strokeDasharray="1600"
          strokeDashoffset={1600 * (1 - progress)}
          strokeLinecap="round"
        />
        {/* Glowing moving dot along curve */}
        <circle cx={tx} cy={ty} r={14} fill="rgba(251,191,36,0.35)" />
        <circle cx={tx} cy={ty} r={7} fill="#fbbf24" />
        {/* Equation pill */}
        <rect
          x={gx + 28}
          y={gy - gh - 6}
          width={Math.max(260, eq.length * 22 + 44)}
          height={64}
          rx={14}
          fill="rgba(2,6,23,0.86)"
          stroke="#fbbf24"
          strokeWidth={2.5}
        />
        <text
          x={gx + 50}
          y={gy - gh + 36}
          fill="#fef3c7"
          fontSize={32}
          fontWeight={800}
          fontFamily="Georgia, Cambria, serif"
        >
          {eq}
        </text>
      </svg>
    </AbsoluteFill>
  );
};

export const HistoricalTimelineScene: React.FC<{scene: StructuredSceneSpec}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps, durationInFrames} = useVideoConfig();
  const lineProg = interpolate(frame, [0, Math.max(1, durationInFrames * 0.6)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const x0 = width * 0.12;
  const x1 = width * 0.88;
  const y = height * 0.54;
  const nodes = scene.objects.filter((o) => o.kind === 'label_node').slice(0, 4);
  const items = nodes.length ? nodes.map((n) => n.label) : ['Origin', 'Discovery', 'Breakthrough', 'Today'];

  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width={width} height={height}>
        <line x1={x0} y1={y} x2={x1} y2={y} stroke="rgba(148,163,184,0.28)" strokeWidth={6} />
        <line
          x1={x0}
          y1={y}
          x2={x0 + (x1 - x0) * lineProg}
          y2={y}
          stroke="#f59e0b"
          strokeWidth={6}
          strokeLinecap="round"
        />
        {items.map((lbl, idx) => {
          const frac = items.length === 1 ? 0.5 : idx / (items.length - 1);
          const nx = x0 + (x1 - x0) * frac;
          const enter = spring({
            frame: Math.max(0, frame - idx * Math.round(fps * 0.45)),
            fps,
            config: {damping: 14, stiffness: 120},
          });
          const above = idx % 2 === 0;
          return (
            <g key={idx} opacity={enter} transform={`translate(0, ${(1 - enter) * 20})`}>
              <circle cx={nx} cy={y} r={24} fill="#f59e0b" stroke="#fff7ed" strokeWidth={3} />
              <text x={nx} y={y + 6} fill="#0f172a" textAnchor="middle" fontSize={18} fontWeight={800}>
                {idx + 1}
              </text>
              <text
                x={nx}
                y={above ? y - 42 : y + 54}
                fill="#fef3c7"
                textAnchor="middle"
                fontSize={20}
                fontWeight={700}
                fontFamily="system-ui, Segoe UI, Arial, sans-serif"
              >
                {lbl.slice(0, 18)}
              </text>
            </g>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};

export const HumanBiologyScene: React.FC<{scene: StructuredSceneSpec}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const t = frame / fps;
  const cx = width * 0.5;
  const topY = height * 0.25;
  const botY = height * 0.78;
  const steps = 16;

  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width={width} height={height}>
        {/* Animated DNA double helix */}
        {Array.from({length: steps}, (_, i) => {
          const frac = i / (steps - 1);
          const y = topY + frac * (botY - topY);
          const phase = frac * Math.PI * 3.2 + t * 2.2;
          const offset = Math.sin(phase) * 115;
          const depth = Math.cos(phase);
          return (
            <g key={i}>
              <line
                x1={cx - offset}
                y1={y}
                x2={cx + offset}
                y2={y}
                stroke="rgba(148,163,184,0.45)"
                strokeWidth={3}
              />
              <circle cx={cx - offset} cy={y} r={10 + depth * 3} fill="#fb7185" opacity={0.82 + depth * 0.16} />
              <circle cx={cx + offset} cy={y} r={10 - depth * 3} fill="#38bdf8" opacity={0.82 - depth * 0.16} />
            </g>
          );
        })}
        {/* Subtle pulse ring */}
        <circle cx={cx} cy={height * 0.52} r={160 + Math.sin(t * 2.5) * 12} fill="none" stroke="rgba(251,113,133,0.22)" strokeWidth={3} />
        {scene.objects.filter((o) => o.kind === 'label_node').slice(0, 2).map((n, i) => (
          <text
            key={n.id}
            x={i === 0 ? cx - 220 : cx + 220}
            y={i === 0 ? height * 0.44 : height * 0.62}
            fill={i === 0 ? '#fecdd3' : '#bae6fd'}
            textAnchor={i === 0 ? 'end' : 'start'}
            fontSize={18}
            fontWeight={700}
            fontFamily="system-ui, Segoe UI, Arial, sans-serif"
          >
            {n.label.slice(0, 20)}
          </text>
        ))}
      </svg>
    </AbsoluteFill>
  );
};

export const GeographyScene: React.FC<{scene: StructuredSceneSpec}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const t = frame / fps;
  const cx = width * 0.5;
  const cy = height * 0.52;
  const r = Math.min(width, height) * 0.27;
  const spin = (t * 24) % 100;

  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width={width} height={height}>
        <defs>
          <radialGradient id="globe-g" cx="38%" cy="35%" r="65%">
            <stop offset="0%" stopColor="#10b981" stopOpacity="0.6" />
            <stop offset="55%" stopColor="#0f766e" stopOpacity="0.55" />
            <stop offset="100%" stopColor="#022c22" stopOpacity="0.95" />
          </radialGradient>
        </defs>
        <circle cx={cx} cy={cy} r={r} fill="url(#globe-g)" stroke="#34d399" strokeWidth={3} />
        {/* Latitude lines */}
        {[-0.6, -0.25, 0.25, 0.6].map((f, i) => (
          <ellipse
            key={i}
            cx={cx}
            cy={cy + f * r}
            rx={r * Math.sqrt(1 - f * f)}
            ry={r * 0.12}
            fill="none"
            stroke="rgba(167,243,208,0.38)"
            strokeWidth={1.8}
          />
        ))}
        {/* Rotating longitude arcs */}
        {[0.25, 0.55, 0.85].map((f, i) => {
          const rx = Math.abs(Math.sin((spin / 100) * Math.PI + f * Math.PI)) * r;
          return (
            <ellipse
              key={i}
              cx={cx}
              cy={cy}
              rx={rx}
              ry={r}
              fill="none"
              stroke="rgba(125,211,252,0.42)"
              strokeWidth={1.8}
            />
          );
        })}
        {/* Sweeping connection arc */}
        <path
          d={`M ${cx - r * 0.55} ${cy - r * 0.2} Q ${cx} ${cy - r * 0.95} ${cx + r * 0.52} ${cy + r * 0.18}`}
          fill="none"
          stroke="#fbbf24"
          strokeWidth={3.5}
          strokeDasharray="16 14"
          strokeDashoffset={-t * 48}
        />
        <circle cx={cx - r * 0.55} cy={cy - r * 0.2} r={7 + Math.sin(t * 4) * 2} fill="#fbbf24" />
        <circle cx={cx + r * 0.52} cy={cy + r * 0.18} r={7 + Math.cos(t * 4) * 2} fill="#38bdf8" />
        {scene.objects.filter((o) => o.kind === 'label_node').slice(0, 2).map((n, i) => (
          <text
            key={n.id}
            x={i === 0 ? cx - r * 0.65 : cx + r * 0.62}
            y={i === 0 ? cy - r * 0.34 : cy + r * 0.34}
            fill="#ecfdf5"
            textAnchor={i === 0 ? 'end' : 'start'}
            fontSize={16}
            fontWeight={700}
            fontFamily="system-ui, Segoe UI, Arial, sans-serif"
          >
            {n.label.slice(0, 18)}
          </text>
        ))}
      </svg>
    </AbsoluteFill>
  );
};

export const TechnologyScene: React.FC<{scene: StructuredSceneSpec}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const t = frame / fps;
  const cx = width * 0.5;
  const cy = height * 0.53;
  const hubSize = Math.min(width, height) * 0.18;

  const arms = [
    {x: cx - 280, y: cy - 110},
    {x: cx + 280, y: cy - 110},
    {x: cx - 280, y: cy + 110},
    {x: cx + 280, y: cy + 110},
  ];
  const nodes = scene.objects.filter((o) => o.kind === 'label_node').slice(0, 4);

  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width={width} height={height}>
        {arms.map((a, i) => {
          const path = `M ${cx} ${cy} L ${a.x} ${cy} L ${a.x} ${a.y}`;
          return (
            <g key={i}>
              <path d={path} fill="none" stroke="rgba(34,211,238,0.35)" strokeWidth={4} />
              <path
                d={path}
                fill="none"
                stroke="#22d3ee"
                strokeWidth={4}
                strokeDasharray="24 60"
                strokeDashoffset={-t * 110 - i * 25}
              />
              <rect
                x={a.x - 64}
                y={a.y - 24}
                width={128}
                height={48}
                rx={12}
                fill="rgba(2,6,23,0.9)"
                stroke="#a855f7"
                strokeWidth={2.5}
              />
              <text
                x={a.x}
                y={a.y + 6}
                fill="#f8fafc"
                textAnchor="middle"
                fontSize={16}
                fontWeight={700}
                fontFamily="system-ui, Segoe UI, Arial, sans-serif"
              >
                {(nodes[i]?.label || `Node ${i + 1}`).slice(0, 14)}
              </text>
            </g>
          );
        })}
        {/* Central pulsing AI / CPU hub */}
        <rect
          x={cx - hubSize / 2}
          y={cy - hubSize / 2}
          width={hubSize}
          height={hubSize}
          rx={22}
          fill="#020617"
          stroke="#22d3ee"
          strokeWidth={4}
        />
        <circle cx={cx} cy={cy} r={22 + Math.sin(t * 5) * 4} fill="#22d3ee" opacity={0.35} />
        <text
          x={cx}
          y={cy + 8}
          fill="#e0f2fe"
          textAnchor="middle"
          fontSize={22}
          fontWeight={800}
          fontFamily="ui-monospace, monospace"
        >
          AI / CPU
        </text>
      </svg>
    </AbsoluteFill>
  );
};

export const GeneralEducationalScene: React.FC<{scene: StructuredSceneSpec}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const pts =
    scene.data_points && scene.data_points.length
      ? scene.data_points.slice(0, 5)
      : [
          {label: 'Concept', value: 48},
          {label: 'Evidence', value: 68},
          {label: 'Impact', value: 84},
          {label: 'Insight', value: 94},
        ];

  const baseY = height * 0.7;
  const maxH = height * 0.34;
  const barW = Math.min(115, width * 0.11);
  const gap = Math.min(48, width * 0.045);
  const totalW = pts.length * barW + (pts.length - 1) * gap;
  const startX = (width - totalW) / 2;

  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width={width} height={height}>
        <line
          x1={startX - 30}
          y1={baseY}
          x2={startX + totalW + 30}
          y2={baseY}
          stroke="rgba(148,163,184,0.45)"
          strokeWidth={3}
        />
        {pts.map((pt, i) => {
          const grow = spring({
            frame: Math.max(0, frame - i * Math.round(fps * 0.18)),
            fps,
            config: {damping: 14, stiffness: 110},
          });
          const bh = Math.max(12, (pt.value / 100) * maxH * grow);
          const bx = startX + i * (barW + gap);
          const col = i === pts.length - 1 ? '#fbbf24' : '#38bdf8';
          return (
            <g key={i}>
              <rect x={bx} y={baseY - bh} width={barW} height={bh} rx={12} fill={col} opacity={0.86} />
              <text
                x={bx + barW / 2}
                y={baseY - bh - 14}
                fill="#f8fafc"
                textAnchor="middle"
                fontSize={20}
                fontWeight={800}
                fontFamily="system-ui, Segoe UI, Arial, sans-serif"
              >
                {Math.round(pt.value * grow)}
              </text>
              <text
                x={bx + barW / 2}
                y={baseY + 28}
                fill="#cbd5e1"
                textAnchor="middle"
                fontSize={16}
                fontWeight={700}
                fontFamily="system-ui, Segoe UI, Arial, sans-serif"
              >
                {pt.label.slice(0, 12)}
              </text>
            </g>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};
