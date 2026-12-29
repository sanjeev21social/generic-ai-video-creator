import React, {useMemo} from 'react';
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import type {StructuredSceneSpec} from '../types';

/**
 * Animated Black Hole scene featuring:
 * - Rotating event horizon & shimmering photon sphere
 * - Multi-layered swirling relativistic accretion disk (with front/back depth)
 * - Animated gravitational lensing curved light rays bending around the horizon
 * - Orbiting matter particles spiraling inward
 * - Crisp animated explanatory diagram labels
 */
export const BlackHoleScene: React.FC<{scene: StructuredSceneSpec}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const t = frame / fps;
  const cx = width * 0.5;
  const cy = height * 0.52;
  const rHorizon = Math.min(width, height) * 0.145;

  const intro = spring({frame, fps, config: {damping: 18, stiffness: 80}});
  const diskSpin = t * 52;
  const photonPulse = 1 + 0.045 * Math.sin(t * 3.8);
  const rayProgress = (t * 0.38) % 1;

  const particles = useMemo(() => {
    return Array.from({length: 48}, (_, i) => {
      const baseAngle = (Math.PI * 2 * i) / 48;
      const radiusFactor = 1.35 + (i % 7) * 0.24;
      const speed = 0.75 + (i % 5) * 0.22;
      return {baseAngle, radiusFactor, speed, size: 2 + (i % 4)};
    });
  }, []);

  const lensingRays = [-1.45, -1.05, -0.68, 0.68, 1.05, 1.45];
  const labelIn = interpolate(frame, [fps * 0.8, fps * 1.5], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const labelOut = interpolate(frame, [fps * 5.2, fps * 6.2], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const labelPhase = labelIn * labelOut;

  const combinedText = `${scene.title} ${scene.narration_text}`.toLowerCase();
  const emphasizeLensing = combinedText.includes('lens') || combinedText.includes('bend');
  const emphasizeHorizon = combinedText.includes('horizon') || combinedText.includes('escape');

  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width={width} height={height} style={{position: 'absolute', inset: 0}}>
        <defs>
          <radialGradient id="bh-halo" cx="50%" cy="50%" r="50%">
            <stop offset="28%" stopColor="#f59e0b" stopOpacity="0.62" />
            <stop offset="55%" stopColor="#38bdf8" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#020617" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="disk-grad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#f97316" stopOpacity="0.25" />
            <stop offset="30%" stopColor="#fbbf24" stopOpacity="0.95" />
            <stop offset="55%" stopColor="#fff7ed" stopOpacity="0.98" />
            <stop offset="80%" stopColor="#fb923c" stopOpacity="0.88" />
            <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.35" />
          </linearGradient>
          <linearGradient id="lens-grad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.1" />
            <stop offset="50%" stopColor="#7dd3fc" stopOpacity="0.95" />
            <stop offset="100%" stopColor="#fbbf24" stopOpacity="0.2" />
          </linearGradient>
          <filter id="glow-soft" x="-40%" y="-40%" width="180%" height="180%">
            <feGaussianBlur stdDeviation="8" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
          {/* Clip to show back half of disk behind event horizon, front half in front */}
          <clipPath id="disk-front-clip">
            <rect x={0} y={cy} width={width} height={height - cy} />
          </clipPath>
          <clipPath id="disk-back-clip">
            <rect x={0} y={0} width={width} height={cy} />
          </clipPath>
        </defs>

        <g transform={`translate(${cx}, ${cy}) scale(${0.86 + 0.14 * intro}) translate(${-cx}, ${-cy})`}>
          {/* Ambient relativistic halo */}
          <circle
            cx={cx}
            cy={cy}
            r={rHorizon * 3.1 * photonPulse}
            fill="url(#bh-halo)"
          />

          {/* Gravitational lensing warped Einstein ring arcs (top & bottom) */}
          <ellipse
            cx={cx}
            cy={cy}
            rx={rHorizon * 1.48}
            ry={rHorizon * 1.62}
            fill="none"
            stroke="#fbbf24"
            strokeWidth={emphasizeLensing ? 10 : 6}
            opacity={0.34 + 0.12 * Math.sin(t * 2.5)}
            filter="url(#glow-soft)"
          />
          <ellipse
            cx={cx}
            cy={cy}
            rx={rHorizon * 1.24}
            ry={rHorizon * 1.31}
            fill="none"
            stroke="#fed7aa"
            strokeWidth={5}
            opacity={0.55}
            transform={`rotate(${t * 14} ${cx} ${cy})`}
            strokeDasharray="110 38"
          />

          {/* Animated bent light rays demonstrating gravitational lensing */}
          {lensingRays.map((factor, idx) => {
            const startX = cx - width * 0.46;
            const endX = cx + width * 0.46;
            const baseY = cy + factor * rHorizon * 1.25;
            const bendY = cy + factor * rHorizon * (emphasizeLensing ? 2.15 : 1.75);
            const d = `M ${startX} ${baseY} Q ${cx} ${bendY} ${endX} ${baseY}`;
            const dashOffset = -(rayProgress * 520 + idx * 60);
            return (
              <g key={idx} opacity={emphasizeLensing ? 0.92 : 0.46}>
                <path
                  d={d}
                  fill="none"
                  stroke="#38bdf8"
                  strokeWidth={emphasizeLensing ? 2.6 : 1.5}
                  strokeOpacity={0.28}
                />
                <path
                  d={d}
                  fill="none"
                  stroke="url(#lens-grad)"
                  strokeWidth={emphasizeLensing ? 3.5 : 2.2}
                  strokeDasharray="70 240"
                  strokeDashoffset={dashOffset}
                  strokeLinecap="round"
                />
              </g>
            );
          })}

          {/* BACK half of swirling accretion disk */}
          <g clipPath="url(#disk-back-clip)" transform={`rotate(-11 ${cx} ${cy})`}>
            {[2.85, 2.35, 1.92].map((mult, idx) => (
              <ellipse
                key={idx}
                cx={cx}
                cy={cy}
                rx={rHorizon * mult}
                ry={rHorizon * mult * 0.28}
                fill="none"
                stroke="url(#disk-grad)"
                strokeWidth={22 - idx * 4}
                opacity={0.45 + idx * 0.16}
                strokeDasharray={`${160 + idx * 45} ${42 + idx * 14}`}
                strokeDashoffset={-diskSpin * (1.2 + idx * 0.4)}
                filter="url(#glow-soft)"
              />
            ))}
          </g>

          {/* In-falling glowing matter particles */}
          <g transform={`rotate(-11 ${cx} ${cy})`}>
            {particles.map((pt, i) => {
              const angle = pt.baseAngle + t * pt.speed;
              const spiral = Math.sin(t * 0.8 + i) * 0.08;
              const rx = rHorizon * (pt.radiusFactor + spiral);
              const ry = rx * 0.28;
              const px = cx + Math.cos(angle) * rx;
              const py = cy + Math.sin(angle) * ry;
              const inFront = Math.sin(angle) > 0;
              if (inFront) return null;
              return (
                <circle
                  key={`b-${i}`}
                  cx={px}
                  cy={py}
                  r={pt.size}
                  fill={i % 3 === 0 ? '#fef3c7' : i % 2 === 0 ? '#fb923c' : '#38bdf8'}
                  opacity={0.78}
                />
              );
            })}
          </g>

          {/* Event Horizon (deep pitch-black core + glowing photon sphere edge) */}
          <circle
            cx={cx}
            cy={cy}
            r={rHorizon * 1.12 * photonPulse}
            fill="none"
            stroke={emphasizeHorizon ? '#38bdf8' : '#fbbf24'}
            strokeWidth={emphasizeHorizon ? 4 : 2.5}
            strokeDasharray={emphasizeHorizon ? '14 10' : undefined}
            opacity={0.85}
            transform={`rotate(${-t * 22} ${cx} ${cy})`}
          />
          <circle
            cx={cx}
            cy={cy}
            r={rHorizon * 1.03}
            fill="#000000"
            stroke="#fbbf24"
            strokeWidth={5}
            filter="url(#glow-soft)"
          />
          <circle cx={cx} cy={cy} r={rHorizon} fill="#000000" />

          {/* Tiny pulsing singularity hint inside event horizon */}
          <circle
            cx={cx}
            cy={cy}
            r={4 + 2.5 * Math.sin(t * 5)}
            fill="#38bdf8"
            opacity={0.6 + 0.35 * Math.sin(t * 5)}
            filter="url(#glow-soft)"
          />

          {/* FRONT half of swirling accretion disk (passes IN FRONT of black hole shadow!) */}
          <g clipPath="url(#disk-front-clip)" transform={`rotate(-11 ${cx} ${cy})`}>
            {[2.85, 2.35, 1.92].map((mult, idx) => (
              <ellipse
                key={idx}
                cx={cx}
                cy={cy}
                rx={rHorizon * mult}
                ry={rHorizon * mult * 0.28}
                fill="none"
                stroke="url(#disk-grad)"
                strokeWidth={24 - idx * 4}
                opacity={0.65 + idx * 0.12}
                strokeDasharray={`${180 + idx * 40} ${38 + idx * 10}`}
                strokeDashoffset={-diskSpin * (1.2 + idx * 0.4)}
                filter="url(#glow-soft)"
              />
            ))}
          </g>

          {/* Foreground orbiting particles */}
          <g transform={`rotate(-11 ${cx} ${cy})`}>
            {particles.map((pt, i) => {
              const angle = pt.baseAngle + t * pt.speed;
              const spiral = Math.sin(t * 0.8 + i) * 0.08;
              const rx = rHorizon * (pt.radiusFactor + spiral);
              const ry = rx * 0.28;
              const px = cx + Math.cos(angle) * rx;
              const py = cy + Math.sin(angle) * ry;
              if (Math.sin(angle) <= 0) return null;
              return (
                <circle
                  key={`f-${i}`}
                  cx={px}
                  cy={py}
                  r={pt.size * 1.15}
                  fill={i % 3 === 0 ? '#ffffff' : i % 2 === 0 ? '#fbbf24' : '#7dd3fc'}
                  opacity={0.95}
                />
              );
            })}
          </g>

          {/* Scientific callout pointer lines & labels */}
          <g opacity={labelPhase} fontFamily="system-ui, Segoe UI, Arial, sans-serif">
            {/* Event Horizon pointer */}
            <line
              x1={cx + rHorizon * 0.72}
              y1={cy - rHorizon * 0.72}
              x2={cx + rHorizon * 2.15}
              y2={cy - rHorizon * 1.55}
              stroke="#38bdf8"
              strokeWidth={2}
            />
            <circle cx={cx + rHorizon * 0.72} cy={cy - rHorizon * 0.72} r={5} fill="#38bdf8" />
            <text
              x={cx + rHorizon * 2.22}
              y={cy - rHorizon * 1.52}
              fill="#e0f2fe"
              fontSize={Math.max(15, Math.round(height * 0.025))}
              fontWeight={700}
            >
              Event Horizon
            </text>

            {/* Accretion Disk pointer */}
            <line
              x1={cx - rHorizon * 2.35}
              y1={cy + rHorizon * 0.35}
              x2={cx - rHorizon * 2.7}
              y2={cy + rHorizon * 1.2}
              stroke="#fbbf24"
              strokeWidth={2}
            />
            <circle cx={cx - rHorizon * 2.35} cy={cy + rHorizon * 0.35} r={5} fill="#fbbf24" />
            <text
              x={cx - rHorizon * 2.72}
              y={cy + rHorizon * 1.38}
              fill="#fef3c7"
              textAnchor="end"
              fontSize={Math.max(15, Math.round(height * 0.025))}
              fontWeight={700}
            >
              Accretion Disk
            </text>

            {/* Gravitational Lensing label */}
            <line
              x1={cx}
              y1={cy - rHorizon * 1.62}
              x2={cx - rHorizon * 1.55}
              y2={cy - rHorizon * 1.95}
              stroke="#7dd3fc"
              strokeWidth={2}
            />
            <text
              x={cx - rHorizon * 1.62}
              y={cy - rHorizon * 1.98}
              fill="#bae6fd"
              textAnchor="end"
              fontSize={Math.max(14, Math.round(height * 0.022))}
              fontWeight={700}
            >
              Gravitational Lensing
            </text>

            {/* Singularity hint */}
            <line
              x1={cx}
              y1={cy}
              x2={cx + rHorizon * 1.85}
              y2={cy + rHorizon * 1.35}
              stroke="#94a3b8"
              strokeWidth={1.8}
              strokeDasharray="6 4"
            />
            <text
              x={cx + rHorizon * 1.92}
              y={cy + rHorizon * 1.4}
              fill="#cbd5e1"
              fontSize={Math.max(14, Math.round(height * 0.022))}
              fontWeight={700}
            >
              Singularity (Core)
            </text>
          </g>
        </g>
      </svg>
    </AbsoluteFill>
  );
};

export const SpaceAstronomyScene: React.FC<{scene: StructuredSceneSpec}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const t = frame / fps;
  const cx = width * 0.5;
  const cy = height * 0.52;
  const maxR = Math.min(width, height) * 0.34;

  // Rotating spiral galaxy arms
  const arms = [0, 1, 2, 3];
  const nodes = scene.objects.filter((o) => o.kind === 'label_node').slice(0, 4);

  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width={width} height={height}>
        <defs>
          <radialGradient id="gal-core" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#fff7ed" stopOpacity="1" />
            <stop offset="30%" stopColor="#fbbf24" stopOpacity="0.8" />
            <stop offset="65%" stopColor="#6366f1" stopOpacity="0.3" />
            <stop offset="100%" stopColor="#020617" stopOpacity="0" />
          </radialGradient>
        </defs>
        <g transform={`translate(${cx}, ${cy}) scale(1, 0.52) rotate(${t * 16})`}>
          <circle cx={0} cy={0} r={maxR * 0.72} fill="url(#gal-core)" />
          {arms.map((armIdx) => {
            const dots = Array.from({length: 26}, (_, i) => {
              const frac = i / 25;
              const angle = armIdx * (Math.PI / 2) + frac * 3.4;
              const rad = frac * maxR;
              return {
                x: Math.cos(angle) * rad,
                y: Math.sin(angle) * rad,
                r: 2 + (1 - frac) * 5,
                col: i % 3 === 0 ? '#7dd3fc' : i % 2 === 0 ? '#e0e7ff' : '#fbbf24',
              };
            });
            return (
              <g key={armIdx}>
                {dots.map((d, j) => (
                  <circle key={j} cx={d.x} cy={d.y} r={d.r} fill={d.col} opacity={0.72} />
                ))}
              </g>
            );
          })}
        </g>
        {/* Expanding cosmic wave rings */}
        {[0, 1, 2].map((i) => {
          const p = ((t * 0.25 + i * 0.33) % 1);
          return (
            <circle
              key={i}
              cx={cx}
              cy={cy}
              r={maxR * (0.25 + p * 0.95)}
              fill="none"
              stroke="#38bdf8"
              strokeWidth={2}
              opacity={(1 - p) * 0.4}
            />
          );
        })}
        {/* Subtle orbiting annotation dots */}
        {nodes.map((n, i) => {
          const a = t * 0.45 + (i * Math.PI * 2) / Math.max(1, nodes.length);
          const x = cx + Math.cos(a) * maxR * 0.95;
          const y = cy + Math.sin(a) * maxR * 0.48;
          return (
            <g key={n.id}>
              <circle cx={x} cy={y} r={6} fill={n.color || '#38bdf8'} />
              <text
                x={x + 12}
                y={y + 5}
                fill="#e2e8f0"
                fontSize={16}
                fontWeight={700}
                fontFamily="system-ui, Segoe UI, Arial, sans-serif"
              >
                {n.label}
              </text>
            </g>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};

export const PlanetarySystemScene: React.FC<{scene: StructuredSceneSpec}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {width, height, fps} = useVideoConfig();
  const t = frame / fps;
  const cx = width * 0.5;
  const cy = height * 0.53;
  const base = Math.min(width, height);

  const planets = [
    {rx: base * 0.14, r: 9, color: '#cbd5e1', speed: 1.5, ring: false, name: 'Inner'},
    {rx: base * 0.22, r: 15, color: '#38bdf8', speed: 1.0, ring: false, name: 'Habitable'},
    {rx: base * 0.31, r: 13, color: '#f97316', speed: 0.72, ring: false, name: 'Red World'},
    {rx: base * 0.41, r: 22, color: '#fbbf24', speed: 0.44, ring: true, name: 'Gas Giant'},
  ];

  const customLabels = scene.objects.filter((o) => o.kind === 'label_node').map((o) => o.label);

  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <svg width={width} height={height}>
        <defs>
          <radialGradient id="sun-glow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#fef9c3" stopOpacity="1" />
            <stop offset="40%" stopColor="#f59e0b" stopOpacity="0.9" />
            <stop offset="100%" stopColor="#f59e0b" stopOpacity="0" />
          </radialGradient>
        </defs>

        {/* Orbital ellipses */}
        {planets.map((p, idx) => (
          <ellipse
            key={idx}
            cx={cx}
            cy={cy}
            rx={p.rx}
            ry={p.rx * 0.38}
            fill="none"
            stroke="rgba(148, 163, 184, 0.36)"
            strokeWidth={2}
            strokeDasharray={idx % 2 === 0 ? undefined : '6 6'}
          />
        ))}

        {/* Glowing central star */}
        <circle cx={cx} cy={cy} r={base * 0.13 + Math.sin(t * 3) * 4} fill="url(#sun-glow)" />
        <circle cx={cx} cy={cy} r={base * 0.06} fill="#fde047" />

        {/* Orbiting planets + moons + rings */}
        {planets.map((p, idx) => {
          const angle = t * p.speed + idx * 1.6;
          const x = cx + Math.cos(angle) * p.rx;
          const y = cy + Math.sin(angle) * (p.rx * 0.38);
          const moonX = x + Math.cos(t * 3.8) * (p.r + 14);
          const moonY = y + Math.sin(t * 3.8) * (p.r * 0.6 + 8);
          const label = customLabels[idx] || p.name;
          return (
            <g key={idx}>
              {p.ring && (
                <ellipse
                  cx={x}
                  cy={y}
                  rx={p.r * 1.95}
                  ry={p.r * 0.52}
                  fill="none"
                  stroke="#fde68a"
                  strokeWidth={4}
                  opacity={0.75}
                  transform={`rotate(-18 ${x} ${y})`}
                />
              )}
              <circle cx={x} cy={y} r={p.r} fill={p.color} />
              {idx === 1 && <circle cx={moonX} cy={moonY} r={4} fill="#e2e8f0" />}
              <text
                x={x}
                y={y - p.r - 10}
                fill="#e2e8f0"
                textAnchor="middle"
                fontSize={14}
                fontWeight={700}
                fontFamily="system-ui, Segoe UI, Arial, sans-serif"
              >
                {label}
              </text>
            </g>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};
