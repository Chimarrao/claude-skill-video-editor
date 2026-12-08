import React from 'react';
import {Img} from 'remotion';
import {E, lerp, FONT, MONO, SHADOW} from '../util';
import {img} from '../images';
import {Actor} from '../timeline';

export const Bars: React.FC<{a: Actor; t: number}> = ({a, t}) => {
  const p = a.props;
  const items: any[] = p.items;
  const max = Math.max(...items.map(i => i.value));
  const TRACK = 700;
  return (
    <div style={{position: 'absolute', left: 960, top: 540, width: 'max-content', transform: `translate(-50%,-50%) scale(${lerp(0.94, 1, E('power3.out', t, a.t0, 0.5))})`, fontFamily: FONT, padding: '40px 56px 44px', borderRadius: 30, background: 'rgba(14,16,22,0.92)', border: '3px solid rgba(255,255,255,0.18)', boxShadow: SHADOW, display: 'flex', flexDirection: 'column', gap: 26, opacity: E('power2.out', t, a.t0, 0.35)}}>
      <div style={{fontSize: 52, fontWeight: 900, color: '#fff'}}>{p.title}</div>
      {items.map((it, i) => {
        const ts = a.t0 + 0.4 + i * 0.5;
        const g = E('power3.out', t, ts, 0.9);
        return (
          <div key={i} style={{display: 'flex', alignItems: 'center', gap: 28, opacity: E('power2.out', t, ts - 0.1, 0.3)}}>
            <div style={{width: 250, fontSize: 38, fontWeight: 800, color: '#fff'}}>{it.label}</div>
            <div style={{width: TRACK, height: 54, borderRadius: 27, background: 'rgba(255,255,255,0.08)', overflow: 'hidden'}}>
              <div style={{width: (it.value / max) * TRACK * g, height: '100%', borderRadius: 27, background: it.color}} />
            </div>
            <div style={{width: 260, fontSize: 40, fontWeight: 800, fontFamily: MONO, color: it.color, opacity: E('power2.out', t, ts + 0.6, 0.3)}}>{it.text}</div>
          </div>
        );
      })}
      {p.note ? <div style={{fontSize: 30, fontWeight: 600, color: '#c9ccd2', opacity: E('power2.out', t, a.t0 + 0.4 + items.length * 0.5 + 0.4, 0.4)}}>{p.note}</div> : null}
    </div>
  );
};
