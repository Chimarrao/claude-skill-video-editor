import React from 'react';
import {Img} from 'remotion';
import {E, lerp, clamp01, FONT, ease} from '../util';
import {img} from '../images';
import {Actor} from '../timeline';

/**
 * Janela de navegador com a captura real da página, rolando sob um cursor, com MARCA-TEXTO (uma cor, varre da esquerda p/ a direita
 * em cima do texto, como o G1). Várias WebPage da mesma imagem viram pontos de rolagem (`focus`) da MESMA janela.
 */
const BAR = 64;
const MAX_URL = 74;
const HL = '#ffe14d';

function splitUrl(url: string): [string, string] {
  const m = url.match(/^(https?:\/\/)(.*)$/);
  const [sch, rest] = m ? [m[1], m[2].replace(/\/$/, '')] : ['', url];
  return [sch, rest.length > MAX_URL ? rest.slice(0, MAX_URL - 1) + '…' : rest];
}

const CURSOR =
  'data:image/svg+xml;utf8,' +
  encodeURIComponent(
    "<svg xmlns='http://www.w3.org/2000/svg' width='56' height='56' viewBox='0 0 24 24'><path d='M5 3l14 8-6.5 1.5L9.5 19z' fill='white' stroke='black' stroke-width='1.4' stroke-linejoin='round'/></svg>",
  );

export const WebPage: React.FC<{a: Actor; t: number}> = ({a, t}) => {
  const p = a.props;
  const W: number = p.width ?? 1440;
  const VH: number = p.height ?? 810;
  const k = W / p.cssW;
  const imgH = (p.ih / p.iw) * W;
  const maxScroll = Math.max(0, imgH - VH);
  const clampS = (y: number) => Math.max(0, Math.min(maxScroll, y * k));
  const focus = a.focus!;
  const [scheme, rest] = splitUrl(p.url);

  // rolagem por trechos: cada ponto novo arrasta a página (cursor) até o novo y
  let scroll = clampS(focus[0].y);
  let cursor = 0;
  let cursorY = VH * 0.62;
  const segs: {tk: number; dur: number; from: number; to: number; drag: boolean}[] = [];
  let prev = scroll;
  focus.forEach((f, i) => {
    if (i === 0) return;
    const to = clampS(f.y);
    const delta = to - prev;
    const drag = Math.abs(delta) > 4;
    const dur = drag ? Math.min(1.6, Math.max(0.7, Math.abs(delta) / 1400)) : 0;
    segs.push({tk: f.t + 0.2, dur, from: prev, to, drag});
    prev = to;
  });
  segs.forEach(s => {
    if (t >= s.tk) {
      const u = ease('power2.inOut')(clamp01((t - s.tk) / Math.max(s.dur, 0.001)));
      scroll = s.drag ? lerp(s.from, s.to, u) : s.to;
      if (s.drag && t < s.tk + s.dur + 0.2) {
        const span = Math.min(260, Math.max(90, Math.abs(s.to - s.from) * 0.3)) * (s.to - s.from > 0 ? -1 : 1);
        const from = VH * 0.62 - span / 2;
        cursorY = from + span * u;
        cursor = clamp01((t - s.tk) / 0.15) * (1 - clamp01((t - (s.tk + s.dur)) / 0.2));
      }
    }
  });

  // marca-texto do ponto vigente
  let mark: any = null;
  let markU = 0;
  let markOp = 1;
  for (let i = focus.length - 1; i >= 0; i--) {
    if (t >= focus[i].t) {
      const f = focus[i];
      const seg = i > 0 ? segs[i - 1] : null;
      const tStart = i === 0 ? a.t0 + 0.75 : f.t + 0.2 + (seg ? seg.dur : 0) + 0.05;
      const tNext = i + 1 < focus.length ? focus[i + 1].t : Infinity;
      mark = f.mark;
      markU = E('power2.out', t, tStart, 0.5);
      markOp = 1 - clamp01((t - tNext) / 0.2);
      break;
    }
  }

  const enter = E('power3.out', t, a.t0, 0.45);
  const sc = lerp(0.92, 1, enter);
  const op = clamp01((t - a.t0) / 0.35);
  const winH = BAR + VH;
  return (
    <div style={{position: 'absolute', left: 960 - W / 2 - Math.max(0, (W - 1440) / 2 * 0.5), top: 540 - winH / 2, width: W, height: winH, opacity: op, transform: `scale(${sc})`, transformOrigin: '50% 50%'}}>
      <div style={{position: 'absolute', inset: 0, borderRadius: 20, overflow: 'hidden', background: '#0f1013', border: '3px solid #4a4e57', boxSizing: 'border-box', boxShadow: '0 24px 70px rgba(0,0,0,0.6)'}}>
        <div style={{position: 'absolute', left: 0, top: 0, width: W, height: BAR, background: 'linear-gradient(#2e3036,#26282d)', display: 'flex', alignItems: 'center', gap: 12, padding: '0 20px', boxSizing: 'border-box'}}>
          {['#ff5f57', '#febc2e', '#28c840'].map(c => (
            <div key={c} style={{width: 16, height: 16, borderRadius: 8, background: c, flexShrink: 0}} />
          ))}
          <div style={{marginLeft: 14, flex: 1, minWidth: 0, height: 40, borderRadius: 20, background: '#16171a', display: 'flex', alignItems: 'center', padding: '0 22px', overflow: 'hidden', whiteSpace: 'nowrap', fontFamily: FONT, fontSize: 24}}>
            <span style={{color: '#7d828c', fontWeight: 600}}>{scheme}</span>
            <span style={{color: '#e8eaed', fontWeight: 700}}>{rest}</span>
          </div>
        </div>
        <div style={{position: 'absolute', left: 0, top: BAR, width: W, height: VH, overflow: 'hidden', background: '#fff'}}>
          <Img src={img(p.img)} style={{position: 'absolute', left: 0, top: -scroll, width: W}} />
          {mark && markOp > 0.01 ? (
            <div
              style={{
                position: 'absolute',
                left: mark.x * k - 6,
                top: mark.y * k - 4 - scroll,
                width: mark.w * k + 12,
                height: mark.h * k + 8,
                background: HL,
                borderRadius: 4,
                mixBlendMode: 'multiply',
                opacity: markOp,
                clipPath: `inset(0 ${(1 - markU) * 100}% 0 0)`,
              }}
            />
          ) : null}
          <div style={{position: 'absolute', right: 6, top: 6 + (scroll / Math.max(1, maxScroll)) * (VH - Math.max(40, (VH * VH) / Math.max(imgH, VH)) - 12), width: 9, height: Math.max(40, (VH * VH) / Math.max(imgH, VH)), borderRadius: 5, background: 'rgba(60,64,72,0.55)'}} />
          {cursor > 0.01 ? <Img src={CURSOR} style={{position: 'absolute', left: W - 150 - 33, top: cursorY - 28, width: 56, opacity: cursor}} /> : null}
        </div>
      </div>
    </div>
  );
};
