import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Sequence,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {ProgressBar, SubtitleOverlay} from './components/SharedLayers';
import {SceneRenderer} from './SceneRenderer';
import type {ScenePlanDocument, SingleSceneProps} from './types';

export const VideoComposition: React.FC<ScenePlanDocument> = (props) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const scenes = props.scenes || [];
  const accent = props.accent_color || '#38bdf8';
  const secondary = props.secondary_color || '#f59e0b';

  let cursorFrames = 0;
  return (
    <AbsoluteFill style={{backgroundColor: '#02040f'}}>
      {scenes.map((scene) => {
        const sceneFrames = Math.max(fps, Math.round(scene.duration_sec * fps));
        const from = cursorFrames;
        cursorFrames += sceneFrames;
        return (
          <Sequence key={scene.scene_id} from={from} durationInFrames={sceneFrames}>
            <SceneRenderer
              scene={scene}
              category={props.category || 'Education'}
              accentColor={accent}
              durationFrames={sceneFrames}
            />
            {scene.audio_path ? <Audio src={scene.audio_path} /> : null}
          </Sequence>
        );
      })}

      {props.music_enabled && props.music_path ? (
        <Audio src={props.music_path} volume={0.14} loop />
      ) : null}

      {props.subtitles && props.subtitles.length > 0 ? (
        <SubtitleOverlay subtitles={props.subtitles} accentColor={secondary} />
      ) : null}

      <ProgressBar
        progress={frame / Math.max(1, durationInFrames - 1)}
        accentColor={accent}
        secondaryColor={secondary}
      />
    </AbsoluteFill>
  );
};

export const SingleSceneComposition: React.FC<SingleSceneProps> = (props) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const accent = props.accent_color || '#38bdf8';
  const secondary = props.secondary_color || '#f59e0b';
  const totalDur = props.total_duration_sec || props.scene.duration_sec;
  const offsetSec = props.scene_offset_sec || 0;
  const progress = (offsetSec + frame / fps) / Math.max(1, totalDur);

  return (
    <AbsoluteFill style={{backgroundColor: '#02040f'}}>
      <SceneRenderer
        scene={props.scene}
        category={props.category || 'Education'}
        accentColor={accent}
        durationFrames={durationInFrames}
      />
      {props.scene.audio_path ? <Audio src={props.scene.audio_path} /> : null}
      {props.subtitles && props.subtitles.length > 0 ? (
        <SubtitleOverlay
          subtitles={props.subtitles}
          timeOffsetSec={offsetSec}
          accentColor={secondary}
        />
      ) : null}
      {props.show_progress !== false ? (
        <ProgressBar
          progress={progress}
          accentColor={accent}
          secondaryColor={secondary}
        />
      ) : null}
    </AbsoluteFill>
  );
};
