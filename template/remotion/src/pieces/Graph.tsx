import React from 'react';
import {Img} from 'remotion';
import {E, lerp, LABEL_STYLE, HIGHLIGHT} from '../util';
import {img} from '../images';
import {ev, Actor} from '../timeline';

type Side = 'left' | 'right' | 'top' | 'bottom';
interface Item {
  img: string | null;
  x: number;
  y: number;
  h: number;
  plate?: boolean;
  circular?: boolean;
  bezel?: boolean;
  label?: string | null;
  pw?: number | null;
  ph?: number | null;
  iw?: number | null;
  ih?: number | null;
  highlight?: boolean;
  target?: number | null;
}
interface Edge {
  src: number;
  dst: number;
  when: number;
  sides: [Side, Side];
  style: 'straight' | 'elbow';
  bus?: number | null;
}

const TIP = 4;
const THICK = 11;
const HEAD_L = 30;
const HEAD_W = 17;
const nLines = (l?: string | null) => (l ? l.split('\n').length : 1);
const fixLabel = (l: string) => (/^[a-z]+[A-Z]/.test(l) ? l : l.charAt(0).toUpperCase() + l.slice(1));
const round = (it: Item) => !!(it.bezel || it.circular);

function core(it: Item): [number, number] {
  if (round(it)) return [it.h, it.h];
  if (it.plate && it.pw && it.ph) return [it.pw, it.ph];
  if (it.iw && it.ih) return [it.iw, it.ih];
  return [it.h, it.h];
}
function colHeight(it: Item): number {
  const [, ch] = core(it);
  if (round(it) || !it.label) return ch;
  return ch + 2 * 36 * 1.35 * nLines(it.label) + 16;
}
function anchor(it: Item, side: Side, drop = 0): [number, number] {
  const [cw, ch] = core(it);
  if (side === 'bottom') return round(it) ? [it.x, it.y + it.h / 2 + drop] : [it.x, it.y + colHeight(it) / 2];
  if (side === 'left') return [it.x - cw / 2 - TIP, it.y];
  if (side === 'right') return [it.x + cw / 2 + TIP, it.y];
  return [it.x, it.y - ch / 2 - TIP];
}

type P = [number, number];
function roundedPath(pts: P[], r: number): string {
  if (pts.length === 2 || r <= 0) return 'M' + pts.map(p => p.join(' ')).join(' L');
  let d = `M${pts[0][0]} ${pts[0][1]}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const [a, b, c] = [pts[i - 1], pts[i], pts[i + 1]];
    const l1 = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const l2 = Math.hypot(c[0] - b[0], c[1] - b[1]);
    const rr = Math.min(r, l1 / 2, l2 / 2);
    const s: P = [b[0] - ((b[0] - a[0]) / l1) * rr, b[1] - ((b[1] - a[1]) / l1) * rr];
    const e: P = [b[0] + ((c[0] - b[0]) / l2) * rr, b[1] + ((c[1] - b[1]) / l2) * rr];
    d += ` L${s[0]} ${s[1]} Q${b[0]} ${b[1]} ${e[0]} ${e[1]}`;
  }
  const z = pts[pts.length - 1];
  return d + ` L${z[0]} ${z[1]}`;
}

export function graphTimes(a: Actor): {ti: number[]; tn: number[]} {
  const items: Item[] = a.props.items;
  const edges: Edge[] = a.props.edges ?? [];
  const events: (string | null)[] = a.props.events ?? [];
  const ti: number[] = [];
  const tn: number[] = [];
  let cur = a.t0;
  items.forEach((it, i) => {
    if (!it.img) {
      ti.push(NaN);
      tn.push(NaN);
      return;
    }
    const e = events[i];
    if (e) cur = ev(e);
    ti.push(cur);
    tn.push(cur + (edges.some(x => x.when === i) ? 0.2 : 0));
    if (!e) cur += 0.55;
  });
  return {ti, tn};
}

const Node: React.FC<{it: Item; t: number; tn: number; pulse: boolean}> = ({it, t, tn, pulse}) => {
  const [cw, ch] = core(it);
  const op = E('power2.out', t, tn, 0.35);
  const sc = lerp(0.8, 1, E('back.out(1.6)', t, tn, 0.5));
  const dy = lerp(16, 0, E('power3.out', t, tn, 0.45));
  const label = it.label ? fixLabel(it.label) : null;
  const n = nLines(it.label);
  const reserve = 36 * 1.35 * n;
  const labelY = round(it) ? it.h / 2 + 46 + (n - 1) * 18 : ch / 2 + 8 + reserve / 2;
  const src = img(it.img);
  let body: React.ReactNode;
  if (it.bezel) {
    body = (
      <div style={{position: 'absolute', left: -it.h / 2, top: -it.h / 2, width: it.h, height: it.h, borderRadius: '50%', background: 'rgba(10,12,18,0.62)', border: '4px solid rgba(255,255,255,0.92)', boxSizing: 'border-box', boxShadow: '0 10px 32px rgba(0,0,0,0.55)', display: 'grid', placeItems: 'center'}}>
        <Img src={src} style={{width: it.h * 0.56, height: it.h * 0.56}} />
      </div>
    );
  } else if (it.circular) {
    body = (
      <div style={{position: 'absolute', left: -it.h / 2, top: -it.h / 2, width: it.h, height: it.h, borderRadius: '50%', overflow: 'hidden', border: '10px solid #fff', boxSizing: 'border-box', boxShadow: '0 10px 32px rgba(0,0,0,0.55)'}}>
        <Img src={src} style={{width: '100%', height: '100%', objectFit: 'cover'}} />
      </div>
    );
  } else if (it.plate && it.pw && it.ph) {
    body = (
      <div style={{position: 'absolute', left: -cw / 2, top: -ch / 2, width: cw, height: ch, borderRadius: Math.min(28, ch * 0.2), background: '#fff', boxShadow: '0 10px 32px rgba(0,0,0,0.55)', display: 'grid', placeItems: 'center'}}>
        <Img src={src} style={{width: it.iw ?? undefined, height: it.ih ?? undefined}} />
      </div>
    );
  } else {
    body = <Img src={src} style={{position: 'absolute', left: -cw / 2, top: -ch / 2, width: cw, height: ch, filter: 'drop-shadow(0 10px 16px rgba(0,0,0,0.5))'}} />;
  }
  // destaque: contorno que pulsa 3x (0.5 s cada) logo depois de entrar
  let ring: React.ReactNode = null;
  if (pulse) {
    const tt = t - (tn + 0.35);
    if (tt > 0 && tt < 1.7) {
      const ph = (tt % 0.5) / 0.5;
      const k = tt < 1.5 ? Math.sin(Math.PI * ph) : Math.max(0, 1 - (tt - 1.5) / 0.2);
      ring = (
        <div style={{position: 'absolute', left: -(cw + 28) / 2, top: -(ch + 28) / 2, width: cw + 28, height: ch + 28, borderRadius: 38, boxSizing: 'border-box', border: `${3 + 5 * k}px solid ${HIGHLIGHT}`, opacity: 0.35 + 0.65 * k}} />
      );
    }
  }
  return (
    <div style={{position: 'absolute', left: it.x, top: it.y, width: 0, height: 0, opacity: op, transform: `translateY(${dy}px) scale(${sc})`}}>
      {body}
      {ring}
      {label ? <div style={{...LABEL_STYLE, position: 'absolute', left: -400, width: 800, top: labelY - 22}}>{label}</div> : null}
    </div>
  );
};

export const Graph: React.FC<{a: Actor; t: number}> = ({a, t}) => {
  const items: Item[] = a.props.items;
  const edges: Edge[] = a.props.edges ?? [];
  const zoom = a.props.zoom ?? 1.5;
  const dx = a.props.dx ?? 0;
  const dy = a.props.dy ?? 0;
  const {ti, tn} = graphTimes(a);
  // Equilíbrio durante a revelação: o centro do que JÁ apareceu fica no centro do quadro; ao completar, volta ao centro do grafo todo (nunca um lado vazio).
  const shown = items.map((it, i) => (it.img ? {it, w: E('power3.out', t, tn[i], 0.7)} : null)).filter(Boolean) as {it: Item; w: number}[];
  const W = shown.reduce((q, o) => q + o.w, 0);
  const fx = shown.reduce((q, o) => q + o.it.x, 0) / Math.max(shown.length, 1);
  const fy = shown.reduce((q, o) => q + o.it.y, 0) / Math.max(shown.length, 1);
  const vx = W > 0.001 ? shown.reduce((q, o) => q + o.w * o.it.x, 0) / W : fx;
  const vy = W > 0.001 ? shown.reduce((q, o) => q + o.w * o.it.y, 0) / W : fy;
  const sx = fx - vx;
  const sy = fy - vy;
  return (
    <div style={{position: 'absolute', left: 960 + dx, top: 540 + dy, width: 0, height: 0, transform: `scale(${zoom}) translate(${sx}px, ${sy}px)`}}>
      <svg width={1} height={1} style={{position: 'absolute', left: 0, top: 0, overflow: 'visible', filter: 'drop-shadow(0 6px 10px rgba(0,0,0,0.5))'}}>
        {edges.map((e, k) => {
          const A = items[e.src];
          const B = items[e.dst];
          const drop = e.sides[0] === 'bottom' && round(A) && A.label ? 80 + (nLines(A.label) - 1) * 36 : 0;
          const p0 = anchor(A, e.sides[0], drop);
          const p3 = anchor(B, e.sides[1]);
          const horizontal = e.sides[0] === 'right' || e.sides[0] === 'left';
          const mid = e.bus != null ? e.bus : horizontal ? (p0[0] + p3[0]) / 2 : (p0[1] + p3[1]) / 2;
          const p1: P = horizontal ? [mid, p0[1]] : [p0[0], mid];
          const p2: P = horizontal ? [mid, p3[1]] : [p3[0], mid];
          const pts: P[] = e.style === 'elbow' ? [p0, p1, p2, p3] : [p0, p3];
          const prev = pts[pts.length - 2];
          const L = Math.hypot(p3[0] - prev[0], p3[1] - prev[1]) || 1;
          const dir: P = [(p3[0] - prev[0]) / L, (p3[1] - prev[1]) / L];
          const lineEnd: P = [p3[0] - dir[0] * (HEAD_L - 4), p3[1] - dir[1] * (HEAD_L - 4)];
          const linePts = pts.slice(0, -1).concat([lineEnd]);
          const u = E('power2.inOut', t, ti[e.when] ?? 0, 0.35);
          const hp = E('back.out(2)', t, (ti[e.when] ?? 0) + 0.25, 0.2);
          const base: P = [p3[0] - dir[0] * HEAD_L, p3[1] - dir[1] * HEAD_L];
          const nrm: P = [-dir[1], dir[0]];
          const head = `${p3[0]},${p3[1]} ${base[0] + nrm[0] * HEAD_W},${base[1] + nrm[1] * HEAD_W} ${base[0] - nrm[0] * HEAD_W},${base[1] - nrm[1] * HEAD_W}`;
          return (
            <g key={k}>
              {u > 0.001 ? (
                <path d={roundedPath(linePts, e.style === 'elbow' ? 44 : 0)} pathLength={1} fill="none" stroke="#fff" strokeWidth={THICK} strokeLinecap="round" strokeLinejoin="round" strokeDasharray={`${u} 2`} />
              ) : null}
              {hp > 0 ? (
                <polygon points={head} fill="#fff" stroke="#fff" strokeWidth={4} strokeLinejoin="round" opacity={hp} style={{transformOrigin: `${p3[0]}px ${p3[1]}px`, transform: `scale(${lerp(0.5, 1, hp)})`}} />
              ) : null}
            </g>
          );
        })}
      </svg>
      {items.map((it, i) =>
        it.img && t >= tn[i] - 0.01 ? <Node key={i} it={it} t={t} tn={tn[i]} pulse={!!it.highlight} /> : null,
      )}
    </div>
  );
};
