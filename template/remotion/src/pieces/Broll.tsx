import React from 'react';
import {Img} from 'remotion';
import {E, lerp, FONT, MONO} from '../util';
import {img} from '../images';
import {Actor} from '../timeline';

/** Faixa do canto inferior ESQUERDO sobre o B-roll (rótulo/data/logo); o canto direito é do avatar. */
export const Broll: React.FC<{a: Actor; t: number}> = ({a, t}) => {
  const c = a.props;
  const ts = a.t0 + 0.6;
  const op = E('power2.out', t, ts, 0.35);
  const x = lerp(30, 50, E('power3.out', t, ts, 0.45));
  const tall = Math.min(86, 150 / Math.max(c.logo_asp ?? 1, 0.2));
  return (
    <div style={{position: 'absolute', left: x, bottom: 40, display: 'flex', alignItems: 'center', gap: 22, padding: '14px 26px', borderRadius: 20, background: 'rgba(39,40,34,0.92)', border: '2px solid rgba(255,255,255,0.16)', opacity: op, fontFamily: FONT, boxShadow: '0 10px 32px rgba(0,0,0,0.5)'}}>
      {c.logo ? (c.logo_plate ? <div style={{padding: '8px 14px', borderRadius: 14, background: '#fff', display: 'grid', placeItems: 'center'}}><Img src={img(c.logo)} style={{height: tall}} /></div> : <Img src={img(c.logo)} style={{height: tall}} />) : null}
      <div style={{display: 'flex', flexDirection: 'column', gap: 6, alignItems: 'flex-start'}}>
        {c.label ? <div style={{fontSize: 40, fontWeight: 700, color: '#fff', lineHeight: 1.1}}>{c.label}</div> : null}
        {c.data ? (
          <div style={{display: 'flex', alignItems: 'center', gap: 10}}>
            <Img src={img('ic-calendar')} style={{width: 26, height: 26}} />
            <div style={{fontFamily: MONO, fontWeight: 600, fontSize: 28, color: '#a6e22e'}}>{c.data}</div>
          </div>
        ) : null}
      </div>
    </div>
  );
};
