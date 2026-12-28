import React from 'react';
import {Composition} from 'remotion';
import {SingleSceneComposition, VideoComposition} from './VideoComposition';
import type {ScenePlanDocument, SingleSceneProps} from './types';

const DEFAULT_VIDEO_PROPS: ScenePlanDocument = {
  topic: 'What Happens Inside a Black Hole?',
  category: 'Space & Science',
  language: 'English',
  aspect_ratio: '16:9',
  width: 1280,
  height: 720,
  fps: 24,
  music_enabled: false,
  accent_color: '#38bdf8',
  secondary_color: '#f59e0b',
  subtitles: [
    {
      start_sec: 0,
      end_sec: 5,
      text: 'Welcome inside the most extreme boundary in the universe: a black hole.',
    },
  ],
  scenes: [
    {
      scene_id: 'scene_001',
      scene_number: 1,
      duration_sec: 12,
      narration_text:
        'Welcome inside the most extreme boundary in the universe: a black hole.',
      visual_description: 'Rotating black hole with glowing accretion disk and lensing.',
      animation_type: 'black_hole',
      title: 'What Happens Inside a Black Hole?',
      objects: [],
      movements: [],
      camera_movement: 'push_in',
      text_overlays: [
        {text: 'Event Horizon', role: 'label', start_sec: 1.0, position: 'left', color: '#38bdf8'},
        {text: 'Accretion Disk', role: 'label', start_sec: 2.2, position: 'right', color: '#fbbf24'},
      ],
      background_style: 'deep_space',
      transition: 'fade',
      asset_requirements: ['procedural_svg'],
    },
  ],
};

const DEFAULT_SINGLE_SCENE_PROPS: SingleSceneProps = {
  scene: DEFAULT_VIDEO_PROPS.scenes[0],
  topic: DEFAULT_VIDEO_PROPS.topic,
  category: DEFAULT_VIDEO_PROPS.category,
  accent_color: '#38bdf8',
  secondary_color: '#f59e0b',
  width: 1280,
  height: 720,
  fps: 24,
  subtitles: [],
  show_progress: true,
  scene_offset_sec: 0,
  total_duration_sec: 12,
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="MotionVideo"
        component={VideoComposition}
        width={1280}
        height={720}
        fps={24}
        durationInFrames={12 * 24}
        defaultProps={DEFAULT_VIDEO_PROPS}
        calculateMetadata={({props}) => {
          const fps = props.fps || 24;
          const totalSec = (props.scenes || []).reduce(
            (sum, s) => sum + Math.max(1, Number(s.duration_sec) || 5),
            0,
          );
          return {
            width: props.width || 1280,
            height: props.height || 720,
            fps,
            durationInFrames: Math.max(fps, Math.round(totalSec * fps)),
          };
        }}
      />
      <Composition
        id="SingleScene"
        component={SingleSceneComposition}
        width={1280}
        height={720}
        fps={24}
        durationInFrames={12 * 24}
        defaultProps={DEFAULT_SINGLE_SCENE_PROPS}
        calculateMetadata={({props}) => {
          const fps = Number(props.fps) || 24;
          const durSec = Math.max(1, Number(props.scene?.duration_sec) || 5);
          return {
            width: Number(props.width) || 1280,
            height: Number(props.height) || 720,
            fps,
            durationInFrames: Math.max(fps, Math.round(durSec * fps)),
          };
        }}
      />
    </>
  );
};
