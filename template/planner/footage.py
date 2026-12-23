"""Regras do B-roll: onde cada clipe pode rodar, e se sobra trecho só com o fundo e a fala."""

from collections import defaultdict
from dataclasses import dataclass, field

from planner.speech import DURATION
from planner.state import EXIT_TIME, MENU_DURATION, settings, state, strict

# Velocidade permitida de um clipe
MIN_SPEED, MAX_SPEED = 1.0, 2.0
# Clipe mais curto que isto parece um pisca-pisca
MIN_CLIP = 3.0
# Vão menor que isto entre dois clipes não comporta uma animação
MIN_GAP = 4.0
# Trecho sem clipe nem animação a partir do qual vale avisar
MAX_EMPTY = 2.0
# Quanto dura a cartela de uma Section antes de um clipe poder entrar
CARD_DURATION = 3.0


@dataclass
class Window:
    """Janela de uma cena no vídeo, sem o tempo de saída."""

    start: float
    end: float
    kind: str
    has_card: bool = False  # abre com a cartela de Section


@dataclass
class Footage:
    """Clipes do vídeo, por cena, já com o início e o fim na linha do tempo."""

    windows: dict
    by_scene: dict = field(default_factory=lambda: defaultdict(list))

    @property
    def clips(self):
        """Todos os clipes, em ordem de entrada.

        Returns:
            list: Os clipes.
        """
        return sorted((clip for clips in self.by_scene.values() for clip in clips), key=lambda clip: clip["t_start"])

    def seconds(self, scene_id=None):
        """Tempo de tela dos clipes de uma cena, ou de todas.

        Args:
            scene_id (Optional[str]): Cena; None soma todas.

        Returns:
            float: Segundos.
        """
        return sum(clip["t_end"] - clip["t_start"] for clip in (self.by_scene.get(scene_id, []) if scene_id else self.clips))


def require(condition, message):
    """Interrompe o plano quando um clipe quebra uma regra.

    Args:
        condition (bool): Condição que precisa ser verdadeira.
        message (str): Texto mostrado ao usuário.
    """
    if not condition:
        raise SystemExit(f"BROLL: {message}")


def scene_windows(scenes, starts):
    """Janela de cada cena.

    Args:
        scenes (list): Cenas do plano.
        starts (dict): Entrada de cada cena, em segundos.

    Returns:
        dict: Janela por cena.
    """
    return {
        scene["id"]: Window(start, end - EXIT_TIME, scene["kind"], any(piece["kind"] == "section" for piece in scene.get("pieces") or []))
        for scene, start, end in zip(scenes, starts, [*starts[1:], DURATION])
    }


def register_clip_windows():
    """Anota onde há clipe, para as cenas esconderem as peças ali."""
    for scene_id, _, clip_in, clip_out, speed, start in settings.broll:
        state.clip_windows.setdefault(scene_id, []).append((start, start + (clip_out - clip_in) / speed))


def allowed_window(scene_id, start, end, windows):
    """Trecho em que o clipe pode rodar, conforme o tipo do vídeo. Recusa a cena que não aceita clipe.

    Args:
        scene_id (str): Identificador da cena.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.
        windows (dict): Janela de cada cena.

    Returns:
        tuple: Início e fim.
    """
    window = windows.get(scene_id)
    if settings.webdoc and scene_id in state.pause_windows:
        pauses = state.pause_windows[scene_id]
        require(any(first - 0.03 <= start and end <= last + 0.03 for first, last in pauses), f"clipe {start:.1f}s de '{scene_id}' fora das pausas da lista {pauses} (a lista só some dentro de ShortList(..., pauses=[...]))")
        return min(first for first, _ in pauses), window.end
    if settings.webdoc:
        require(window and window.kind in ("broll", "empty"), f"'{scene_id}' nao e uma janela BrollWindow(...)/Empty(...) (no webdoc com B-roll o vídeo só roda em B/V ou nas pausas de uma ShortList; animação e vídeo não disputam a tela)")
        return window.start, window.end
    require(window and window.kind in ("item", "section", "empty"), f"'{scene_id}' nao e uma cena de item/Section/Block/V (B-roll não roda em G/Tx; use Block(...) no gancho e V/Section no encerramento)")
    opening = MENU_DURATION if window.kind == "item" else CARD_DURATION if window.has_card else 0.0
    return window.start + opening, window.end


def place_clips(windows):
    """Confere os clipes do plan_data.py e os põe na linha do tempo.

    Args:
        windows (dict): Janela de cada cena.

    Returns:
        Footage: Os clipes posicionados.
    """
    footage, previous_end = Footage(windows), 0.0
    # no webdoc o clipe pode cobrir a saída da cena anterior
    tolerance = 0.35 if settings.webdoc else 0.05
    for scene_id, file, clip_in, clip_out, speed, start in sorted(settings.broll, key=lambda clip: clip[5]):
        end = start + (clip_out - clip_in) / speed
        first, last = allowed_window(scene_id, start, end, windows)
        require(start >= first - tolerance, f"{scene_id} comeca antes da janela, da cartela ou do menu ({first:.1f}s)")
        require(end <= last + tolerance, f"{scene_id} passa do fim do item ({last:.1f}s)")
        require(MIN_SPEED <= speed <= MAX_SPEED, f"{scene_id}: velocidade {speed} (entre {MIN_SPEED} e {MAX_SPEED})")
        require(start >= previous_end - 0.01, f"{scene_id} sobrepoe o clipe anterior")
        same_scene = footage.by_scene[scene_id]
        if same_scene and 0.05 < start - same_scene[-1]["t_end"] < MIN_GAP:
            state.warn(scene_id, f"vão de {start - same_scene[-1]['t_end']:.1f}s entre dois clipes ({same_scene[-1]['t_end']:.1f}→{start:.1f}s): pequeno demais para uma animação; estenda o clipe anterior até {start:.1f}s (ou abra um vão >= {MIN_GAP:.0f} s com animação)")
        if end - start < MIN_CLIP:
            print(f"AVISO B-ROLL: [broll {scene_id}] clipe de {end - start:.1f}s na timeline (< {MIN_CLIP:.0f} s: evite pisca-pisca)")
        same_scene.append({"file": file, "in": clip_in, "out": clip_out, "speed": speed, "t_start": round(start, 2), "t_end": round(end, 2)})
        previous_end = end
    return footage


def check_list(footage):
    """Lista com B-roll: nada só com fundo e fala, e mais vídeo do que animação.

    Args:
        footage (Footage): Clipes posicionados.
    """
    for scene_id, window in footage.windows.items():
        if window.kind in ("item", "section", "empty") and scene_id not in settings.allowed_empties:
            warn_empty_stretches(scene_id, window, footage)
    totals = {
        scene_id: (window.end - window.start - MENU_DURATION, footage.seconds(scene_id) if scene_id in footage.by_scene else 0)
        for scene_id, window in footage.windows.items()
        if window.kind == "item"
    }
    useful = sum(length for length, _ in totals.values())
    ratio = (useful - sum(filled for _, filled in totals.values())) / useful if useful else 0
    heavy = [f"{scene_id} {(length - filled) / length * 100:.0f}%" for scene_id, (length, filled) in totals.items() if length > 0 and (length - filled) / length > 0.5]
    print(f"Animação/vazio nos itens: {ratio * 100:.1f}% (máx. {settings.anim_max * 100:.0f}%)" + (f" · itens > 50%: {', '.join(heavy)}" if heavy else ""))
    if ratio > settings.anim_max and strict():
        raise SystemExit(f"animação+vazio = {ratio * 100:.1f}% do tempo dos itens (> {settings.anim_max * 100:.0f}%): mais B-roll, menos animação (ou STRICT=0)")


def warn_empty_stretches(scene_id, window, footage):
    """Avisa sobre trechos da cena sem clipe nem animação. O menu, a cartela e a propaganda contam como conteúdo.

    Args:
        scene_id (str): Identificador da cena.
        window (Window): Janela da cena.
        footage (Footage): Clipes posicionados.
    """
    pieces = state.piece_life.get(scene_id, [])
    busy = [(clip["t_start"], clip["t_end"]) for clip in footage.by_scene.get(scene_id, [])] + list(pieces)
    if window.kind == "section" and not pieces:
        busy.append((window.start, window.start + CARD_DURATION))
    if state.promo[0] is not None:
        busy.append(state.promo)
    cursor = window.start + (MENU_DURATION if window.kind == "item" else 0.0)
    for start, end in [*sorted(busy), (window.end, window.end)]:
        if start - cursor >= MAX_EMPTY:
            state.warn(scene_id, f"{cursor:.1f}–{start:.1f}s ({start - cursor:.1f}s) só com fundo e fala: falta animação ou B-roll")
        cursor = max(cursor, end)


def print_webdoc_summary(footage):
    """Quanto do webdoc é vídeo, animação, lista, título ou fundo vazio.

    Args:
        footage (Footage): Clipes posicionados.
    """

    def total(*kinds):
        """Duração somada das cenas destes tipos.

        Args:
            *kinds (str): Tipos de cena.

        Returns:
            float: Segundos.
        """
        return sum(window.end - window.start for window in footage.windows.values() if window.kind in kinds)

    video, animation, lists, titles = footage.seconds(), total("graph", "section", "timeline"), total("shortlist"), total("impact")
    parts = [f"{name} {value:.0f}s ({100 * value / DURATION:.0f}%)" for name, value in (("B-roll", video), ("animação", animation), ("listas curtas", lists))]
    empty = max(0, DURATION - video - animation - lists - titles)
    print(f"Webdoc com B-roll: {' · '.join(parts)} · títulos {titles:.0f}s · só preenchimento (completar à mão) {empty:.0f}s")


def build_footage(windows):
    """Clipes conferidos e posicionados, com os avisos do tipo de vídeo.

    Args:
        windows (dict): Janela de cada cena.

    Returns:
        Footage: Os clipes posicionados.
    """
    footage = place_clips(windows)
    if settings.webdoc:
        print_webdoc_summary(footage)
    elif settings.broll:
        check_list(footage)
    for scene_id, clips in footage.by_scene.items():
        if len(clips) > settings.max_clips_per_item:
            print(f"AVISO B-ROLL: [broll {scene_id}] {len(clips)} clipes no mesmo item (o padrao e 1-2; 3 so em caso raro)")
    if settings.broll:
        print(f"B-roll: {len(footage.clips)} clipes em {len(footage.by_scene)} itens, {footage.seconds():.1f}s ({100 * footage.seconds() / DURATION:.1f}% do video)")
    return footage
