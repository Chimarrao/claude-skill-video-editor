"""Lógica da linha do tempo, sem tocar em disco: blocos de animação, vãos de B-roll e janelas do overlay.

Tipos de bloco: `A` animação, `F` B-roll (footage), `P` print de página, `G` vão curto (só o fundo).
Regra fixa: animação e B-roll nunca aparecem ao mesmo tempo.
"""

from dataclasses import dataclass, field

# Duração máxima de uma janela do overlay, em segundos (janela longa demora e não dá para retomar)
MAX_WINDOW = 14.0
# Bloco de animação menor que isso é descartado
MIN_ANIMATION = 0.5
# Folga entre dois trechos usados da mesma fonte, em segundos
SOURCE_GAP = 1.0
# Começo do nome dos clipes prontos de banco (Shutterstock, Pixabay e parecidos)
STOCK_PREFIX = "banco_"


class NoFreeFootage(Exception):
    """A fonte não tem mais trecho livre do tamanho pedido."""


def is_stock(source):
    """True se a fonte é um clipe pronto de banco.

    Args:
        source (str): ID da fonte, como está no blocks.py.

    Returns:
        bool: True se é.
    """
    return source.startswith(STOCK_PREFIX)


@dataclass
class FootageRules:
    """Regras de B-roll vindas do blocks.py."""

    sources: dict  # letra -> ID do vídeo
    hints: list  # (tempo, letra, segundo da fonte[, velocidade]), em ordem
    speed: float = 2.0
    people_speed: float = 1.5
    people: set = field(default_factory=set)  # letras com gente em cena
    fallback: list = field(default_factory=list)  # ordem das fontes reservas
    fixed: list = field(default_factory=list)  # escolhas do usuário: (início, letra, segundo, velocidade)
    stock_speed: float = 1.5

    def speed_of(self, letter):
        """Velocidade de uma fonte quando a dica não diz outra.

        Args:
            letter (str): Letra da fonte.

        Returns:
            float: A velocidade.
        """
        if letter in self.people:
            return self.people_speed
        return self.stock_speed if is_stock(self.sources.get(letter, "")) else self.speed


def merge_intervals(intervals, end, min_gap):
    """Une os intervalos de animação separados por menos de `min_gap`, limitados a [0, end].

    Args:
        intervals (list): Intervalos de animação, como pares (início, fim).
        end (float): Fim, em segundos.
        min_gap (float): Menor vão que separa dois intervalos, em segundos.

    Returns:
        list: Os intervalos.
    """
    merged = []
    for start, stop in sorted((max(0, a), min(end, b)) for a, b in intervals):
        if merged and start - merged[-1][1] < min_gap:
            merged[-1][1] = max(merged[-1][1], stop)
        else:
            merged.append([start, stop])
    return merged


def subtract_blocks(interval, blocks):
    """Retira de `interval` os trechos ocupados por `blocks` (prints nunca são cobertos por animação).

    Args:
        interval (tuple): Intervalo de animação.
        blocks (list): Blocos do vídeo, com tipo, início e fim.

    Returns:
        list: Os pedaços que sobram.
    """
    pieces = [list(interval)]
    for block in blocks:
        remaining = []
        for start, stop in pieces:
            if block["e"] <= start or block["s"] >= stop:
                remaining.append([start, stop])
                continue
            if start < block["s"]:
                remaining.append([start, block["s"]])
            if stop > block["e"]:
                remaining.append([block["e"], stop])
        pieces = remaining
    return pieces


def animation_blocks(intervals, pages, end, min_gap):
    """Blocos A (animação) + P (prints), em ordem de tempo.

    Args:
        intervals (list): Intervalos de animação, como pares (início, fim).
        pages (list): Blocos dos prints.
        end (float): Fim, em segundos.
        min_gap (float): Menor vão que separa dois intervalos, em segundos.

    Returns:
        list: Os blocos.
    """
    blocks = [
        {"k": "A", "s": round(start, 2), "e": round(stop, 2)}
        for interval in merge_intervals(intervals, end, min_gap)
        for start, stop in subtract_blocks(interval, pages)
        if stop - start > MIN_ANIMATION
    ]
    return sorted(blocks + pages, key=lambda block: block["s"])


def gaps_between(blocks, end):
    """Vãos sem animação entre o início e `end`.

    Args:
        blocks (list): Blocos do vídeo, com tipo, início e fim.
        end (float): Fim, em segundos.

    Returns:
        list: Os vãos.
    """
    gaps, cursor = [], 0.0
    for block in [*blocks, {"s": end, "e": end}]:
        if block["s"] - cursor > 0.05:
            gaps.append([cursor, block["s"]])
        cursor = max(cursor, block["e"])
    return gaps


def split_gaps(gaps, cuts, min_length):
    """Divide os vãos nos pontos de troca de assunto, sem criar pedaço menor que `min_length`.

    Args:
        gaps (list): Vãos sem animação, como pares (início, fim).
        cuts (list): Instantes da troca de assunto.
        min_length (float): Menor duração aceita, em segundos.

    Returns:
        list: Os pedaços.
    """
    pieces = []
    for start, stop in gaps:
        inside = [cut for cut in sorted(cuts) if start + min_length <= cut <= stop - min_length]
        edges = [start, *inside, stop]
        pieces += [[a, b] for a, b in zip(edges, edges[1:])]
    return pieces


def footage_blocks(gaps, min_length, max_length):
    """Transforma vãos em blocos F (divididos se longos) ou G (curtos demais para um clipe).

    Args:
        gaps (list): Vãos sem animação, como pares (início, fim).
        min_length (float): Menor duração aceita, em segundos.
        max_length (float): Maior duração de um clipe, em segundos.

    Returns:
        list: Os blocos.
    """
    blocks = []
    for start, stop in gaps:
        length = stop - start
        if length < min_length - 0.2:
            blocks.append({"k": "G", "s": round(start, 2), "e": round(stop, 2)})
            continue
        # Teto da divisão: nenhum clipe passa de max_length
        count = max(1, -(-int(length * 100) // int(max_length * 100)))
        step = length / count
        blocks += [{"k": "F", "s": round(start + i * step, 2), "e": round(start + (i + 1) * step, 2)} for i in range(count)]
    return blocks


class FootageAllocator:
    """Entrega trechos das fontes sem repetir e sem passar pelos trechos proibidos."""

    def __init__(self, durations, forbidden):
        """`durations`: letra -> segundos da fonte; `forbidden`: letra -> [(início, fim)] que não podem ser usados.

        Args:
            durations (dict): Duração de cada arquivo, em segundos.
            forbidden (dict): Trechos proibidos de cada fonte.
        """
        self.durations = durations
        # Trechos ocupados (proibidos + já usados) por fonte
        self.busy = {letter: [tuple(piece) for piece in forbidden.get(letter, [])] for letter in durations}

    def _next_free(self, letter, start, length):
        """Primeiro início livre a partir de `start`, pulando os trechos ocupados.

        Args:
            letter (str): Letra da fonte de vídeo.
            start (float): Início, em segundos.
            length (float): Duração, em segundos.

        Returns:
            float: O início.
        """
        while True:
            clashes = [piece for piece in self.busy[letter] if start < piece[1] + SOURCE_GAP and start + length > piece[0] - SOURCE_GAP]
            if not clashes:
                return start
            start = max(piece[1] for piece in clashes) + SOURCE_GAP

    def take(self, letter, preferred, length):
        """Reserva `length` segundos da fonte, o mais perto possível depois de `preferred`; recomeça do zero se acabar.

        Args:
            letter (str): Letra da fonte de vídeo.
            preferred (float): Início desejado na fonte, em segundos.
            length (float): Duração, em segundos.

        Returns:
            float: O início do trecho.
        """
        start = self._next_free(letter, preferred, length)
        if start + length > self.durations[letter] - 1:
            start = self._next_free(letter, 0, length)
        if start + length > self.durations[letter] - 0.5:
            raise NoFreeFootage(letter)
        self.busy[letter].append((start, start + length))
        return round(start, 2)


def allocate_clips(blocks, rules, allocator):
    """Escolhe fonte e trecho de cada bloco F. Devolve (clipes, avisos) e anota a escolha no próprio bloco.

    Args:
        blocks (list): Blocos do vídeo, com tipo, início e fim.
        rules (FootageRules): Regras do projeto.
        allocator (FootageAllocator): Controle dos trechos já usados.

    Returns:
        tuple: Clipes e avisos.
    """
    clips, warnings = [], []
    for block in blocks:
        if block["k"] != "F":
            continue
        length = block["e"] - block["s"]
        chosen = next((item for item in rules.fixed if abs(item[0] - block["s"]) < 0.6), None)
        if chosen:
            _, letter, start, speed = chosen
        else:
            # Vale a última dica antes do bloco (ou a primeira, no começo do vídeo)
            past = [hint for hint in rules.hints if hint[0] <= block["s"] + 0.01]
            hint_time, letter, hint_second, *asked = past[-1] if past else rules.hints[0]
            speed = asked[0] if asked else rules.speed_of(letter)
            preferred = hint_second + max(0, block["s"] - hint_time) * speed
            letter, start = _take_with_fallback(allocator, letter, preferred, length * speed, rules.fallback, warnings)
        clip = {"t": block["s"], "dur": round(length, 2), "src": letter, "in": start, "out": round(start + length * speed, 2), "speed": speed}
        if chosen:
            clip["fixo"] = 1
        block.update(src=letter, inn=start)
        clips.append(clip)
    return clips, warnings


def _take_with_fallback(allocator, letter, preferred, length, fallback, warnings):
    """Tenta a fonte indicada e depois as reservas; anota um aviso quando troca.

    Args:
        allocator (FootageAllocator): Controle dos trechos já usados.
        letter (str): Letra da fonte de vídeo.
        preferred (float): Início desejado na fonte, em segundos.
        length (float): Duração, em segundos.
        fallback (list): Fontes de reserva.
        warnings (list): Avisos, alterada no lugar.

    Returns:
        tuple: Fonte usada e início.
    """
    try:
        return letter, allocator.take(letter, preferred, length)
    except NoFreeFootage:
        for other in fallback:
            if other == letter:
                continue
            try:
                start = allocator.take(other, 0, length)
            except NoFreeFootage:
                continue
            warnings.append(f"fonte {letter} sem trecho livre: usei {other}")
            return other, start
        raise


def overlay_windows(blocks, max_window=MAX_WINDOW):
    """Janelas do overlay: cada bloco A ou P vira uma ou mais janelas de no máximo `max_window` segundos.

    Args:
        blocks (list): Blocos do vídeo, com tipo, início e fim.
        max_window (float): Maior janela, em segundos.

    Returns:
        list: As janelas.
    """
    windows = []
    for block in blocks:
        if block["k"] not in "AP":
            continue
        length = block["e"] - block["s"]
        count = max(1, -(-int(round(length * 100)) // int(max_window * 100)))
        step = length / count
        windows += [{"k": block["k"], "s": round(block["s"] + i * step, 3), "e": round(block["s"] + (i + 1) * step, 3)} for i in range(count)]
    return windows


def overlaps(blocks):
    """Pares (B-roll, animação) que aparecem ao mesmo tempo; tem que ser sempre vazio.

    Args:
        blocks (list): Blocos do vídeo, com tipo, início e fim.

    Returns:
        list: Os pares.
    """
    footage = [block for block in blocks if block["k"] == "F"]
    drawn = [block for block in blocks if block["k"] in "AP"]
    return [(f, d) for f in footage for d in drawn if d["s"] < f["e"] - 0.01 and d["e"] > f["s"] + 0.01]


def cut_clip(clip, cut):
    """Ajusta um clipe ao corte da propaganda. O que atravessa o corte vira dois pedaços, um de cada lado, seguindo a mesma fonte.

    Args:
        clip (dict): Clipe do plano.
        cut (PromoCut): Corte da propaganda.

    Returns:
        list: Os pedaços; vazia se o clipe cai todo dentro do trecho removido.
    """
    start, end = clip["t"], clip["t"] + clip["dur"]
    if not cut.exists or end <= cut.stop + 1e-6 or start >= cut.resume - 1e-6:
        return [clip]
    pieces = []
    if start < cut.stop - 1e-6:
        before = cut.stop - start
        pieces.append({**clip, "dur": before, "out": clip["in"] + before * clip["speed"]})
    if end > cut.resume + 1e-6:
        removed = cut.resume - start
        pieces.append({**clip, "in": clip["in"] + removed * clip["speed"], "t": cut.resume, "dur": clip["dur"] - removed})
    return pieces


def crosses_cut(window, cut):
    """True se uma janela da animação atravessa o corte da propaganda (proibido: apareceria partida).

    Args:
        window (dict): Janela da animação.
        cut (PromoCut): Corte da propaganda.

    Returns:
        bool: True se atravessa.
    """
    return cut.exists and window["s"] < cut.resume - 1e-6 and window["e"] > cut.stop + 1e-6
