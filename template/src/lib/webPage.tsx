import {Img, Rect, Txt} from '@motion-canvas/2d';
import {all, createRef, createSignal, easeInOutCubic, easeOutCubic, ThreadGenerator, waitFor} from '@motion-canvas/core';
import {FONT, SHADOW} from './style';
import {Piece} from './cards';

/**
 * Motor de PÁGINA WEB: janela de navegador (barra de endereço) com a captura real de uma página (scripts/web/capture_page.mjs)
 * que ROLA sob um cursor que "arrasta" a página, com destaque opcional (`mark`) num trecho. É a versão "ao vivo" do print:
 * use em vez de `Screenshot` para GitHub, matérias, wikis, documentação.
 *
 * Várias `WebPage` seguidas com a MESMA imagem não saem/entram: a janela rola até o novo `y` (transição suave, como o foco do duelo);
 * cada uma ancorada na palavra da fala. Coordenadas (`y`, `mark`) em px CSS da captura (largura css_width do .json).
 */
export interface WebMark {
  x: number;
  y: number;
  w: number;
  h: number;
}
export interface WebPageProps {
  img: string;
  url: string;
  iw: number; // largura da imagem em px (já com a escala do dispositivo)
  ih: number;
  cssW: number; // largura CSS da captura
  y: number; // rolagem inicial em px CSS
  mark?: WebMark | null;
  width?: number; // largura da janela (1400 por padrão; borda direita < 1680 por causa da zona do avatar)
  height?: number; // altura da área da página (740)
}

const BAR = 64;
const CURSOR =
  'data:image/svg+xml;utf8,' +
  encodeURIComponent(
    "<svg xmlns='http://www.w3.org/2000/svg' width='56' height='56' viewBox='0 0 24 24'><path d='M5 3l14 8-6.5 1.5L9.5 19z' fill='white' stroke='black' stroke-width='1.4' stroke-linejoin='round'/></svg>",
  );

function splitUrl(url: string): [string, string] {
  const m = url.match(/^(https?:\/\/)(.*)$/);
  return m ? [m[1], m[2].replace(/\/$/, '')] : ['', url];
}

export function webPage(p: WebPageProps): Piece {
  const W = p.width ?? 1400;
  const VH = p.height ?? 740;
  const k = W / p.cssW; // px CSS -> px de tela
  const imgH = (p.ih / p.iw) * W;
  const maxScroll = Math.max(0, imgH - VH);
  const clampS = (cssY: number) => Math.max(0, Math.min(maxScroll, cssY * k));
  const scroll = createSignal(clampS(p.y));
  const markOp = createSignal(0);
  const markBox = createSignal<WebMark | null>(p.mark ?? null);
  const cursorOp = createSignal(0);
  const cursorY = createSignal(VH * 0.62);
  const [scheme, rest] = splitUrl(p.url);
  const win = createRef<Rect>();

  const thumbH = Math.max(40, (VH * VH) / Math.max(imgH, VH));
  const no = (
    <Rect
      ref={win}
      layout
      direction="column"
      radius={20}
      clip
      fill="#0f1013"
      stroke="#4a4e57"
      lineWidth={3}
      width={W}
      {...SHADOW}
    >
      <Rect layout height={BAR} width={W} fill="#2a2c31" alignItems="center" gap={12} padding={[0, 20]}>
        <Rect width={16} height={16} radius={8} fill="#ff5f57" />
        <Rect width={16} height={16} radius={8} fill="#febc2e" />
        <Rect width={16} height={16} radius={8} fill="#28c840" />
        <Rect layout height={40} grow={1} radius={20} fill="#16171a" alignItems="center" padding={[0, 22]} marginLeft={14}>
          <Txt text={scheme} fontFamily={FONT} fontWeight={600} fontSize={24} fill="#7d828c" />
          <Txt text={rest} fontFamily={FONT} fontWeight={700} fontSize={24} fill="#e8eaed" />
        </Rect>
      </Rect>
      <Rect width={W} height={VH} clip fill="#ffffff">
        <Img src={p.img} width={W} offset={[-1, -1]} layout={false} position={() => [-W / 2, -VH / 2 - scroll()]} />
        <Rect
          layout={false}
          offset={[-1, -1]}
          position={() => {
            const m = markBox();
            return m ? [-W / 2 + m.x * k - 10, -VH / 2 + m.y * k - 8 - scroll()] : [0, 0];
          }}
          width={() => (markBox() ? markBox()!.w * k + 20 : 0)}
          height={() => (markBox() ? markBox()!.h * k + 16 : 0)}
          radius={10}
          fill="rgba(255,212,59,0.22)"
          stroke="#ffd43b"
          lineWidth={5}
          opacity={markOp}
        />
        <Rect
          layout={false}
          offset={[1, -1]}
          position={() => [W / 2 - 6, -VH / 2 + (scroll() / Math.max(1, maxScroll)) * (VH - thumbH - 12) + 6]}
          width={9}
          height={thumbH}
          radius={5}
          fill="rgba(60,64,72,0.55)"
        />
        <Img src={CURSOR} width={56} layout={false} offset={[-0.6, -0.5]} position={() => [W / 2 - 150, -VH / 2 + cursorY()]} opacity={cursorOp} />
      </Rect>
    </Rect>
  ) as Rect;
  no.opacity(0);

  function* drag(toCssY: number, mark: WebMark | null): ThreadGenerator {
    const target = clampS(toCssY);
    const delta = target - scroll();
    yield* markOp(0, 0.2);
    markBox(mark);
    if (Math.abs(delta) > 4) {
      const span = Math.min(260, Math.max(90, Math.abs(delta) * 0.3)) * (delta > 0 ? -1 : 1);
      const from = VH * 0.62 - span / 2;
      cursorY(from);
      const dur = Math.min(1.6, Math.max(0.7, Math.abs(delta) / 1400));
      yield* cursorOp(1, 0.15);
      yield* all(scroll(target, dur, easeInOutCubic), cursorY(from + span, dur, easeInOutCubic));
      yield* cursorOp(0, 0.2);
    }
    if (mark) yield* markOp(1, 0.3);
  }

  return {
    no,
    kind: 'webpage',
    key: p.img,
    *enter() {
      no.scale(0.92);
      yield* all(no.opacity(1, 0.35), no.scale(1, 0.45, easeOutCubic));
      if (p.mark) {
        yield* waitFor(0.25);
        yield* markOp(1, 0.3);
      }
    },
    *setFocus(focus: string) {
      const f = JSON.parse(focus) as {y: number; mark?: WebMark | null};
      yield* drag(f.y, f.mark ?? null);
    },
    *exit() {
      yield* all(no.opacity(0, 0.28), no.scale(0.96, 0.28));
    },
  };
}
