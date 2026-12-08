import React from 'react';
import {Img} from 'remotion';
import {E, lerp, FONT, MONO, tint, SHADOW} from '../util';
import {img} from '../images';
import {Actor} from '../timeline';

/** Comparação A × B: DOIS cartões sempre (nunca um item só), medalha VS, barras proporcionais quando os valores são numéricos, selo no vencedor. */
const num = (s: string) => {
  const m = String(s).replace(',', '.').match(/(\d+(?:\.\d+)?)/);
  return m ? parseFloat(m[1]) : null;
};
const unit = (s: string) => String(s).replace(/[~≈]?\s*\d+(?:[.,]\d+)?/, '').trim();

export const Versus: React.FC<{a: Actor; t: number}> = ({a, t}) => {
  const cols: any[] = a.props.columns;
  const lines: any[] = a.props.lines;
  const single = lines.length === 1;
  const CARD = 560;
  const title = single ? lines[0].label : null;
  // delta numérico (só quando todas as colunas têm número e a mesma unidade)
  let delta: string | null = null;
  let maxV = 1;
  const nums = single ? lines[0].values.map(num) : [];
  const same = single && nums.every((v: any) => v !== null) && new Set(lines[0].values.map(unit)).size === 1;
  if (same) {
    maxV = Math.max(...(nums as number[]));
    const d = Math.abs((nums[0] as number) - (nums[1] as number));
    delta = `diferença de ${d % 1 ? d.toFixed(1) : d} ${unit(lines[0].values[0])}`;
  }
  return (
    <div style={{position: 'absolute', left: 960, top: 540, width: 'max-content', transform: 'translate(-50%,-50%)', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 30, fontFamily: FONT}}>
      {title ? (
        <div style={{fontSize: 54, fontWeight: 900, color: '#fff', textShadow: '0 3px 14px rgba(0,0,0,0.75)', opacity: E('power2.out', t, a.t0, 0.35), transform: `translateY(${lerp(14, 0, E('power3.out', t, a.t0, 0.45))}px)`}}>{title}</div>
      ) : null}
      <div style={{display: 'flex', alignItems: 'stretch', position: 'relative'}}>
        {cols.map((c, i) => {
          const ts = a.t0 + 0.12 + i * 0.14;
          const op = E('power2.out', t, ts, 0.4);
          const x = lerp(i === 0 ? -90 : 90, 0, E('power3.out', t, ts, 0.6));
          const win = single && lines[0].wins === i;
          const v = single ? lines[0].values[i] : null;
          const frac = same ? (nums[i] as number) / maxV : 0;
          const bar = E('power3.out', t, a.t0 + 0.9 + i * 0.15, 0.8);
          const winGlow = win ? E('power2.out', t, a.t0 + 1.8, 0.4) : 0;
          return (
            <React.Fragment key={i}>
              {i === 1 ? <div style={{width: 150}} /> : null}
              <div style={{width: CARD, padding: '34px 36px 38px', boxSizing: 'border-box', borderRadius: 30, background: 'rgba(14,16,22,0.92)', border: `5px solid ${win && winGlow > 0 ? '#a6e22e' : tint(c.color, 0.75)}`, boxShadow: `${SHADOW}${winGlow ? `, 0 0 ${50 * winGlow}px ${tint('#a6e22e', 0.5 * winGlow)}` : ''}`, opacity: op, transform: `translateX(${x}px)`, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 20}}>
                <div style={{display: 'flex', alignItems: 'center', gap: 22}}>
                  {c.logo ? (
                    <div style={{width: 104, height: 104, borderRadius: 24, background: '#fff', display: 'grid', placeItems: 'center', boxShadow: '0 6px 18px rgba(0,0,0,0.4)'}}>
                      <Img src={img(c.logo)} style={{width: 72, height: 72, objectFit: 'contain'}} />
                    </div>
                  ) : null}
                  <div style={{fontSize: 44, fontWeight: 800, color: c.color, fontFamily: MONO, lineHeight: 1.1}}>{c.label}</div>
                </div>
                {single ? (
                  <>
                    <div style={{fontSize: Math.min(112, Math.floor(448 / (String(v).length * 0.62))), whiteSpace: 'nowrap', fontWeight: 800, color: win ? '#a6e22e' : '#fff', fontFamily: MONO, lineHeight: 1.05, opacity: E('power2.out', t, a.t0 + 0.7 + i * 0.15, 0.4), transform: `scale(${lerp(0.9, 1, E('back.out(1.6)', t, a.t0 + 0.7 + i * 0.15, 0.5))})`}}>{v}</div>
                    {same ? (
                      <div style={{width: '100%', height: 22, borderRadius: 11, background: 'rgba(255,255,255,0.08)', overflow: 'hidden'}}>
                        <div style={{width: `${frac * bar * 100}%`, height: '100%', borderRadius: 11, background: c.color}} />
                      </div>
                    ) : null}
                  </>
                ) : (
                  lines.map((l, k) => (
                    <div key={k} style={{width: '100%', opacity: E('power2.out', t, a.t0 + 0.7 + k * 0.4, 0.4)}}>
                      <div style={{fontSize: 26, color: '#c9ccd2', fontWeight: 600}}>{l.label}</div>
                      <div style={{fontSize: 46, fontWeight: 800, fontFamily: MONO, color: l.wins === i ? '#a6e22e' : '#fff'}}>{l.values[i]}</div>
                    </div>
                  ))
                )}
              </div>
            </React.Fragment>
          );
        })}
        <div style={{position: 'absolute', left: CARD - 5 + 75 - 56, top: '50%', width: 112, height: 112, marginTop: -56, borderRadius: '50%', background: '#f92672', border: '5px solid #fff', boxShadow: '0 10px 30px rgba(0,0,0,0.55)', display: 'grid', placeItems: 'center', fontSize: 44, fontWeight: 900, color: '#fff', transform: `scale(${E('back.out(2.2)', t, a.t0 + 0.45, 0.5)})`}}>VS</div>
      </div>
      {delta ? (
        <div style={{fontSize: 38, fontWeight: 800, color: '#ffd166', padding: '10px 28px', borderRadius: 40, background: 'rgba(14,16,22,0.92)', border: '3px solid rgba(255,209,102,0.7)', opacity: E('power2.out', t, a.t0 + 1.7, 0.4), transform: `translateY(${lerp(14, 0, E('power3.out', t, a.t0 + 1.7, 0.5))}px)`}}>{delta}</div>
      ) : null}
    </div>
  );
};
