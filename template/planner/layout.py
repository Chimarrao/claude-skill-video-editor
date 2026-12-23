"""Posição dos itens e das setas de um grafo, em pixels a partir do centro do quadro."""

from collections import defaultdict

import geometry

from planner.images import aspect, ensure_mono, resolve_icon
from planner.state import state

# Altura do cartão branco em relação à altura nominal do item
PLATE_RATIO = 1.35
# Espaço mínimo entre irmãos e entre níveis
SIBLING_GAP, LEVEL_GAP = 70, 230
# Diferença de altura aceita entre cartões de irmãos
MAX_SIBLING_RATIO = 1.35
# Região inicial do grafo em tela cheia; se algo não couber, tenta regiões cada vez menores
FULL_WIDTHS, FULL_HEIGHT = (1720, 1640, 1560, 1480, 1400, 1320, 1240), 900


# ---------- tamanho de cada item ----------
def plate_size(item):
    """Tamanho do cartão e da logo dentro dele, sem deformar logos largas nem altas.

    Args:
        item (dict): Item do grafo.

    Returns:
        dict: Medidas do cartão e da imagem.
    """
    ratio, plate = aspect(item["img"]), item["h"] * PLATE_RATIO
    height = plate * 0.62
    width = height * ratio
    if width > plate * 2.4:
        width = plate * 2.4
        height = width / ratio
    if ratio < 1:
        height = min(min(width, plate * 0.62) / ratio, plate * 0.7)
        width = height * ratio
    return {"pw": max(plate, width + 0.34 * plate), "ph": plate, "iw": width, "ih": height}


def geom(item):
    """Tamanhos do item antes da escala: cartão (pw, ph), imagem (iw, ih) e caixa com o rótulo (w, h).

    Args:
        item (dict): Item do grafo.

    Returns:
        dict: As medidas.
    """
    height = item["h"]
    if item["circular"] or item.get("bezel"):
        size = {"pw": None, "ph": None, "iw": height, "ih": height}
        box_width, box_height = height, height
    elif item["plate"]:
        size = plate_size(item)
        box_width, box_height = size["pw"], size["ph"]
    else:
        width = height * aspect(item["img"])
        size = {"pw": None, "ph": None, "iw": width, "ih": height}
        box_width, box_height = width, height
    if item["label"]:
        label = geometry.wrap_label(item["label"])
        # o rótulo reserva o mesmo espaço em cima, para o ícone continuar no centro da caixa
        box_height += 2 * (geometry.SIZE_LABEL * 1.35 * geometry.n_lines(label)) + 8
        box_width = max(box_width, geometry.text_width(label) * 0.58 / 0.56)
    return {**size, "w": box_width, "h": box_height}


def scale_geom(item, scale):
    """Tamanhos do cartão e da imagem já na escala.

    Args:
        item (dict): Item do grafo.
        scale (float): Fator de escala.

    Returns:
        dict: As medidas na escala.
    """
    if not item["img"]:
        return {}
    size = geom(item)
    return {key: round(size[key] * scale, 1) if size[key] else None for key in ("pw", "ph", "iw", "ih")}


def rectangle(item, placed):
    """Retângulo (x0, y0, x1, y1) da caixa do item na posição dele.

    Args:
        item (dict): Item do grafo.
        placed (dict): Posição do item.

    Returns:
        tuple: O retângulo.
    """
    size = geom(item)
    scale = placed["h"] / item["h"] if item["h"] else 1
    half_width, half_height = size["w"] * scale / 2, size["h"] * scale / 2
    return placed["x"] - half_width, placed["y"] - half_height, placed["x"] + half_width, placed["y"] + half_height


def resolve_image(item):
    """Troca a imagem do item pelo arquivo: ícone recolorido ou logo em cinza.

    Args:
        item (dict): Item do grafo.
    """
    item["bezel"] = False
    if item["img"] and item["img"].startswith("ic:"):
        item["img"] = resolve_icon(item["img"], item["color"])
        item["bezel"] = item["bezel_forced"] is not False
    elif item["img"] and item.get("mono"):
        item["img"] = ensure_mono(item["img"])


def index_of(items):
    """id do item -> posição na lista.

    Args:
        items (list): Itens do grafo.

    Returns:
        dict: Posição por identificador.
    """
    return {item["id"]: index for index, item in enumerate(items) if item["id"]}


# ---------- posições ----------
class LayeredLayout:
    """Grafo em níveis: cada item fica um nível depois dos pais.

    `across` é a coordenada do item dentro do nível; a profundidade é a outra direção.
    """

    def __init__(self, items, direction, links):
        """Prepara pais, filhos e níveis dos itens que ocupam lugar próprio.

        Args:
            items (list): Itens do grafo.
            direction (str): LR, da esquerda para a direita, ou TB, de cima para baixo.
            links (list): Ligações extras entre itens, como pares de identificadores.
        """
        index = index_of(items)
        self.base = [position for position, item in enumerate(items) if item["img"] and not item["over"]]
        self.parents = {node: [index[parent] for parent in items[node]["parents"]] for node in self.base}
        self.children = {node: [other for other in self.base if node in self.parents[other]] for node in self.base}
        # sem nenhuma ligação, os itens viram uma fileira lado a lado, nunca uma coluna
        connected = links or any(self.parents.values())
        self.horizontal = direction == "LR" and bool(connected)
        boxes = {node: geom(items[node]) for node in self.base}
        self.width = {node: box["h"] if self.horizontal else box["w"] for node, box in boxes.items()}
        self.length = {node: box["w"] if self.horizontal else box["h"] for node, box in boxes.items()}
        self.depth = self.find_depths(len(items))
        self.levels = defaultdict(list)
        for node in self.base:
            self.levels[self.depth[node]].append(node)
        self.last = max(self.levels)
        self.across = {}

    def find_depths(self, rounds):
        """Nível de cada item: um depois do pai mais fundo.

        Args:
            rounds (int): Máximo de passadas.

        Returns:
            dict: Nível por item.
        """
        depth = {}
        for _ in range(rounds + 1):
            for node in self.base:
                depth[node] = max((depth.get(parent, 0) + 1 for parent in self.parents[node]), default=0)
        return depth

    def distance(self, first, second):
        """Distância mínima entre os centros de dois vizinhos.

        Args:
            first (int): Um item.
            second (int): O vizinho.

        Returns:
            float: A distância.
        """
        return (self.width[first] + self.width[second]) / 2 + SIBLING_GAP

    def mean(self, nodes, default):
        """Média das posições, ou o padrão quando não há nenhuma.

        Args:
            nodes (list): Itens.
            default (float): Valor usado quando a lista está vazia.

        Returns:
            float: A média.
        """
        return sum(self.across[node] for node in nodes) / len(nodes) if nodes else default

    def spread(self, level, desired):
        """Aproxima os itens das posições desejadas sem encostar um no outro, mantendo o grupo centrado.

        Args:
            level (list): Itens do nível.
            desired (dict): Posição desejada por item.
        """
        order = sorted(level, key=lambda node: (desired[node], node))
        for node in order:
            self.across[node] = desired[node]
        self.push_apart(order)
        shift = sum(self.across[node] - desired[node] for node in order) / len(order)
        for node in order:
            self.across[node] -= shift
        self.push_apart(order)

    def push_apart(self, order):
        """Empurra cada item até a distância mínima do anterior.

        Args:
            order (list): Itens, na ordem em que aparecem.
        """
        for before, node in zip(order, order[1:]):
            self.across[node] = max(self.across[node], self.across[before] + self.distance(node, before))

    def first_row(self):
        """Posições iniciais do primeiro nível: um ao lado do outro.

        Returns:
            dict: Posição por item.
        """
        desired, edge = {}, 0
        for node in self.levels[0]:
            desired[node] = edge + self.width[node] / 2
            edge += self.width[node] + SIBLING_GAP
        return desired

    def over_children(self, level):
        """Posições desejadas de um nível: no meio dos filhos.

        Args:
            level (list): Itens do nível.

        Returns:
            dict: Posição por item.
        """
        return {node: self.mean(self.children[node], self.across.get(node)) for node in level}

    def arrange(self):
        """Alterna descidas (filhos sob os pais) e subidas (pais sobre os filhos) até assentar."""
        for sweep in range(3):
            self.spread(self.levels[0], self.over_children(self.levels[0]) if sweep else self.first_row())
            for depth in range(1, self.last + 1):
                self.spread(self.levels[depth], {node: self.mean(self.parents[node], 0) for node in self.levels[depth]})
            for depth in range(self.last - 1, -1, -1):
                self.spread(self.levels[depth], self.over_children(self.levels[depth]))
        self.even_out()
        self.straighten()

    def even_out(self):
        """Passo igual entre os centros dos ícones quando o nível todo tem os mesmos pais: rótulo longo não desalinha a fileira."""
        for level in self.levels.values():
            if len(level) < 2 or len({tuple(sorted(self.parents[node])) for node in level}) > 1:
                continue
            step = max(self.width[node] for node in level) + SIBLING_GAP
            center = self.mean(level, 0)
            for index, node in enumerate(sorted(level, key=lambda node: self.across[node])):
                self.across[node] = center + (index - (len(level) - 1) / 2) * step

    def fits(self, node, position):
        """O item cabe nesta posição sem encostar nos vizinhos do nível?

        Args:
            node (int): O item.
            position (float): Posição testada.

        Returns:
            bool: True se cabe.
        """
        return all(abs(position - self.across[other]) >= self.distance(node, other) - 1e-6 for other in self.levels[self.depth[node]] if other != node)

    def straighten(self):
        """Alinha pai e filho de ligação única, para a seta sair reta."""
        for _ in range(3):
            for node in self.base:
                if len(self.parents[node]) != 1 or len(self.children[self.parents[node][0]]) != 1:
                    continue
                parent = self.parents[node][0]
                if abs(self.across[node] - self.across[parent]) < 1:
                    continue
                if self.fits(node, self.across[parent]):
                    self.across[node] = self.across[parent]
                elif self.fits(parent, self.across[node]):
                    self.across[parent] = self.across[node]

    def positions(self, width, height, max_scale):
        """Centro de cada item, na maior escala que cabe em width × height, e essa escala.

        Args:
            width (float): Largura disponível.
            height (float): Altura disponível.
            max_scale (float): Maior escala permitida.

        Returns:
            tuple: Centros e escala.
        """
        thickness = {depth: max(self.length[node] for node in level) for depth, level in self.levels.items()}
        along = {0: 0}
        for depth in range(1, self.last + 1):
            along[depth] = along[depth - 1] + (thickness[depth - 1] / 2 + LEVEL_GAP + thickness[depth] / 2)
        near, far = along[0] - thickness[0] / 2, along[self.last] + thickness[self.last] / 2
        low = min(self.across[node] - self.width[node] / 2 for node in self.base)
        high = max(self.across[node] + self.width[node] / 2 for node in self.base)
        extent = (far - near, high - low) if self.horizontal else (high - low, far - near)
        scale = min(max_scale, width / extent[0], height / extent[1])
        output = {}
        for node in self.base:
            forward, sideways = (along[self.depth[node]] - (near + far) / 2) * scale, (self.across[node] - (low + high) / 2) * scale
            output[node] = (forward, sideways) if self.horizontal else (sideways, forward)
        return output, scale


def layout(items, direction, width=1720, height=900, max_scale=1.5, links=()):
    """Posiciona os itens de um grafo. Devolve ({índice: (x, y)}, escala).

    Args:
        items (list): Itens do grafo.
        direction (str): LR, da esquerda para a direita, ou TB, de cima para baixo.
        width (float): Largura disponível.
        height (float): Altura disponível.
        max_scale (float): Maior escala permitida.
        links (list): Ligações extras entre itens, como pares de identificadores.

    Returns:
        tuple: Posições e escala.
    """
    graph = LayeredLayout(items, direction, links)
    graph.arrange()
    return graph.positions(width, height, max_scale)


def place(items, positions, scale):
    """Itens prontos para o desenho, com posição e tamanhos finais. Os sobrepostos seguem o item de baixo.

    Args:
        items (list): Itens do grafo.
        positions (dict): Centro de cada item.
        scale (float): Fator de escala.

    Returns:
        list: Os itens prontos.
    """
    index, placed = index_of(items), []
    for number, item in enumerate(items):
        if not item["img"]:
            x, y, height = 0, 0, 0
        elif item["over"]:
            base_x, base_y = positions[index[item["over"]]]
            x, y, height = base_x + item["dx"] * scale, base_y + item["dy"] * scale, item["h"] * scale
        else:
            (x, y), height = positions[number], item["h"] * scale
        placed.append({
            "img": item["img"], "x": round(x, 1), "y": round(y, 1), "h": round(height, 1), "plate": item["plate"], "bezel": item["bezel"],
            "circular": item["circular"], "label": geometry.wrap_label(item["label"]), "highlight": False, "target": None, **scale_geom(item, scale),
        })
    return placed


def place_full_screen(scene):
    """Grafo em tela cheia: aperta a região até ícones e rótulos caberem na área segura.

    Args:
        scene (dict): Cena do plano.

    Returns:
        list: Os itens prontos.
    """
    placed = []
    for attempt, width in enumerate(FULL_WIDTHS):
        positions, scale = layout(scene["items"], scene["dir"], width, FULL_HEIGHT - 50 * attempt, links=scene["links"])
        placed = place(scene["items"], positions, scale)
        if geometry.fit_shift(placed) is not None:
            break
    return placed


# ---------- setas ----------
def edge_style(pairs, source, target, deviation):
    """Seta reta quando está alinhada ou tem até 2 ramos; cotovelo nos leques maiores.

    Args:
        pairs (list): Ligações, como pares (origem, destino).
        source (int): Item de onde a seta sai.
        target (int): Item aonde ela chega.
        deviation (float): Desalinhamento, em pixels.

    Returns:
        str: straight ou elbow.
    """
    branches = sum(first == source for first, _ in pairs)
    joins = sum(second == target for _, second in pairs)
    return "straight" if deviation < 8 or (branches <= 2 and joins <= 2) else "elbow"


def bus_position(pair, pairs, boxes, horizontal):
    """Onde dobram as setas em cotovelo: as de um mesmo leque dobram juntas e não se cruzam.

    Args:
        pair (tuple): A ligação.
        pairs (list): Ligações, como pares (origem, destino).
        boxes (dict): Retângulo de cada item.
        horizontal (bool): O grafo é da esquerda para a direita.

    Returns:
        float: A posição da dobra.
    """
    source, target = pair
    near, far = (0, 2) if horizontal else (1, 3)
    siblings = [second for first, second in pairs if first == source]
    if len(siblings) > 1:
        return round((boxes[source][far] + min(boxes[node][near] for node in siblings)) / 2, 1)
    joined = max(boxes[first][far] for first, second in pairs if second == target)
    return round((joined + boxes[target][near]) / 2, 1)


def build_edges(items, placed, direction, links, moments):
    """Setas do grafo. `moments` é a ordem de entrada dos itens: a seta se desenha quando o segundo dos dois aparece.

    Args:
        items (list): Itens do grafo.
        placed (list): Itens já posicionados.
        direction (str): LR, da esquerda para a direita, ou TB, de cima para baixo.
        links (list): Ligações extras entre itens, como pares de identificadores.
        moments (dict): Entrada de cada item.

    Returns:
        list: As setas.
    """
    index, horizontal = index_of(items), direction == "LR"
    pairs = [(index[parent], number) for number, item in enumerate(items) for parent in item["parents"]]
    pairs = list(dict.fromkeys(pairs + [(index[first], index[second]) for first, second in links]))
    boxes = {node: rectangle(items[node], placed[node]) for pair in pairs for node in pair}
    axis = "y" if horizontal else "x"
    return [
        {
            "src": source,
            "dst": target,
            "when": source if moments[source] > moments[target] else target,
            "sides": ["right", "left"] if horizontal else ["bottom", "top"],
            "style": edge_style(pairs, source, target, abs(placed[source][axis] - placed[target][axis])),
            "bus": bus_position((source, target), pairs, boxes, horizontal),
        }
        for source, target in pairs
    ]


# ---------- conferências ----------
def check_proportion(items, placed, where):
    """Avisa sobre itens sobrepostos, fora da tela ou com cartões de tamanhos muito diferentes entre irmãos.

    Args:
        items (list): Itens do grafo.
        placed (list): Itens já posicionados.
        where (str): Lugar mencionado no aviso.
    """
    boxes = {number: rectangle(item, placed[number]) for number, item in enumerate(items) if item["img"] and not item["over"]}
    numbers, problems = list(boxes), []
    for position, first in enumerate(numbers):
        for second in numbers[position + 1 :]:
            overlap_x = min(boxes[first][2], boxes[second][2]) - max(boxes[first][0], boxes[second][0])
            overlap_y = min(boxes[first][3], boxes[second][3]) - max(boxes[first][1], boxes[second][1])
            if overlap_x > 4 and overlap_y > 4:
                problems.append(f"{items[first]['img']} x {items[second]['img']} sobrepostos ({overlap_x:.0f}x{overlap_y:.0f}px)")
    half_width, half_height = geometry.FRAME_HALF
    siblings = defaultdict(list)
    for number, (left, top, right, bottom) in boxes.items():
        if left < -half_width or right > half_width or top < -half_height or bottom > half_height:
            problems.append(f"{items[number]['img']} fora da tela")
        if placed[number].get("ph"):
            siblings[tuple(items[number]["parents"])].append((placed[number]["ph"], items[number]["img"]))
    for plates in siblings.values():
        if max(plates)[0] > MAX_SIBLING_RATIO * min(plates)[0]:
            problems.append("irmãos com placas desproporcionais: " + ", ".join(f"{name}={height:.0f}" for height, name in plates))
    if problems:
        state.warn(where, "; ".join(problems))


def check_arrows(placed, edges, where):
    """Avisa sobre seta que corta rótulo ou ícone, e sobre rótulos sobrepostos.

    Args:
        placed (list): Itens já posicionados.
        edges (list): Setas entre os itens.
        where (str): Lugar mencionado no aviso.
    """
    problems = geometry.problems(placed, edges)
    if problems:
        state.warn(where, "; ".join(problems))


def shift_into_frame(placed, edges, where):
    """Desloca o grafo inteiro o mínimo para sair da borda e da zona do avatar.

    Args:
        placed (list): Itens já posicionados.
        edges (list): Setas entre os itens.
        where (str): Lugar mencionado no aviso.
    """
    problems = geometry.frame_problems(placed)
    if not problems:
        return
    shift = geometry.fit_shift(placed)
    if shift is None:
        state.warn(where, "; ".join(problems))
        return
    for item in placed:
        item["x"], item["y"] = round(item["x"] + shift[0], 1), round(item["y"] + shift[1], 1)
    for edge in edges:
        edge["bus"] = round(edge["bus"] + (shift[1] if edge["sides"][0] == "bottom" else shift[0]), 1)
