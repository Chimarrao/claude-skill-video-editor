import plan from '../data/plan.json';
import scenesJson from '../data/scenes.json';

/**
 * Compila scenes.json + plan.json (plan.py) em "atores" com tempo absoluto: cada peça sabe quando entra, quando começa a sair e quando some.
 * Regras (as mesmas dos gates): UMA peça por vez na tela; a peça anterior sai ANTES da próxima entrar; clipe de B-roll (evento -vaK) esconde tudo;
 * WebPage seguida de WebPage da MESMA imagem NÃO sai/entra: a janela rola.
 */
export const EV: Record<string, number> = {};
for (const [n, t] of plan.events as [string, number][]) EV[n] = t;
export const ev = (n: string): number => {
  if (!(n in EV)) throw new Error('evento inexistente: ' + n);
  return EV[n];
};
export const hasEv = (n: string) => n in EV;
export const DURATION: number = (plan as any).duration;

export const EXIT_DUR = 0.3; // fade de saída padrão
export const ANTICIPATE = 0.3; // a peça anterior termina de sair quando a próxima entra

export interface FocusPt {
  t: number;
  y: number;
  mark: any;
}
export interface Actor {
  type: string; // graph | webpage | gallery | screen | comparison | pages | bars | impact | shortlist | broll
  sceneId: string;
  props: any;
  scene?: any;
  t0: number; // entra
  tExit: number; // começa a sair
  tEnd: number; // some de vez
  focus?: FocusPt[]; // webpage: pontos de rolagem
  key: string;
}

const beatNum = (b: string) => Number(b.replace('b', '').replace('in', '0'));

function composite(c: any, out: Actor[]) {
  const tOut = ev(`${c.id}-out`);
  const vas: number[] = [];
  for (let k = 0; k < (c.nva ?? 0); k++) vas.push(ev(`${c.id}-va${k}`));
  const pieces = (c.pieces as any[]).filter(p => p.slot !== 'overlay');
  const order = pieces.map((p, i) => ({p, i})).sort((a, b) => beatNum(a.p.beat) - beatNum(b.p.beat) || a.i - b.i);
  const groups: Actor[] = [];
  let last: Actor | null = null;
  for (const {p} of order) {
    const t = ev(`${c.id}-${p.beat}`);
    const sameImgScroll =
      last &&
      p.kind === 'webpage' &&
      last.type === 'webpage' &&
      last.props.img === p.props.img &&
      !vas.some(v => v > last!.t0 && v <= t);
    if (sameImgScroll) {
      last!.focus!.push({t, y: p.props.y, mark: p.props.mark ?? null});
      continue;
    }
    const a: Actor = {
      type: p.kind,
      sceneId: c.id,
      props: p.props,
      scene: c,
      t0: t,
      tExit: 0,
      tEnd: 0,
      key: `${c.id}#${groups.length}`,
      focus: p.kind === 'webpage' ? [{t, y: p.props.y, mark: p.props.mark ?? null}] : undefined,
    };
    groups.push(a);
    last = a;
  }
  groups.forEach((a, i) => {
    let exit = tOut;
    const next = groups[i + 1];
    if (next) exit = Math.min(exit, next.t0 - ANTICIPATE);
    const va = vas.find(v => v > a.t0 + 0.2);
    if (va !== undefined) exit = Math.min(exit, va - 0.15);
    exit = Math.max(exit, a.t0 + 0.8);
    a.tExit = exit;
    a.tEnd = exit + (va !== undefined && exit === va - 0.15 ? 0.15 : EXIT_DUR);
    out.push(a);
  });
}

export const actors: Actor[] = [];
for (const c of scenesJson as any[]) {
  if (c.kind === 'section' || c.kind === 'item') composite(c, actors);
  else if (c.kind === 'impact') {
    const t0 = ev(`${c.id}-in`);
    const tOut = ev(`${c.id}-out`);
    actors.push({type: 'impact', sceneId: c.id, props: c, t0, tExit: tOut, tEnd: tOut + 0.4, key: c.id});
  } else if (c.kind === 'shortlist') {
    const t0 = ev(`${c.id}-in`);
    const tOut = ev(`${c.id}-out`);
    actors.push({type: 'shortlist', sceneId: c.id, props: c, t0, tExit: tOut, tEnd: tOut + 0.4, key: c.id});
  } else if (c.kind === 'broll') {
    if (c.dur && (c.label || c.data || c.logo)) {
      const t0 = ev(`${c.id}-in`);
      actors.push({type: 'broll', sceneId: c.id, props: c, t0, tExit: t0 + (c.delay ?? 0.6) + Math.max(c.dur - 0.9, 0.2) + 0.45, tEnd: t0 + (c.delay ?? 0.6) + Math.max(c.dur - 0.9, 0.2) + 0.45 + 0.3, key: c.id});
    }
  } else if (c.kind === 'graph') {
    throw new Error('cena graph solta (kind=graph) nao suportada neste motor: use Block(...Graph)');
  } else throw new Error('tipo de cena desconhecido: ' + c.kind);
}
actors.sort((a, b) => a.t0 - b.t0);
// Janela de navegador contínua: WebPage da MESMA imagem em blocos consecutivos (sem outra peça nem clipe no meio) = UMA janela que rola.
{
  const vaTimes = Object.entries(EV).filter(([n]) => /-va\d+$/.test(n)).map(([, t]) => t);
  for (let i = 0; i + 1 < actors.length; ) {
    const a = actors[i];
    const b = actors[i + 1];
    if (a.type === 'webpage' && b.type === 'webpage' && a.props.img === b.props.img && b.t0 - a.tExit < 3 && !vaTimes.some(v => v > a.t0 && v <= b.t0)) {
      a.focus!.push(...b.focus!);
      a.tExit = b.tExit;
      a.tEnd = b.tEnd;
      actors.splice(i + 1, 1);
    } else i++;
  }
}

/** Intervalos de frames [f0,f1) com algo na tela (para renderizar só o necessário). */
export function activeRanges(fps = 30, pad = 3): [number, number][] {
  const r: [number, number][] = actors
    .map(a => [Math.max(0, Math.floor((a.t0 - 0.05) * fps) - pad), Math.ceil((a.tEnd + 0.1) * fps) + pad] as [number, number])
    .sort((x, y) => x[0] - y[0]);
  const out: [number, number][] = [];
  for (const q of r) {
    const l = out[out.length - 1];
    if (l && q[0] <= l[1]) l[1] = Math.max(l[1], q[1]);
    else out.push([q[0], q[1]]);
  }
  return out;
}
