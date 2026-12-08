import React from 'react';
import {Composition} from 'remotion';
import {Overlay} from './Overlay';
import {DURATION} from './timeline';
import {FPS, W, H} from './util';

export const Root: React.FC = () => (
  <Composition id="Overlay" component={Overlay} durationInFrames={Math.ceil(DURATION * FPS)} fps={FPS} width={W} height={H} />
);
