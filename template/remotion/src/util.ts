import type {CSSProperties} from 'react';
import gsap from 'gsap';

export const FPS = 30;
export const W = 1920;
export const H = 1080;

const cache: Record<string, (p: number) => number> = {};
/** Easing do GSAP (ex.: 'power3.out', 'back.out(1.7)', 'power2.inOut') como função pura p∈[0,1] -> valor. */
// Tom sério: curvas quase lineares (sem a desaceleração "fluida" de power2/power3); entra, aparece, fica.
const DIRETO: Record<string, string> = {'power2.out': 'power1.out', 'power3.out': 'power1.out', 'power2.inOut': 'power1.inOut'};
export const ease = (name: string): ((p: number) => number) => (cache[name] ??= gsap.parseEase(DIRETO[name] ?? name) as any);
export const clamp01 = (x: number) => Math.max(0, Math.min(1, x));
/** Progresso linear 0..1 de `t` em [start, start+dur]. */
export const prog = (t: number, start: number, dur: number) => clamp01((t - start) / dur);
/** Progresso com easing do GSAP. */
export const E = (name: string, t: number, start: number, dur: number) => ease(name)(prog(t, start, dur));
export const lerp = (a: number, b: number, p: number) => a + (b - a) * p;

export const FONT = "Inter, 'Helvetica Neue', Helvetica, Arial, sans-serif";
export const MONO = "'JetBrains Mono', 'SF Mono', Menlo, Consolas, monospace";
export const WHITE = '#ffffff';
export const HIGHLIGHT = '#ffd166';
export const ACCENTS = ['#ff7b3a', '#3fa3ff', '#3ddc97', '#ffc857', '#c77dff', '#ff5c8a'];
export const MK = {green: '#a6e22e', blue: '#66d9ef', pink: '#f92672', yellow: '#e6db74', orange: '#fd971f', purple: '#ae81ff'};

export function tint(hex: string, a: number): string {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}

export const SHADOW = '0 10px 32px rgba(0,0,0,0.55)';
export const DROP = 'drop-shadow(0 10px 18px rgba(0,0,0,0.5))';
/** Texto de rótulo legível sobre qualquer vídeo: branco, contorno escuro por fora, sombra suave. */
export const LABEL_STYLE: CSSProperties = {
  fontFamily: FONT,
  fontWeight: 800,
  fontSize: 36,
  color: WHITE,
  WebkitTextStroke: '9px #0b0b10',
  paintOrder: 'stroke fill',
  strokeLinejoin: 'round',
  textShadow: '0 3px 14px rgba(0,0,0,0.75)',
  whiteSpace: 'pre',
  textAlign: 'center',
  lineHeight: 1.2,
};
