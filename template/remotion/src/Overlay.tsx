import React from 'react';
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {E, FPS, FONT} from './util';
import {actors, Actor} from './timeline';
import {Graph} from './pieces/Graph';
import {pieceFor} from './registry';
import './fonts';

const exitFactor = (a: Actor, t: number) => 1 - E('power2.in', t, a.tExit, a.tEnd - a.tExit);

export const Overlay: React.FC = () => {
  const frame = useCurrentFrame();
  const t = frame / FPS;
  const vis = actors.filter(a => t >= a.t0 - 0.01 && t < a.tEnd);
  return (
    <AbsoluteFill style={{fontFamily: FONT}}>
      {vis.map(a => {
        const k = exitFactor(a, t);
        const Piece = pieceFor(a);
        const graph = a.type === 'graph';
        const exiting = t > a.tExit;
        return (
          <div key={a.key} style={{position: 'absolute', inset: 0, opacity: k, transform: !graph && exiting ? `scale(${0.96 + 0.04 * k})` : undefined, transformOrigin: '50% 50%'}}>
            <Piece a={a} t={t} />
          </div>
        );
      })}
    </AbsoluteFill>
  );
};
