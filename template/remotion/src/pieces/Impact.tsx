import React from 'react';
import {E, lerp, FONT} from '../util';
import {Actor} from '../timeline';

/** Texto de impacto do canal (estilo reportagem): faixa escura de ponta a ponta, filetes vermelhos, linhas em MAIÚSCULAS, palavra-chave *assim* em vermelho com filete. */
const RED = '#ff5a5f';
export const Impact: React.FC<{a: Actor; t: number}> = ({a, t}) => {
  const lines: string[] = a.props.lines;
  const size: number = a.props.size ?? 120;
  const height = lines.length * size * 1.25 + size * 1.1;
  const strip = E('power2.out', t, a.t0, 0.2);
  const grow = E('power3.out', t, a.t0, 0.4);
  return (
    <div style={{position: 'absolute', left: 0, top: 540 - height / 2, width: 1920, height, background: 'rgba(6,8,14,0.66)', opacity: strip, transform: `scaleY(${lerp(0.2, 1, grow)})`, transformOrigin: '50% 50%', fontFamily: FONT}}>
      <div style={{position: 'absolute', left: 0, top: 0, width: 1920, height: 4, background: RED}} />
      <div style={{position: 'absolute', left: 0, bottom: 0, width: 1920, height: 4, background: RED}} />
      <div style={{position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: size * 0.12, transform: `scaleY(${1 / lerp(0.2, 1, grow)})`}}>
        {lines.map((line, li) => {
          const ts = a.t0 + 0.2 + li * 0.18;
          return (
            <div key={li} style={{display: 'flex', gap: size * 0.3, opacity: E('power2.out', t, ts, 0.5), transform: `translateY(${lerp(40, 0, E('power3.out', t, ts, 0.5))}px)`}}>
              {(() => {
                let marking = false;
                return line.split(' ').map((raw, wi) => {
                  const opens = raw.startsWith('*');
                  const closes = raw.endsWith('*');
                  if (opens) marking = true;
                  const w = raw.replace(/\*/g, '');
                  const marked = marking;
                  if (closes) marking = false;
                  return (
                    <div key={wi} style={{position: 'relative', fontSize: size, fontWeight: 800, letterSpacing: size * 0.03, color: marked ? RED : '#fff', textShadow: '0 3px 22px rgba(0,0,0,0.75)', lineHeight: 1.2}}>
                      {w}
                      {marked ? <div style={{position: 'absolute', left: 0, bottom: size * 0.02, height: Math.max(5, size * 0.06), width: '100%', background: RED, transformOrigin: '0 50%', transform: `scaleX(${E('power3.out', t, a.t0 + 0.7 + li * 0.18, 0.45)})`}} /> : null}
                    </div>
                  );
                });
              })()}
            </div>
          );
        })}
      </div>
    </div>
  );
};
