import React from 'react';
import {Img} from 'remotion';
import {E, lerp, FONT, MONO, tint, SHADOW} from '../util';
import {img} from '../images';
import {ev, Actor} from '../timeline';

/** Explica "páginas de 4 KB (Linux) × 16 KB (macOS)": a MESMA memória dividida em blocos de tamanhos diferentes. */
export const Pages: React.FC<{a: Actor; t: number}> = ({a, t}) => {
  const p = a.props;
  const evs: (string | null)[] = p.events ?? [];
  const tL = evs[0] ? ev(evs[0]) : a.t0;
  const tR = evs[1] ? ev(evs[1]) : tL + 1.5;
  const tB = evs[2] ? ev(evs[2]) : tR + 1.5;
  const Panel = (side: 'L' | 'R') => {
    const s = side === 'L' ? p.left : p.right;
    const t0 = side === 'L' ? tL : tR;
    const small = side === 'L';
    const cols = small ? 8 : 4;
    const rows = small ? 4 : 2;
    const cell = small ? 62 : 134;
    const gap = small ? 8 : 12;
    const w = cols * cell + (cols - 1) * gap;
    const h = rows * cell + (rows - 1) * gap;
    const op = E('power2.out', t, t0, 0.4);
    const col = s.color as string;
    const total = cols * rows;
    return (
      <div style={{width: 700, padding: '30px 34px 36px', boxSizing: 'border-box', borderRadius: 30, background: 'rgba(14,16,22,0.92)', border: `5px solid ${tint(col, 0.8)}`, boxShadow: SHADOW, opacity: op, transform: `translateY(${lerp(30, 0, E('power3.out', t, t0, 0.55))}px)`, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 20}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 22}}>
          <Img src={img(s.logo)} style={{height: 84, width: 84, objectFit: 'contain'}} />
          <div style={{fontSize: 46, fontWeight: 800, color: '#fff'}}>{s.label}</div>
          <div style={{fontSize: 52, fontWeight: 800, fontFamily: MONO, color: col, padding: '2px 22px', borderRadius: 16, background: tint(col, 0.16), border: `3px solid ${col}`, transform: `scale(${lerp(0.7, 1, E('back.out(2)', t, t0 + 0.15, 0.5))})`}}>{s.size}</div>
        </div>
        <div style={{position: 'relative', width: w, height: h}}>
          {Array.from({length: total}).map((_, i) => {
            const r = Math.floor(i / cols);
            const c = i % cols;
            const ti = t0 + 0.3 + i * (small ? 0.022 : 0.1);
            const k = E('back.out(1.8)', t, ti, 0.35);
            return <div key={i} style={{position: 'absolute', left: c * (cell + gap), top: r * (cell + gap), width: cell, height: cell, borderRadius: small ? 9 : 16, background: tint(col, small ? 0.85 : 0.9), opacity: E('power2.out', t, ti, 0.2), transform: `scale(${lerp(0.4, 1, k)})`, boxShadow: 'inset 0 -4px 0 rgba(0,0,0,0.25)'}} />;
          })}
          {small
            ? // quando o lado do macOS aparece, mostra que 4 páginas de 4 KB cabem em UMA de 16 KB
              [0, 1, 2, 3, 4, 5, 6, 7].map(b => {
                const bc = b % 4;
                const br = Math.floor(b / 4);
                const k = E('power2.out', t, tR + 0.9 + b * 0.05, 0.4);
                return <div key={b} style={{position: 'absolute', left: bc * 2 * (cell + gap) - 5, top: br * 2 * (cell + gap) - 5, width: 2 * cell + gap + 10, height: 2 * cell + gap + 10, borderRadius: 16, border: '3px dashed rgba(255,255,255,0.8)', opacity: k * 0.9, boxSizing: 'border-box'}} />;
              })
            : null}
        </div>
        <div style={{fontSize: 30, fontWeight: 600, color: '#c9ccd2', opacity: E('power2.out', t, t0 + 0.5, 0.4)}}>{s.note}</div>
      </div>
    );
  };
  const badge = E('back.out(2.2)', t, tB, 0.5);
  const shiftX = 405 * (1 - E('power3.out', t, tR, 0.7)); // só o painel da esquerda: centraliza; ao entrar o da direita, abre (equilíbrio)
  return (
    <div style={{position: 'absolute', left: 960, top: 540, width: 'max-content', transform: 'translate(-50%,-50%)', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 34, fontFamily: FONT}}>
      <div style={{fontSize: 52, fontWeight: 900, color: '#fff', textShadow: '0 3px 14px rgba(0,0,0,0.75)', opacity: E('power2.out', t, a.t0, 0.4), transform: `translateY(${lerp(14, 0, E('power3.out', t, a.t0, 0.5))}px)`}}>{p.title}</div>
      <div style={{display: 'flex', alignItems: 'center', gap: 0, position: 'relative', transform: `translateX(${shiftX}px)`}}>
        {Panel('L')}
        <div style={{width: 110}} />
        {Panel('R')}
        <div style={{position: 'absolute', left: 700 + 55 - 52, top: '50%', marginTop: -52, width: 104, height: 104, borderRadius: '50%', background: '#ff5a5f', border: '5px solid #fff', boxShadow: '0 10px 30px rgba(0,0,0,0.55)', display: 'grid', placeItems: 'center', fontSize: 62, fontWeight: 900, color: '#fff', transform: `scale(${badge})`}}>≠</div>
      </div>
      <div style={{fontSize: 40, fontWeight: 800, color: '#ffd166', padding: '10px 30px', borderRadius: 40, background: 'rgba(14,16,22,0.92)', border: '3px solid rgba(255,209,102,0.7)', opacity: E('power2.out', t, tB + 0.2, 0.4), transform: `translateY(${lerp(14, 0, E('power3.out', t, tB + 0.2, 0.5))}px)`}}>{p.caption}</div>
    </div>
  );
};
