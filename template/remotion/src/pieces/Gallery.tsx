import React from 'react';
import {Img} from 'remotion';
import {E, lerp, clamp01, FONT, SHADOW} from '../util';
import {img} from '../images';
import {Actor} from '../timeline';

const PANEL = 'rgba(14,16,22,0.9)';
const EDGE = 'rgba(255,255,255,0.2)';

export const Gallery: React.FC<{a: Actor; t: number}> = ({a, t}) => {
  const items: any[] = a.props.items;
  const title: string = a.props.title ?? '';
  const n = items.length;
  const H = n <= 3 ? 560 : 500;
  const wide = items.every(i => (i.asp ?? 1) >= 1.2);
  const CW = wide ? Math.min(640, Math.floor(1700 / n)) : Math.min(380, Math.floor(1600 / n));
  const IH = wide ? Math.round(CW * 0.58) : H - 110;
  return (
    <div style={{position: 'absolute', left: 960, top: 540, width: 'max-content', transform: 'translate(-50%,-50%)', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 26, fontFamily: FONT}}>
      {title ? (
        <div style={{fontSize: 52, fontWeight: 900, color: '#fff', textShadow: '0 3px 14px rgba(0,0,0,0.75)', opacity: E('power2.out', t, a.t0, 0.35), transform: `translateY(${lerp(14, 0, E('power3.out', t, a.t0, 0.45))}px)`}}>{title}</div>
      ) : null}
      <div style={{display: 'flex', gap: 32, alignItems: 'flex-start'}}>
        {items.map((it, k) => {
          const ts = a.t0 + 0.15 + k * 0.3;
          const op = E('power2.out', t, ts, 0.35);
          const y = lerp(40, 0, E('power3.out', t, ts, 0.5));
          return (
            <div key={k} style={{width: CW, paddingBottom: 20, borderRadius: 28, background: PANEL, border: `5px solid ${it.color ?? EDGE}`, boxSizing: 'border-box', overflow: 'hidden', boxShadow: SHADOW, opacity: op, transform: `translateY(${y}px)`, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16}}>
              <div style={{width: CW, height: IH, overflow: 'hidden', background: it.contain ? '#fff' : undefined, display: 'grid', placeItems: 'center'}}>
                {it.img ? <Img src={img(it.img)} style={it.contain ? {width: CW - 60, height: IH - 50, objectFit: 'contain'} : {width: CW, height: IH, objectFit: 'cover'}} /> : null}
              </div>
              <div style={{fontSize: 36, fontWeight: 800, color: it.color ?? '#fff', textAlign: 'center', width: CW - 30, lineHeight: 1.15}}>{it.caption}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
