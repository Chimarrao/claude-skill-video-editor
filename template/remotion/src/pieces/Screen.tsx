import React from 'react';
import {Img} from 'remotion';
import {E, lerp, LABEL_STYLE, FONT} from '../util';
import {img} from '../images';
import {Actor} from '../timeline';

export const Screen: React.FC<{a: Actor; t: number}> = ({a, t}) => {
  const p = a.props;
  const op = E('power2.out', t, a.t0, 0.35);
  const sc = lerp(0.9, 1, E('power3.out', t, a.t0, 0.5));
  const cap = E('power2.out', t, a.t0 + 0.35, 0.4);
  return (
    <div style={{position: 'absolute', left: 960, top: 540, width: 'max-content', transform: `translate(-50%,-50%) scale(${sc})`, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14, opacity: op, fontFamily: FONT}}>
      <div style={{borderRadius: 20, overflow: 'hidden', border: '6px solid #fff', boxShadow: '0 24px 70px rgba(0,0,0,0.6)', lineHeight: 0}}>
        <Img src={img(p.img)} style={{width: p.width}} />
      </div>
      <div style={{...LABEL_STYLE, fontSize: 36, opacity: cap, transform: `translateY(${lerp(10, 0, cap)}px)`}}>{p.caption}</div>
    </div>
  );
};
