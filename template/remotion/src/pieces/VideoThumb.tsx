import React from 'react';
import {Img} from 'remotion';
import {E, prog, lerp, FONT, SHADOW} from '../util';
import {img} from '../images';
import {Actor} from '../timeline';

/** Miniatura de vídeo (estilo cartão do YouTube) para citar outro vídeo na fala: capa grande, duração, título, canal e uma barra de progresso discreta.
 *  Só fade (tom sério): o cartão entra, o botão de play aparece e some, a barra avança até a peça sair. */
export const VideoThumb: React.FC<{a: Actor; t: number}> = ({a, t}) => {
  const p = a.props;
  const W = 1240;
  const H = Math.round(W / (p.asp ?? 16 / 9));
  const op = E('power2.out', t, a.t0, 0.35);
  const playOp = E('power2.out', t, a.t0 + 0.5, 0.3) * (1 - E('power2.in', t, a.t0 + 1.5, 0.3));
  const bar = prog(t, a.t0 + 1.0, Math.max(1, a.tExit - a.t0 - 1.2));
  return (
    <div style={{position: 'absolute', left: 960, top: 540, width: 'max-content', transform: 'translate(-50%,-50%)', fontFamily: FONT, opacity: op, display: 'flex', flexDirection: 'column', gap: 26}}>
      {p.heading ? <div style={{fontSize: 44, fontWeight: 800, color: '#c9ccd2', letterSpacing: 1}}>{p.heading}</div> : null}
      <div style={{width: W, borderRadius: 30, overflow: 'hidden', background: 'rgba(14,16,22,0.94)', border: '3px solid rgba(255,255,255,0.2)', boxShadow: SHADOW}}>
        <div style={{position: 'relative', width: W, height: H, background: '#000'}}>
          <Img src={img(p.img)} style={{width: W, height: H, objectFit: 'cover', display: 'block'}} />
          <div style={{position: 'absolute', left: W / 2 - 62, top: H / 2 - 62, width: 124, height: 124, borderRadius: 62, background: 'rgba(0,0,0,0.62)', display: 'grid', placeItems: 'center', opacity: playOp}}>
            <div style={{width: 0, height: 0, borderTop: '28px solid transparent', borderBottom: '28px solid transparent', borderLeft: '46px solid #fff', marginLeft: 10}} />
          </div>
          {p.duration ? <div style={{position: 'absolute', right: 20, bottom: 26, padding: '4px 14px', borderRadius: 10, background: 'rgba(0,0,0,0.82)', color: '#fff', fontSize: 34, fontWeight: 800}}>{p.duration}</div> : null}
          <div style={{position: 'absolute', left: 0, bottom: 0, height: 9, width: W, background: 'rgba(255,255,255,0.25)'}}>
            <div style={{height: '100%', width: W * lerp(0, 1, bar), background: '#ff2d2d'}} />
          </div>
        </div>
        <div style={{padding: '26px 40px 32px', display: 'flex', flexDirection: 'column', gap: 10}}>
          <div style={{fontSize: 54, fontWeight: 900, color: '#fff', lineHeight: 1.15}}>{p.title}</div>
          {p.channel ? <div style={{fontSize: 36, fontWeight: 700, color: '#c9ccd2', opacity: E('power2.out', t, a.t0 + 0.4, 0.4)}}>{p.channel}{p.meta ? `  ·  ${p.meta}` : ''}</div> : null}
        </div>
      </div>
    </div>
  );
};
