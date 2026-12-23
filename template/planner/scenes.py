"""Uma função por tipo de cena. Cada uma recebe a cena do plan_data.py e a janela dela, e devolve (cena para o desenho, eventos).

Evento é (nome, segundo); o nome é o id da cena mais um sufixo: in (entrada), b1, b2… (peças), g0_, g1_… (itens de grafo),
i0, i1… (itens da lista curta), p0a e p0b (pausa da lista), va0… (saída das peças antes de um clipe).
"""

import re

import geometry

from planner.images import aspect, ensure_icon, needs_plate, resolve_icon, rounded_aspect
from planner.layout import build_edges, check_arrows, check_proportion, index_of, layout, place, place_full_screen, resolve_image, shift_into_frame
from planner.speech import Anchor, resolve_at
from planner.state import EXIT_TIME, LABEL_DELAY, MENU_DURATION, MIN_DWELL, MIN_INTERVAL, settings, state

# Uma peça precisa deste tempo na tela antes do próximo clipe ou da próxima peça da mesma região
MIN_PIECE_TIME = 2.5
# Região reservada ao grafo dentro de uma cena composta, antes da ampliação
PIECE_REGION = (1700, 800)
# Abaixo desta ampliação o grafo fica pequeno demais na tela
MIN_GRAPH_ZOOM = 1.2
# Largura e altura máximas de um item de grafo; os rounds usam itens maiores
MAX_ITEM, MAX_ITEM_ROUNDS = (720, 520), (940, 680)
# Lista curta: segundos entre dois cartões, e quanto o último fica na tela
LIST_INTERVAL, LIST_DWELL = 1.2, 1.6


# ---------- tempos ----------
def keep_dwell(times, floor, end, gap):
    """Antecipa as últimas entradas para que nada só pisque na tela, sem passar de `floor` nem mudar a ordem.

    Args:
        times (list): Entradas, em segundos.
        floor (float): Limite mais cedo.
        end (float): Fim, em segundos.
        gap (float): Tempo mínimo entre entradas.

    Returns:
        list: As entradas ajustadas.
    """
    moved, ceiling = {}, end - MIN_DWELL
    for moment in sorted(set(times), reverse=True):
        moved[moment] = min(moment, ceiling)
        ceiling = moved[moment] - gap
    previous = floor
    for moment in sorted(moved):
        previous = moved[moment] = max(moved[moment], previous)
    return [round(moved[moment], 2) for moment in times]


def name_beats(start, times):
    """Instante -> nome do evento: a entrada da cena é "in", as demais b1, b2…

    Args:
        start (float): Início, em segundos.
        times (list): Entradas, em segundos.

    Returns:
        dict: Nome por instante.
    """
    names = {start: "in"}
    for moment in times:
        names.setdefault(moment, f"b{len(names)}")
    return names


def beat_events(scene_id, names):
    """Eventos das entradas, em ordem de tempo.

    Args:
        scene_id (str): Identificador da cena.
        names (dict): Nome por instante.

    Returns:
        list: Os eventos.
    """
    return [(f"{scene_id}-{names[moment]}", moment) for moment in sorted(names)]


def clips_of(scene_id):
    """Janelas de clipe da cena.

    Args:
        scene_id (str): Identificador da cena.

    Returns:
        list: As janelas.
    """
    return state.clip_windows.get(scene_id, [])


def hidden_by(clip, moment):
    """Este clipe esconde as peças neste instante?

    Args:
        clip (tuple): Janela do clipe.
        moment (float): Instante, em segundos.

    Returns:
        bool: True se esconde.
    """
    return clip[0] - settings.clip_lead - 0.05 <= moment < clip[1] + settings.clip_margin


def hidden_at(scene_id, moment, scene_end):
    """Instante em que uma peça que entrou em `moment` some: no próximo clipe ou no fim da cena.

    Args:
        scene_id (str): Identificador da cena.
        moment (float): Instante, em segundos.
        scene_end (float): Fim da cena, em segundos.

    Returns:
        float: O instante.
    """
    return min([start - settings.clip_lead for start, _ in clips_of(scene_id) if start - settings.clip_lead > moment] + [scene_end])


def plain_text(line):
    """Linha de título sem as marcas de cor.

    Args:
        line (str): Linha do título.

    Returns:
        str: O texto.
    """
    return re.sub(r"\*([a-z]:)?", "", line)


# ---------- grafo em tela cheia ----------
def graph_times(scene, start, end):
    """Entrada de cada item: na palavra dele e nunca colado no anterior.

    Args:
        scene (dict): Cena do plano.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.

    Returns:
        list: As entradas.
    """
    current, times = start, []
    for item in scene["items"]:
        moment = current
        if item["at"] is not None:
            moment = max(resolve_at(item["at"], current, end, scene["id"]), current)
            if times and not item["over"]:
                moment = max(moment, times[-1] + settings.item_gap)
        times.append(moment)
        current = moment
    times = keep_dwell(times, start, end - EXIT_TIME, max(MIN_INTERVAL, settings.item_gap))
    beats = sorted(set(times))
    shortest = min((after - before for before, after in zip(beats, beats[1:])), default=settings.item_gap)
    if shortest < settings.item_gap - 0.06:
        state.warn(scene["id"], f"ritmo rápido demais: itens a {shortest:.1f}s um do outro (mínimo {settings.item_gap}s): a cena ({end - start:.1f}s) é curta para {len(beats)} entradas — tire itens, junte-os ou ancore-os em palavras mais espaçadas")
    return times


def build_graph(scene, start, end):
    """Grafo em tela cheia.

    Args:
        scene (dict): Cena do plano.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.

    Returns:
        tuple: Cena e eventos.
    """
    items, scene_id = scene["items"], scene["id"]
    for item in items:
        resolve_image(item)
    times = graph_times(scene, start, end)
    names, index = name_beats(start, times), index_of(items)
    placed = place_full_screen(scene)
    for item, drawn, moment in zip(items, placed, times):
        drawn.update(beat=names[moment], highlight=item["highlight"], target=index[item["target"]] if item["target"] else None)
    check_proportion(items, placed, scene_id)
    edges = build_edges(items, placed, scene["dir"], scene["links"], times)
    shift_into_frame(placed, edges, scene_id)
    check_arrows(placed, edges, scene_id)
    state.life[scene_id] = [(round(min(times), 2), round(end - EXIT_TIME, 2))]
    return {"kind": "graph", "id": scene_id, "items": placed, "edges": edges}, beat_events(scene_id, names)


# ---------- cenas compostas ----------
class CompositeScene:
    """Item da lista, cartela ou bloco: várias peças, cada uma na sua região, em volta dos clipes."""

    def __init__(self, scene, start, end):
        """Janela da cena; no item com menu, as peças só entram depois dele.

        Args:
            scene (dict): Cena do plano.
            start (float): Início, em segundos.
            end (float): Fim, em segundos.
        """
        self.scene, self.id = scene, scene["id"]
        self.start, self.end, self.leave = start, end, end - EXIT_TIME
        self.floor = start + (MENU_DURATION if scene.get("menu") else 0)
        self.pieces, self.times, self.names = scene["pieces"], [], {}
        self.graph_events = []

    def build(self):
        """Monta a cena.

        Returns:
            tuple: Cena e eventos.
        """
        self.find_times()
        self.drop_short_pieces()
        drawn = [{"slot": piece["slot"], "kind": piece["kind"], "props": self.props_of(piece, moment), "beat": self.names[moment]} for piece, moment in zip(self.pieces, self.times)]
        state.piece_life[self.id] = [(moment, hidden_at(self.id, moment, self.leave)) for piece, moment in zip(self.pieces, self.times) if piece["kind"] != "title"]
        output = {"kind": self.scene["kind"], "id": self.id, "pieces": drawn, "nva": len(clips_of(self.id))}
        if self.scene["kind"] == "item":
            output.update(self.item_header())
        # as peças somem um pouco antes de cada clipe, para nada vazar sobre o vídeo
        clip_events = [(f"{self.id}-va{number}", round(clip_start - settings.clip_lead, 2)) for number, (clip_start, _) in enumerate(clips_of(self.id))]
        return output, sorted(beat_events(self.id, self.names) + self.graph_events + clip_events, key=lambda event: event[1])

    def item_header(self):
        """Menu e cartela do item da lista.

        Returns:
            dict: Dados do menu e da cartela.
        """
        number, logo = self.scene["idx"], self.scene.get("logo")
        name, _, color = settings.menu[number - 1]
        return {
            "idx": number, "total": len(settings.menu), "name": name, "color": color, "menu": {"src": number - 2, "dst": number - 1} if self.scene.get("menu") else None,
            "sub": self.scene.get("sub", ""), "hud": bool(settings.hud_item), "logo": logo, "logo_plate": bool(logo and needs_plate(logo)), "logo_asp": rounded_aspect(logo),
        }

    # ----- tempos das peças -----
    def find_times(self):
        """Entrada de cada peça: na palavra dela, depois do menu e fora dos clipes."""
        current, search, times = max(self.start, self.floor), self.start, []
        for piece in self.pieces:
            moment = current
            if piece["at"] is not None:
                search = resolve_at(piece["at"], search, self.end, self.id)
                moment = max(search, current)
            times.append(moment)
            current = moment
        self.times = keep_dwell(times, max(self.start, self.floor), self.leave, MIN_INTERVAL)
        for number, piece in enumerate(self.pieces):
            self.leave_clips(number, piece)
        self.names = name_beats(self.start, self.times)

    def leave_clips(self, number, piece):
        """Empurra para depois do clipe a peça que entraria durante ele.

        Args:
            number (int): Posição da peça.
            piece (dict): Peça da animação.
        """
        moment = self.times[number]
        for clip_start, clip_end in clips_of(self.id):
            if hidden_by((clip_start, clip_end), moment):
                state.footage_warnings.append(f"[{self.id}] peça {piece['kind']} em {moment:.1f}s cai dentro do clipe {clip_start:.1f}-{clip_end:.1f}: movida para {clip_end:.1f}s")
                self.times[number] = round(clip_end + settings.clip_margin, 2)

    def drop_short_pieces(self):
        """Descarta a peça que mal apareceria antes do próximo clipe ou da próxima peça da mesma região."""
        kept = []
        for number, (piece, moment) in enumerate(zip(self.pieces, self.times)):
            limits = [clip_start - settings.clip_lead - 0.1 for clip_start, _ in clips_of(self.id) if clip_start > moment + 0.05]
            if piece["slot"] == "dir":
                limits += [later for other, later in zip(self.pieces[number + 1 :], self.times[number + 1 :]) if other["slot"] == "dir" and later > moment + 0.05][:1]
            free = min([self.leave, *limits]) - moment
            if free < MIN_PIECE_TIME and piece["kind"] != "title":
                state.footage_warnings.append(f"[{self.id}] peça {piece['kind']} em {moment:.1f}s DESCARTADA: só {max(free, 0):.1f}s livres antes do próximo clipe/peça")
            else:
                kept.append((piece, moment))
        self.pieces, self.times = [piece for piece, _ in kept], [moment for _, moment in kept]

    # ----- conteúdo das peças -----
    def props_of(self, piece, moment):
        """Dados finais da peça: medidas das imagens, ícones prontos e, nos grafos e títulos, os cálculos próprios.

        Args:
            piece (dict): Peça da animação.
            moment (float): Instante, em segundos.

        Returns:
            dict: Os dados prontos.
        """
        prepare = {"logo": self.logo_props, "freelogo": self.free_logo_props, "facts": self.facts_props, "section": self.section_props, "graph": self.graph_props, "title": self.title_props}.get(piece["kind"])
        props = dict(piece["props"])
        return prepare(props, moment) if prepare else props

    def logo_props(self, props, _moment):
        """Logo com nome: só falta a proporção.

        Args:
            props (dict): Dados da peça.
            _moment (float): Instante de entrada; não é usado.

        Returns:
            dict: Os dados prontos.
        """
        return {**props, "asp": rounded_aspect(props.get("logo"))}

    def free_logo_props(self, props, _moment):
        """Logo solta: decide se precisa de cartão.

        Args:
            props (dict): Dados da peça.
            _moment (float): Instante de entrada; não é usado.

        Returns:
            dict: Os dados prontos.
        """
        forced = props.get("plate_forced")
        return {**props, "asp": rounded_aspect(props["logo"]), "plate": needs_plate(props["logo"]) if forced is None else bool(forced)}

    def facts_props(self, props, _moment):
        """Fatos: ícones prontos.

        Args:
            props (dict): Dados da peça.
            _moment (float): Instante de entrada; não é usado.

        Returns:
            dict: Os dados prontos.
        """
        lines = [{"icon": resolve_icon(line["icon"]), "text": line["text"], **({"color": line["color"]} if line.get("color") else {})} for line in props["lines"]]
        return {**props, "lines": lines}

    def section_props(self, props, _moment):
        """Cartela: avisa sobre logo que não é quadrada, porque todas saem do mesmo tamanho.

        Args:
            props (dict): Dados da peça.
            _moment (float): Instante de entrada; não é usado.

        Returns:
            dict: Os dados prontos.
        """
        for logo in props["logos"]:
            if not 0.77 <= aspect(logo) <= 1.3:
                state.warn(self.id, f"logo '{logo}' da Section não é quadrado ({aspect(logo):.2f}:1): use a versão quadrada/ícone (ex.: logo_win11_icone em vez de logo_microsoft)")
        return props

    def title_props(self, props, moment):
        """Título: tamanho da letra, e duração que termina antes da próxima entrada, porque ele cobre o palco.

        Args:
            props (dict): Dados da peça.
            moment (float): Instante, em segundos.

        Returns:
            dict: Os dados prontos.
        """
        lines = [plain_text(line) for line in props["lines"]]
        typing = 0.7 + sum(max(0.07, len(word) * 0.028) + 0.04 for line in lines for word in line.split())
        upcoming = [later for later in self.times if later > moment + 0.05] + [self.leave]
        for piece in self.pieces:
            if piece["kind"] == "graph":
                anchors = [Anchor(item["at"][1], item["at"][0]) for item in piece["props"]["items"] if isinstance(item.get("at"), tuple)]
                upcoming += [anchor for anchor in anchors if anchor > moment + 0.05]
        slack = min(upcoming) - moment - typing - 0.8
        duration = round(max(0.6, min(props["dur"], slack)), 2)
        if slack < 0.6:
            state.warn(self.id, f"título curto demais antes do próximo beat (folga {slack:.1f}s): mova o título ou o beat seguinte")
        state.titles.append((moment, duration + typing))
        return {**props, "dur": duration, "size": int(max(56, min(84, 1500 / ((max(map(len, lines)) + 2) * 0.61))))}

    # ----- grafo como peça -----
    def graph_props(self, props, moment):
        """Grafo dentro da cena: layout, tempos dos itens e ampliação.

        Args:
            props (dict): Dados da peça.
            moment (float): Instante, em segundos.

        Returns:
            dict: Os dados prontos.
        """
        items = props["items"]
        for item in items:
            resolve_image(item)
        placed = place(items, *layout(items, props["dir"], *PIECE_REGION, max_scale=1.0, links=props["links"]))
        check_proportion(items, placed, "peça-grafo")
        edges = build_edges(items, placed, props["dir"], props["links"], range(len(items)))
        check_arrows(placed, edges, f"{self.id}/graph")
        events = self.graph_item_events(items, moment)
        self.check_graph_completes(moment)
        zoom, shift_x, shift_y = self.enlarge(placed)
        if len(placed) >= 2 and all(str(item["img"]).startswith("ic-") for item in placed) and not settings.webdoc:
            state.tips.append(f"[{self.id}] grafo só com ícones genéricos: se a fala cita produtos/empresas/pessoas, use as logos/fotos reais")
        return {"items": placed, "edges": edges, "events": events, "zoom": zoom, "dx": shift_x, "dy": shift_y}

    def graph_item_events(self, items, moment):
        """Evento de entrada de cada item do grafo; None para quem entra junto do anterior.

        Args:
            items (list): Itens do grafo.
            moment (float): Instante, em segundos.

        Returns:
            list: Evento de cada item, ou None.
        """
        events, current = [], moment
        for number, item in enumerate(items):
            if item.get("at") is None:
                events.append(None)
                continue
            gap = settings.item_gap if number and not item.get("over") else 0.05
            entry = max(resolve_at(item["at"], current, self.end, self.id), current + gap)
            for clip in clips_of(self.id):
                if hidden_by(clip, entry):
                    state.warn(self.id, f"item de grafo em {entry:.1f}s cai dentro do clipe {clip[0]:.1f}-{clip[1]:.1f}: ajuste a janela do clipe/âncora (com STRICT=0 o item é empurrado para depois do clipe, fora de sincronia)")
                    entry = round(clip[1] + settings.clip_margin, 2)
            current = entry
            name = f"{self.id}-g{len(self.graph_events)}_{self.id}"
            self.graph_events.append((name, entry))
            events.append(name)
        return events

    def check_graph_completes(self, moment):
        """Avisa quando o último item entra e o grafo some logo em seguida.

        Args:
            moment (float): Instante, em segundos.
        """
        last = max([entry for _, entry in self.graph_events] + [moment])
        hides = hidden_at(self.id, moment, self.leave)
        needed = 2.5 if hides < self.leave else 1.5
        if hides - last < needed:
            state.warn(self.id, f"grafo de {moment:.1f}s não completa: último item em {last:.1f}s e some em {hides:.1f}s (< {needed} s completo); antecipe os itens, encurte o grafo ou mova o clipe (animação 'só de um lado' é proibida)")

    def enlarge(self, placed):
        """Amplia o grafo até onde cabe e o centraliza pelo que aparece. Devolve (ampliação, deslocamento x, deslocamento y).

        Args:
            placed (list): Itens já posicionados.

        Returns:
            tuple: Ampliação e deslocamentos.
        """
        left, top, right, bottom = geometry.visible_bbox(placed)
        # 2 px de folga e arredondamento para baixo: a ampliação nunca estoura a margem
        safe_width, safe_height = (2 * (half - geometry.SAFE - 2) for half in geometry.FRAME_HALF)
        zoom = int(min(settings.graph_scale, safe_width / max(right - left, 1), safe_height / max(bottom - top, 1)) * 100) / 100
        shift_x, shift_y = round(-(left + right) / 2 * zoom, 1), round(-(top + bottom) / 2 * zoom, 1)
        problems = geometry.frame_problems(placed, zoom, shift_x, shift_y)
        if problems:
            extra = geometry.fit_shift(placed, zoom, shift_x, shift_y)
            if extra:
                shift_x, shift_y = round(shift_x + extra[0], 1), round(shift_y + extra[1], 1)
            else:
                state.warn(self.id, "; ".join(problems))
        self.check_item_sizes(placed, zoom)
        return zoom, shift_x, shift_y

    def check_item_sizes(self, placed, zoom):
        """Avisa sobre item gigante e sobre grafo pequeno demais.

        Args:
            placed (list): Itens já posicionados.
            zoom (float): Ampliação.
        """
        max_width, max_height = MAX_ITEM_ROUNDS if settings.rounds else MAX_ITEM
        for number, item in enumerate(placed, 1):
            width = max(item.get("pw") or 0, item.get("iw") or 0, item["h"]) * zoom
            height = max(item.get("ph") or 0, item["h"]) * zoom
            if width > max_width or height > max_height:
                state.warn(self.id, f"item {number} do grafo ({item['img']}) fica gigante ({width:.0f}x{height:.0f}px): diminua `h` ou use logo mais compacto")
        if zoom < MIN_GRAPH_ZOOM:
            state.warn(self.id, f"grafo só cabe ampliado {zoom}x (< {MIN_GRAPH_ZOOM}x: pequeno demais, o usuário dá zoom à mão): menos itens/ramos")


def build_composite(scene, start, end):
    """Item da lista, cartela ou bloco.

    Args:
        scene (dict): Cena do plano.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.

    Returns:
        tuple: Cena e eventos.
    """
    output, events = CompositeScene(scene, start, end).build()
    life = [(round(entry, 2), round(leave, 2)) for entry, leave in state.piece_life[scene["id"]]]
    if scene.get("menu"):
        life.append((round(start, 2), round(start + MENU_DURATION, 2)))
    if scene["kind"] == "section" and not life:
        life = [(round(start, 2), round(end - EXIT_TIME, 2))]
    state.life[scene["id"]] = life
    return output, events


# ---------- cenas simples ----------
def fill_life(scene, start, end):
    """Anota que a cena tem algo na tela do começo ao fim.

    Args:
        scene (dict): Cena do plano.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.
    """
    state.life[scene["id"]] = [(round(start, 2), round(end - EXIT_TIME, 2))]


def build_impact(scene, start, end):
    """Título de impacto em tela cheia, com a letra do tamanho que a maior linha permite.

    Args:
        scene (dict): Cena do plano.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.

    Returns:
        tuple: Cena e eventos.
    """
    fill_life(scene, start, end)
    longest = max(len(plain_text(line)) for line in scene["lines"])
    style = scene.get("style") or settings.title_style
    size = max(70, min(140, 1600 / (longest * 0.72))) if style == "report" else max(54, min(96, 1500 / ((longest + 2) * 0.61)))
    output = {"kind": "impact", "id": scene["id"], "lines": scene["lines"], "size": int(size), "tag": scene.get("tag", "atenção"), "style": style}
    return output, [(f"{scene['id']}-in", start)]


def build_timeline(scene, start, end):
    """Linha do tempo com marcos ancorados na fala.

    Args:
        scene (dict): Cena do plano.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.

    Returns:
        tuple: Cena e eventos.
    """
    fill_life(scene, start, end)
    current, times = start, []
    for _, at in scene["milestones"]:
        current = current if at is None else resolve_at(at, current, end, scene["id"])
        times.append(current)
    times = keep_dwell(times, start, end - EXIT_TIME, MIN_INTERVAL)
    names = name_beats(start, times)
    milestones = [{"beat": names[moment], "i": index} for (index, _), moment in zip(scene["milestones"], times)]
    piece = {"slot": "center", "kind": "timeline", "props": {"items": [dict(item) for item in scene["items"]], "milestones": milestones}, "beat": "in"}
    return {"kind": "timeline", "id": scene["id"], "pieces": [piece]}, beat_events(scene["id"], names)


def build_broll(scene, start, end):
    """Janela de vídeo: no máximo um rótulo leve, que espera a animação anterior sair.

    Args:
        scene (dict): Cena do plano.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.

    Returns:
        tuple: Cena e eventos.
    """
    state.life[scene["id"]] = []
    state.quiet_scenes.add(scene["id"])
    duration = min(float(scene["dur_label"]), end - EXIT_TIME - start - LABEL_DELAY - 1.0)
    has_label = bool(scene.get("label") or scene.get("data") or scene.get("logo"))
    visible = has_label and duration >= 1.5
    if visible:
        state.overlay_light.append([round(start + LABEL_DELAY, 2), round(start + LABEL_DELAY + duration, 2)])
        if scene.get("data"):
            ensure_icon("calendar", None)
    elif has_label:
        print(f"AVISO B-ROLL: [{scene['id']}] janela curta demais para o rótulo ({end - start:.1f}s): rótulo omitido")
    label, data, logo = (scene.get(key) if visible else None for key in ("label", "data", "logo"))
    output = {
        "kind": "broll", "id": scene["id"], "label": label, "data": data, "dur": round(duration, 2) if visible else 0, "delay": LABEL_DELAY,
        "logo": logo, "logo_asp": rounded_aspect(logo), "logo_plate": bool(logo and needs_plate(logo)),
    }
    return output, [(f"{scene['id']}-in", start)]


# ---------- lista curta ----------
def build_shortlist(scene, start, end):
    """Lista curta: cartões que entram um a um, com pausas para B-roll.

    Args:
        scene (dict): Cena do plano.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.

    Returns:
        tuple: Cena e eventos.
    """
    fill_life(scene, start, end)
    scene_id = scene["id"]
    entries = shortlist_times(scene, start, end)
    pauses = [shortlist_pause(scene, number, start, end, entries) for number in range(len(scene["pauses"]))]
    items = [{"icon": resolve_icon(icon), "label": label, "num": number} for number, (icon, label, _) in enumerate(scene["items"], 1)]
    events = [(f"{scene_id}-in", start)] + [(f"{scene_id}-i{number}", moment) for number, moment in enumerate(entries)]
    for number, (leave, back) in enumerate(pauses):
        events += [(f"{scene_id}-p{number}a", leave), (f"{scene_id}-p{number}b", back)]
    output = {"kind": "shortlist", "id": scene_id, "title": scene["title"], "color": scene["color"], "total": len(items), "items": items, "pauses": [list(pause) for pause in pauses]}
    return output, sorted(events, key=lambda event: event[1])


def shortlist_times(scene, start, end):
    """Entrada de cada cartão, com espaço entre eles e tempo para ler o último.

    Args:
        scene (dict): Cena do plano.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.

    Returns:
        list: As entradas.
    """
    current, search, entries = start + 0.9, start, []
    for number, (icon, _, at) in enumerate(scene["items"]):
        if not icon.startswith("ic:"):
            raise SystemExit(f"ShortList '{scene['id']}': icone '{icon}' deve ser 'ic:nome'")
        moment = current if at is None else resolve_at(at, search, end, f"{scene['id']} (item {number + 1})")
        search = round(max(moment, current), 2)
        entries.append(search)
        current = search + LIST_INTERVAL
    dwell = end - EXIT_TIME - entries[-1]
    if dwell < LIST_DWELL:
        raise SystemExit(f"{scene['id']}: o ultimo item da lista entra a {dwell:.1f}s do fim da cena (< {LIST_DWELL} s): estenda a cena ou antecipe o item")
    return entries


def shortlist_pause(scene, number, start, end, entries):
    """Uma pausa da lista: (some, volta). O vídeo só vale dentro dela, com a folga do fade.

    Args:
        scene (dict): Cena do plano.
        number (int): Posição da pausa.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.
        entries (list): Entrada de cada cartão.

    Returns:
        tuple: Quando some e quando volta.
    """
    scene_id = scene["id"]
    search = state.pause_windows[scene_id][-1][1] + 0.05 if state.pause_windows.get(scene_id) else start
    leave, back = (float(at) if isinstance(at, (int, float)) else resolve_at(at, search, end, f"{scene_id} (pausa {number})") for at in scene["pauses"][number])
    if back - leave < 4.0:
        raise SystemExit(f"{scene_id}: pausa {number} de {back - leave:.1f}s (< 4 s: não vale um B-roll)")
    if leave < start + 1.0 or back > end - EXIT_TIME - 0.5:
        raise SystemExit(f"{scene_id}: pausa {number} ({leave:.1f}-{back:.1f}s) fora da cena")
    for entry in entries:
        if leave - 0.3 < entry < back + 0.5:
            raise SystemExit(f"{scene_id}: item da lista a {entry:.1f}s cai dentro da pausa {number} ({leave:.1f}-{back:.1f}s) (o próximo item precisa entrar >= 0.5 s depois da volta)")
    state.pause_windows.setdefault(scene_id, []).append([round(leave + 0.35, 2), round(back - 0.05, 2)])
    return round(leave, 2), round(back, 2)


# Função que monta cada tipo de cena
BUILDERS = {
    "graph": build_graph, "item": build_composite, "section": build_composite, "impact": build_impact, "timeline": build_timeline, "broll": build_broll, "shortlist": build_shortlist,
}
