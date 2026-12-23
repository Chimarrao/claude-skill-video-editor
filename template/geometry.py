"""Geometria dos grafos para o controle de qualidade: onde ficam rótulo, ícone e setas, e se algo se corta ou se sobrepõe.

Usado pelo plan.py (falha o build em STRICT) e por scripts/quality/gate_plan.py (confere de novo os JSONs gerados).
As constantes espelham src/lib/figure.tsx e src/lib/arrowBetween.tsx: se mudar o desenho lá, mude aqui (e rode
scripts/tests/test_engine_geometry.py).
"""

import re

SIZE_LABEL = 36  # fonte do rótulo (px)
WRAP = 16  # rótulos com mais de WRAP caracteres e um espaço quebram em 2 linhas (mais ícone, menos largura de texto)

SEPARATORS = ("·", "•", "|", "–", "—", "-", "/")  # token isolado entre espaços ("Android 3 · Honeycomb"): some na quebra de linha


def wrap_label(label):
    """Quebra o rótulo em 2 linhas no espaço mais próximo do meio quando passa de WRAP caracteres (o plan.py envia o texto já quebrado com \\n).
    Separador isolado ("·", "-"...) vira a própria quebra e não sobra pendurado no fim/início de uma linha.

    Args:
        label (str): Rótulo mostrado na tela.

    Returns:
        str: O rótulo.
    """
    if not label or "\n" in label or len(label) <= WRAP or " " not in label:
        return label
    center_value = len(label) / 2
    seps = [m.start() for m in re.finditer(r" (?:" + "|".join(re.escape(x) for x in SEPARATORS) + r") ", label)]
    if seps:
        pos = min(seps, key=lambda i: abs(i + 1 - center_value))
        return label[:pos] + "\n" + label[pos + 3 :]
    pos = min((i for i, c in enumerate(label) if c == " "), key=lambda i: abs(i - center_value))
    return label[:pos] + "\n" + label[pos + 1 :]


def n_lines(label):
    """Quantas linhas o rótulo ocupa.

    Args:
        label (str): Rótulo mostrado na tela.

    Returns:
        int: As linhas.
    """
    return (label or "").count("\n") + 1 if label else 0


def text_width(label):
    """Largura aproximada do texto do rótulo (maior linha), em px.

    Args:
        label (str): Rótulo mostrado na tela.

    Returns:
        float: A largura.
    """
    return max(40.0, max(len(l) for l in (label or " ").split("\n")) * SIZE_LABEL * 0.56)
LINE_H = 45  # altura de cada linha do rótulo (px), medida no render
FRAME_HALF = (960, 540)  # meio quadro 1920x1080, em coords do centro
SAFE = 60  # margem de segurança: nada (ícone ou rótulo) a menos de 60 px da borda (~3%)
AVATAR = (720, 300)  # (x, y): canto inferior direito reservado ao avatar do canal (== AVATAR_ZONE do plan.py)
TIP_GAP = 4  # vão entre a ponta da seta e o miolo da coluna (arrowBetween.tsx)
LABEL_DROP = 80  # seta que sai por baixo de um disco/foto redonda com rótulo começa depois do texto (figure.tsx → labelDrop)


def _core(o):
    """(largura, altura) do miolo desenhado do item (placa ou imagem), em px.

    Args:
        o (dict): Item já posicionado.

    Returns:
        tuple: Largura e altura.
    """
    h = o["h"]
    if o.get("plate") and o.get("ph"):
        return o["pw"] or h, o["ph"]
    return (o.get("iw") or h), (o.get("ih") or h)


def label_rect(o):
    """Retângulo do texto do rótulo (aproximado: fonte de 36 px) ou None. Disco/foto redonda: texto 46 px abaixo da borda; logo/imagem em coluna: na reserva de baixo.

    Args:
        o (dict): Item já posicionado.

    Returns:
        Optional[tuple]: O retângulo, ou None.
    """
    if not o.get("label"):
        return None
    cw, ch = _core(o)
    w = text_width(o["label"])
    n = n_lines(o["label"])
    is_free = o.get("bezel") or o.get("circular")
    cy = o["y"] + ch / 2 + (46 + (n - 1) * 18 if is_free else 8 + SIZE_LABEL * 1.35 * n / 2)
    half_width = LINE_H * n / 2 + 2  # n linhas de LINE_H px (a fonte de 36 px usa entrelinha ~1,25) + folga do contorno
    return (o["x"] - w / 2, cy - half_width, o["x"] + w / 2, cy + half_width)


def image_rect(o):
    """Retângulo do miolo (placa/imagem/disco).

    Args:
        o (dict): Item já posicionado.

    Returns:
        tuple: O retângulo.
    """
    cw, ch = _core(o)
    return (o["x"] - cw / 2, o["y"] - ch / 2, o["x"] + cw / 2, o["y"] + ch / 2)


def edge_points(a, b, e):
    """Pontos do caminho da seta a→b exatamente como o arrowBetween.tsx desenha (reta ou cotovelo com barramento).

    Args:
        a (dict): Item de onde a seta sai.
        b (dict): Item aonde ela chega.
        e (dict): A seta.

    Returns:
        list: Os pontos.
    """
    ca, cb = _core(a), _core(b)
    sa, sb = e["sides"]

    def anchor_point(o, side, drop):
        """Ponto onde a seta encosta no lado `side` do objeto.

        Args:
            o (dict): Item já posicionado.
            side (str): Lado.
            drop (float): Altura do rótulo abaixo do item.

        Returns:
            tuple: O ponto.
        """
        cw, ch = _core(o)
        is_free = o.get("bezel") or o.get("circular")
        n = n_lines(o.get("label"))
        col_extra = 0 if is_free else (8 + SIZE_LABEL * 1.35 * n if o.get("label") else 0)  # reserva (e vão) abaixo/acima do miolo nas colunas
        gap = 0 if is_free else TIP_GAP  # colunas: a seta encosta no miolo (figure.tsx → core; arrowBetween.tsx → anchor)
        if side == "bottom":
            return (o["x"], o["y"] + ch / 2 + col_extra + (LABEL_DROP + (n - 1) * 36 if (is_free and o.get("label") and drop) else 0))
        if side == "top":
            return (o["x"], o["y"] - ch / 2 - gap)
        if side == "right":
            return (o["x"] + cw / 2 + gap, o["y"])
        return (o["x"] - cw / 2 - gap, o["y"])

    p0, p3 = anchor_point(a, sa, True), anchor_point(b, sb, False)
    if e["style"] == "straight":
        return [p0, p3]
    bus = e.get("bus")
    if sa in ("bottom", "top"):
        m = bus if bus is not None else (p0[1] + p3[1]) / 2
        return [p0, (p0[0], m), (p3[0], m), p3]
    m = bus if bus is not None else (p0[0] + p3[0]) / 2
    return [p0, (m, p0[1]), (m, p3[1]), p3]


def _seg_hits_rect(p, q, r, tol=3.0):
    """O segmento p→q atravessa o retângulo r (encolhido em `tol` px)? (Liang–Barsky)

    Args:
        p (tuple): Começo do segmento.
        q (tuple): Fim do segmento.
        r (tuple): O retângulo.
        tol (float): Tolerância.

    Returns:
        bool: True se atravessa.
    """
    x0, y0, x1, y1 = r[0] + tol, r[1] + tol, r[2] - tol, r[3] - tol
    if x0 >= x1 or y0 >= y1:
        return False
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, p[0] - x0), (dx, x1 - p[0]), (-dy, p[1] - y0), (dy, y1 - p[1])):
        if abs(pp) < 1e-9:
            if qq < 0:
                return False
        else:
            t = qq / pp
            if pp < 0:
                if t > t1:
                    return False
                t0 = max(t0, t)
            else:
                if t < t0:
                    return False
                t1 = min(t1, t)
    return t0 <= t1


def _dist_rect(p, r):
    """Distância do ponto p ao retângulo r (0 se estiver dentro).

    Args:
        p (tuple): O ponto.
        r (tuple): O retângulo.

    Returns:
        float: A distância.
    """
    dx = max(r[0] - p[0], 0, p[0] - r[2])
    dy = max(r[1] - p[1], 0, p[1] - r[3])
    return (dx * dx + dy * dy) ** 0.5


def problems(items, edges):
    """Lista de problemas geométricos: seta cortando rótulo/ícone de qualquer item, ou rótulos/ícones sobrepostos.

    Args:
        items (list): Itens do grafo.
        edges (list): Setas entre os itens.

    Returns:
        list: Descrição de cada problema.
    """
    errors_found = []
    for e in edges:
        a, b = items[e["src"]], items[e["dst"]]
        pts = edge_points(a, b, e)
        for k, it in enumerate(items):
            if not it.get("img"):
                continue
            rects = [("rótulo", label_rect(it))]
            if k not in (e["src"], e["dst"]):
                rects.append(("ícone", image_rect(it)))
            for project_name, r in rects:
                if r and any(_seg_hits_rect(p, q, r) for p, q in zip(pts, pts[1:])):
                    errors_found.append(f"seta {e['src'] + 1}→{e['dst'] + 1} corta o {project_name} do item {k + 1} ({it.get('label') or it['img']})")
        d = _dist_rect(pts[-1], image_rect(b))
        if d > 14:
            errors_found.append(f"ponta da seta {e['src'] + 1}→{e['dst'] + 1} fica a {d:.0f}px do ícone do item {e['dst'] + 1} (seta solta)")
    rs = [(k, label_rect(it), image_rect(it)) for k, it in enumerate(items) if it.get("img")]
    for i, (k1, l1, im1) in enumerate(rs):
        for k2, l2, im2 in rs[i + 1 :]:
            for n1, r1 in (("rótulo", l1), ("ícone", im1)):
                for n2, r2 in (("rótulo", l2), ("ícone", im2)):
                    if r1 and r2 and r1[0] < r2[2] - 2 and r2[0] < r1[2] - 2 and r1[1] < r2[3] - 2 and r2[1] < r1[3] - 2 and (n1, n2) != ("ícone", "ícone"):
                        errors_found.append(f"{n1} do item {k1 + 1} sobrepõe o {n2} do item {k2 + 1}")
    return list(dict.fromkeys(errors_found))


def visible_rects(items):
    """Retângulos VISÍVEIS de cada item (ícone/placa e texto do rótulo), sem os espaçadores invisíveis das colunas: (k, nome, rect).

    Args:
        items (list): Itens do grafo.

    Yields:
        tuple: Posição do item, nome da parte e retângulo.
    """
    for k, o in enumerate(items):
        if not o.get("img"):
            continue
        yield k, "ícone", image_rect(o)
        lr = label_rect(o)
        if lr:
            yield k, "rótulo", lr


def visible_bbox(items):
    """Caixa que envolve só o que aparece na tela (ícones + rótulos): (x0, y0, x1, y1). Centralizar/ampliar por ela evita grafo torto no quadro.

    Args:
        items (list): Itens do grafo.

    Returns:
        tuple: A caixa.
    """
    rs = [r for _, _, r in visible_rects(items)]
    return (min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs))


def frame_problems(items, zoom=1.0, dx=0.0, dy=0.0, margin=SAFE):
    """Itens/rótulos fora da área segura do quadro (margem de `margin` px) ou dentro da zona do avatar, depois de ampliar por `zoom` e deslocar (dx, dy).

    Args:
        items (list): Itens do grafo.
        zoom (float): Ampliação.
        dx (float): Deslocamento horizontal, em pixels.
        dy (float): Deslocamento vertical, em pixels.
        margin (float): Folga.

    Returns:
        list: Descrição de cada problema.
    """
    errors_found = []
    for k, project_name, r in visible_rects(items):
        x0, y0, x1, y1 = r[0] * zoom + dx, r[1] * zoom + dy, r[2] * zoom + dx, r[3] * zoom + dy
        owner_name = f"{project_name} do item {k + 1} ({(items[k].get('label') or items[k]['img'])!r})".replace("\n", " ")
        if x0 < -FRAME_HALF[0] + margin or x1 > FRAME_HALF[0] - margin or y0 < -FRAME_HALF[1] + margin or y1 > FRAME_HALF[1] - margin:
            errors_found.append(f"{owner_name} sai da área segura do quadro ({x0:.0f},{y0:.0f})–({x1:.0f},{y1:.0f}; margem {margin}px)")
        if x1 > AVATAR[0] and y1 > AVATAR[1]:
            errors_found.append(f"{owner_name} invade a zona do avatar (canto inferior direito: até {x1:.0f},{y1:.0f})")
    return errors_found


def fit_shift(items, zoom=1.0, dx=0.0, dy=0.0, step_s=20, max_chars=200):
    """Menor deslocamento extra (ddx, ddy) que tira tudo da borda/zona do avatar; None se não houver. (0, 0) se já está tudo certo.

    Args:
        items (list): Itens do grafo.
        zoom (float): Ampliação.
        dx (float): Deslocamento horizontal, em pixels.
        dy (float): Deslocamento vertical, em pixels.
        step_s (float): Passo da busca, em pixels.
        max_chars (float): Maior deslocamento tentado, em pixels.

    Returns:
        Optional[tuple]: O deslocamento, ou None.
    """
    cands = sorted(((a, b) for a in range(-max_chars, max_chars + 1, step_s) for b in range(-max_chars, max_chars + 1, step_s)), key=lambda t: (t[0] ** 2 + t[1] ** 2, t))
    for a, b in cands:
        if not frame_problems(items, zoom, dx + a, dy + b):
            return a, b
    return None
