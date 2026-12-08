import React from 'react';
import {Img} from 'remotion';
import {E, lerp, FONT, MONO, ACCENTS, tint} from '../util';
import {img} from '../images';
import {ev, hasEv, Actor} from '../timeline';

const num = (i: number, total: number) => (total > 9 ? String(i).padStart(2, '0') : String(i));

export const ShortList: React.FC<{a: Actor; t: number}> = ({a, t}) => {
  const c = a.props;
  const items: any[] = c.items;
  const color: string = c.color ?? '#66d9ef';
  const two = items.length > 5;
  const WIDTH = two ? 600 : 780;
  const TALL = 96;
  const lines = two ? Math.ceil(items.length / 2) : items.length;
  const times = items.map((_, k) => ev(`${c.id}-i${k}`));
  // pausas para B-roll: a lista inteira some e volta
  let vis = 1;
  ((c.pauses as number[][]) ?? []).forEach((_, j) => {
    const ta = hasEv(`${c.id}-p${j}a`) ? ev(`${c.id}-p${j}a`) : null;
    const tb = hasEv(`${c.id}-p${j}b`) ? ev(`${c.id}-p${j}b`) : null;
    if (ta !== null && tb !== null) vis *= 1 - E('power2.out', t, ta, 0.3) * (1 - E('power2.out', t, tb, 0.4));
  });
  const current = times.filter(x => t >= x).length - 1;
  const card = (it: any, i: number) => {
    const accent = ACCENTS[i % ACCENTS.length];
    const ts = times[i];
    const op = E('power2.out', t, ts, 0.35);
    const x = lerp(40, 0, E('power3.out', t, ts, 0.5));
    const cur = i === current;
    return (
      <div key={i} style={{position: 'relative', width: WIDTH, height: TALL, boxSizing: 'border-box', paddingLeft: 40, paddingRight: 24, display: 'flex', alignItems: 'center', gap: 22, borderRadius: 20, background: '#12141c', border: `${cur ? 4 : 2}px solid ${cur ? color : 'rgba(255,255,255,0.12)'}`, overflow: 'hidden', opacity: op, transform: `translateX(${x}px)`, boxShadow: '0 10px 32px rgba(0,0,0,0.5)'}}>
        <div style={{position: 'absolute', left: 0, top: 0, width: 18, height: TALL, background: accent}} />
        <div style={{width: 54, height: 54, borderRadius: '50%', background: tint(accent, 0.22), display: 'grid', placeItems: 'center', fontFamily: MONO, fontWeight: 800, fontSize: 30, color: accent, flexShrink: 0}}>{num(it.num, items.length)}</div>
        {it.icon ? (
          <div style={{width: 62, height: 62, borderRadius: '50%', background: tint(accent, 0.22), display: 'grid', placeItems: 'center', flexShrink: 0}}>
            <Img src={img(it.icon)} style={{width: 34, height: 34}} />
          </div>
        ) : null}
        <div style={{width: WIDTH - 250, fontSize: 38, fontWeight: 700, color: '#fff', lineHeight: 1.1}}>{it.label}</div>
      </div>
    );
  };
  const colItems = (k: number) => items.map((it, i) => ({it, i})).filter(({i}) => (two ? (k === 0 ? i < lines : i >= lines) : k === 0));
  return (
    <div style={{position: 'absolute', left: 960, top: 540, width: 'max-content', transform: 'translate(-50%,-50%)', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 26, opacity: vis, fontFamily: FONT}}>
      <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10, opacity: E('power2.out', t, times[0], 0.4)}}>
        <div style={{fontSize: 46, fontWeight: 800, color: '#fff', textShadow: '0 3px 14px rgba(0,0,0,0.75)'}}>{c.title}</div>
        <div style={{width: 200 * E('power3.out', t, times[0] + 0.1, 0.6), height: 8, borderRadius: 4, background: color}} />
      </div>
      <div style={{display: 'flex', gap: 30, alignItems: 'flex-start'}}>
        {(two ? [0, 1] : [0]).map(k => (
          <div key={k} style={{display: 'flex', flexDirection: 'column', gap: 16}}>
            {colItems(k).map(({it, i}) => card(it, i))}
          </div>
        ))}
      </div>
    </div>
  );
};
