/* Transições aprovadas pelo usuário. O desenho é o mesmo da página em que ele escolheu (Tecnologia/_transicoes).
 * Transição nova só entra aqui depois do ok dele.
 *
 * Cada uma recebe (g, A, B, p, W, H, colors): contexto do canvas, imagem que sai, imagem que entra, andamento de 0 a 1,
 * tamanho da tela e as cores do config.json. Em p=0 a tela é só A; em p=1, só B. */
(() => {
  // Amostras do borrão de movimento
  const BLUR_STEPS = 14;
  /** Limita entre 0 e 1. */
  const clamp = (value) => Math.max(0, Math.min(1, value));
  /** Andamento de um trecho [from, to] dentro de p. */
  const part = (p, from, to) => clamp((p - from) / (to - from));
  /** Acelera e freia. */
  const both = (p) => (p < 0.5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2);
  /** Imagem na tela toda, deslocada. */
  const put = (g, image, W, H, x = 0) => g.drawImage(image, x, 0, W, H);
  /** Desenha só dentro do caminho dado. */
  const inside = (g, path, draw) => { g.save(); g.beginPath(); path(); g.clip(); draw(); g.restore(); };

  const DRAW = {
    /** A cena nova chega pela direita e empurra a anterior. */
    empurrar(g, A, B, p, W, H) {
      for (let step = 0; step < BLUR_STEPS; step++) {
        const q = both(clamp(p + ((step + 0.5) / BLUR_STEPS - 0.5) * 0.06));
        // Média dos instantes: o borrão de quem se move de verdade
        g.globalAlpha = 1 / (step + 1);
        put(g, A, W, H, -W * q);
        put(g, B, W, H, W * (1 - q));
      }
      g.globalAlpha = 1;
    },
    /** Uma faixa na cor de destaque cruza a tela e revela a cena nova. */
    diagonal(g, A, B, p, W, H, colors) {
      const lean = H * 0.45, edge = (q) => -lean + (W + 2 * lean) * q;
      const slab = (x) => { g.moveTo(-lean * 2, 0); g.lineTo(x + lean, 0); g.lineTo(x, H); g.lineTo(-lean * 2, H); g.closePath(); };
      put(g, A, W, H);
      g.fillStyle = colors.destaque; g.beginPath(); slab(edge(both(part(p, 0, 0.86)))); g.fill();
      inside(g, () => slab(edge(both(part(p, 0.14, 1)))), () => put(g, B, W, H));
    },
    /** O bloco do cursor varre linha por linha e escreve a cena nova. */
    terminal(g, A, B, p, W, H, colors) {
      const rows = 9, height = H / rows;
      put(g, A, W, H);
      for (let row = 0; row < rows; row++) {
        const q = part(p, row * 0.055, 0.56 + row * 0.055), x = W * both(q);
        if (q <= 0) continue;
        const top = Math.floor(row * height), size = Math.ceil(height);
        inside(g, () => g.rect(0, top, x, size), () => put(g, B, W, H));
        if (q < 1) { g.fillStyle = colors.grade; g.fillRect(x, top + size * 0.12, W * 0.022, size * 0.76); }
      }
    },
  };

  window.TRANSITIONS = Object.keys(DRAW);
  /** Desenha um instante, com as pontas exatas. */
  window.drawTransition = (g, name, A, B, p, W, H, colors) => {
    g.save();
    if (p <= 0) put(g, A, W, H);
    else if (p >= 1) put(g, B, W, H);
    else DRAW[name](g, A, B, p, W, H, colors);
    g.restore();
  };
})();
