#!/usr/bin/env python3
"""Gate do plano: confere os arquivos gerados pelo plan.py antes do render, contra os defeitos que o usuário já reprovou.

Uso, dentro de animacao/, depois do plan.py:  python gate_plan.py [--gap 0.9] [--allow-empty id1,id2]

 P1 ritmo           itens de um grafo com espaço entre si; poucas entradas no gancho
 P2 setas           ligação simples é reta e alinhada; nenhuma seta corta rótulo ou ícone
 P3 enumeração      itens sem ligações ficam lado a lado, nunca em coluna
 P4 linha do tempo  proibida na abertura, a não ser com ALLOW_TIMELINE_INTRO=True
 P5 imagens         rótulo que cita um assunto do catálogo não usa ícone genérico
 P6 janela vazia    nenhum trecho longo só com o fundo e a fala
 P7 rótulos         curtos e sem repetição no mesmo grafo
 P8 clipes          nenhum trecho repetido da mesma fonte, nenhum clipe sobreposto
 P9 título×grafo    nenhum item de grafo entra enquanto um título cobre o palco
 P10 quadro         nada na borda nem na zona do avatar
 P11 legendas       a legenda do B-roll não pisca logo depois de uma animação
 P12 sem aspas      nomes técnicos aparecem sem aspas nem crase
 P13 sincronia      item com nome próprio entra quando o nome é falado (aviso)
 P14 final          nada novo durante a vinheta final

Grava qa/gate_plan.json e sai com 1 se houver erro. Aviso pede olhar a folha de contato do gate_frames.py.
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

# Raiz da skill
ROOT = Path(__file__).resolve().parents[2]
# Pasta das cenas do projeto
SCENES = Path("src/scenes")
# Entradas por segundo aceitas no gancho
MAX_HOOK_RATE = 0.55
# Segundos iniciais em que a linha do tempo é proibida
TIMELINE_INTRO = 120
# Trecho vazio máximo, em segundos
MAX_EMPTY = 4.0
# Máximo de letras em um rótulo
MAX_LABEL = 26
# Desalinhamento aceito entre itens, em pixels
MAX_DEVIATION = 8
# Segundos entre uma animação sair e a legenda do B-roll entrar
MIN_LABEL_GAP = 1.5
# Distância aceita entre a fala de um nome e a entrada do item
MAX_SYNC_ERROR = 1.2
# Vinheta final, em segundos, quando o plano não diz
FINAL_DURATION = 6.9
# Aspas e crase, que não podem aparecer na tela
QUOTES = re.compile(r"[`\"“”‘’]")
# Campos das cenas que aparecem escritos na tela
TEXT_KEYS = ("label", "title", "lines", "sub", "data", "name", "text", "heading", "note")
# Palavras comuns demais para conferir com a fala
COMMON_WORDS = ("linux", "mint", "mais", "sem")


@dataclass
class Graph:
    """Um grafo do vídeo: cena inteira ou peça de uma cena composta."""

    name: str
    items: list
    edges: list
    moments: list  # instante de cada entrada, em segundos
    events: list = field(default_factory=list)  # evento de cada item, nas peças
    placement: tuple = (1.0, 0.0, 0.0)  # ampliação e deslocamento


@dataclass
class Project:
    """Arquivos gerados pelo plan.py numa pasta animacao/."""

    folder: Path
    gap: float = None
    hook_seconds: float = 35.0
    allowed_empty: set = field(default_factory=set)

    def __post_init__(self):
        """Lê os arquivos. O intervalo entre itens vem do plan_data.py quando não é informado."""
        self.plan = self.read("plan.json")
        self.scenes = self.read(SCENES / "scenes.json")
        self.events = {event["name"]: event["targetTime"] for event in self.read(SCENES / "scene1.meta")["timeEvents"]}
        self.clips = self.read(SCENES / "broll.json", [])
        if self.gap is None:
            self.gap = float(self.option("ITEM_GAP", "0.9"))

    def read(self, name, default=None):
        """Um JSON do projeto.

        Args:
            name (str): Nome do arquivo.
            default (Any): Valor usado quando nada é encontrado.

        Returns:
            Any: O conteúdo.
        """
        path = self.folder / name
        if default is not None and not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf8"))

    def option(self, name, default):
        """Constante do plan_data.py, lida do texto para não executar o arquivo.

        Args:
            name (str): Nome da constante.
            default (Any): Valor usado quando nada é encontrado.

        Returns:
            str: O valor, como texto.
        """
        path = self.folder / "plan_data.py"
        match = re.search(rf"^{name}\s*=\s*([^\s#]+)", path.read_text(encoding="utf8"), re.M) if path.exists() else None
        return match.group(1) if match else default

    @property
    def duration(self):
        """Duração do vídeo.

        Returns:
            float: Segundos.
        """
        return self.plan["duration"]

    @property
    def final_start(self):
        """Início da vinheta final.

        Returns:
            float: Segundos.
        """
        return self.duration - float(self.plan.get("final_before_end") or FINAL_DURATION)

    @property
    def animations(self):
        """Trechos (início, fim) com animação na tela.

        Returns:
            list: Os trechos.
        """
        return [tuple(span) for spans in self.plan.get("life", {}).values() for span in spans]

    @cached_property
    def graphs(self):
        """Todos os grafos do vídeo.

        Returns:
            list: Os grafos.
        """
        found = []
        for scene in self.scenes:
            if scene["kind"] == "graph":
                names = {f"{scene['id']}-{item['beat']}" for item in scene["items"] if item.get("beat")}
                found.append(Graph(scene["id"], scene["items"], scene["edges"], self.moments(names)))
            for piece in pieces_of(scene, "graph"):
                props = piece["props"]
                events = props.get("events") or []
                placement = (props.get("zoom", 1.0), props.get("dx", 0.0), props.get("dy", 0.0))
                found.append(Graph(f"{scene['id']}/graph", props["items"], props["edges"], self.moments(events), events, placement))
        return found

    def moments(self, names):
        """Instantes distintos dos eventos, em ordem.

        Args:
            names (list): Nomes dos eventos.

        Returns:
            list: Os instantes.
        """
        return sorted({round(self.events[name], 2) for name in names if name in self.events})


@dataclass
class Report:
    """Problemas encontrados."""

    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def fail(self, rule, message):
        """Anota um erro, que reprova o plano.

        Args:
            rule (str): Código da regra.
            message (str): Texto mostrado ao usuário.
        """
        self.errors.append(f"{rule}: {message}")

    def warn(self, rule, message):
        """Anota um aviso.

        Args:
            rule (str): Código da regra.
            message (str): Texto mostrado ao usuário.
        """
        self.warnings.append(f"{rule}: {message}")


def pieces_of(scene, kind):
    """Peças de um tipo dentro da cena.

    Args:
        scene (dict): Cena do plano.
        kind (str): Tipo.

    Returns:
        list: As peças.
    """
    return [piece for piece in scene.get("pieces", []) if piece["kind"] == kind]


# ---------- catálogo ----------
def words_of(text):
    """Palavras em minúsculas, sem pontuação.

    Args:
        text (str): Texto.

    Returns:
        list: As palavras.
    """
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower()).split()


def catalog_subjects(root=ROOT):
    """Assunto -> imagens dele, somando a biblioteca pública e as imagens colhidas já verificadas.

    Args:
        root (Path): Pasta da skill.

    Returns:
        dict: Imagens por assunto.
    """
    subjects = defaultdict(list)
    private, public = root / "database" / "image_catalog.json", root / "images" / "public" / "catalog.json"
    if private.exists():
        for name, image in json.loads(private.read_text(encoding="utf8")).get("images", {}).items():
            if image.get("quality", "ok") == "ok":
                subjects[image["subject"]].append(name)
    if public.exists():
        for alias, target in json.loads(public.read_text(encoding="utf8"))["aliases"].items():
            if target.startswith("logos/"):
                subjects[alias].append(f"logo_{alias}")
    return subjects


def suggest_image(label, subjects):
    """Melhor imagem do assunto mais específico citado no rótulo, ou None.

    Args:
        label (str): Rótulo mostrado na tela.
        subjects (dict): Imagens por assunto.

    Returns:
        Optional[str]: O nome da imagem, ou None.
    """
    spoken, best = set(words_of(label)), None
    for subject, names in subjects.items():
        parts = [part for part in subject.split("_") if part]
        if not parts or (len(parts) == 1 and len(parts[0]) < 3) or not spoken.issuperset(parts):
            continue
        name = min(names, key=lambda name: (not name.startswith(("logo_", "foto_")), len(name)))
        best = max(best or (0, "", ""), (len(parts), subject, name))
    return best[2] if best else None


# ---------- grafos ----------
def check_rhythm(project, report):
    """P1: itens espaçados, e gancho sem excesso de entradas.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    for graph in project.graphs:
        for before, after in zip(graph.moments, graph.moments[1:]):
            if after - before < project.gap - 0.06:
                report.fail("P1 ritmo", f"[{graph.name}] itens a {after - before:.2f}s um do outro ({before:.1f}→{after:.1f}s; mínimo {project.gap}s)")
    entries = {round(moment, 1) for name, moment in project.events.items() if re.search(r"-g\d+_|-b\d+$", name) and moment < project.hook_seconds}
    rate = len(entries) / project.hook_seconds
    if rate > MAX_HOOK_RATE:
        report.fail("P1 ritmo", f"gancho com {len(entries)} entradas em {project.hook_seconds:.0f}s ({rate:.2f}/s > {MAX_HOOK_RATE}/s): reduza ou espace as animações")


def check_arrows(project, report):
    """P2: geometria das setas e estilo das ligações simples.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    import geometry

    for graph in project.graphs:
        for problem in geometry.problems(graph.items, graph.edges):
            report.fail("P2 setas", f"[{graph.name}] {problem}")
        for edge in graph.edges:
            source, target = edge["src"], edge["dst"]
            children = sum(other["src"] == source for other in graph.edges)
            parents = sum(other["dst"] == target for other in graph.edges)
            axis = "x" if edge["sides"][0] in ("bottom", "top") else "y"
            deviation = abs(graph.items[source][axis] - graph.items[target][axis])
            if children == 1 and parents == 1:
                if edge["style"] != "straight" or deviation > MAX_DEVIATION:
                    report.fail("P2 setas", f"[{graph.name}] ligação única {source + 1}→{target + 1} não é reta/alinhada (estilo {edge['style']}, desvio {deviation:.0f}px)")
            elif children <= 2 and parents <= 2 and edge["style"] != "straight":
                report.fail("P2 setas", f"[{graph.name}] {source + 1}→{target + 1}: até 2 ramos devem ser retos")


def check_enumerations(project, report):
    """P3: três ou mais itens soltos ficam na mesma altura.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    for graph in project.graphs:
        heights = [item["y"] for item in graph.items if item.get("img")]
        if not graph.edges and len(heights) >= 3 and max(heights) - min(heights) > MAX_DEVIATION:
            report.fail("P3 enumeração", f"[{graph.name}] {len(heights)} itens sem ligações em coluna/desalinhados (y varia {max(heights) - min(heights):.0f}px): deve ser fileira lado a lado")


def check_labels(project, report):
    """P5 e P7: imagem de verdade no lugar de ícone, rótulo curto e sem repetição.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    subjects = catalog_subjects()
    for graph in project.graphs:
        labels = [item["label"] for item in graph.items if item.get("label")]
        for number, item in enumerate(graph.items, 1):
            label = item.get("label") or ""
            suggestion = suggest_image(label, subjects) if str(item.get("img", "")).startswith("ic-") else None
            if suggestion:
                report.fail("P5 imagens", f"[{graph.name}] item {number} '{label}' usa ícone genérico, mas há imagem no catálogo: {suggestion} (Item('{suggestion}', plate=True…))")
            if len(label) > MAX_LABEL:
                report.fail("P7 rótulos", f"[{graph.name}] '{label}' > {MAX_LABEL} caracteres")
        if len(labels) != len(set(labels)):
            report.warn("P7 rótulos", f"[{graph.name}] rótulo repetido no mesmo grafo")


def check_frame(project, report):
    """P10: ícones e rótulos dentro da área segura.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    import geometry

    for graph in project.graphs:
        for problem in geometry.frame_problems(graph.items, *graph.placement):
            report.fail("P10 quadro", f"[{graph.name}] {problem}")


# ---------- tempo ----------
def check_timelines(project, report):
    """P4: linha do tempo não abre o vídeo.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    if project.option("ALLOW_TIMELINE_INTRO", "False") == "True":
        return
    for scene in project.scenes:
        start = project.plan["windows"].get(scene["id"], [0])[0]
        if scene["kind"] == "timeline" and start < TIMELINE_INTRO:
            report.fail("P4 linha do tempo", f"[{scene['id']}] linha do tempo na abertura ({start:.0f}s): não prende nem explica; use animação ancorada na fala (ALLOW_TIMELINE_INTRO=True libera)")


def empty_stretches(project):
    """Trechos longos sem animação, clipe nem propaganda.

    Args:
        project (Project): Arquivos do projeto conferido.

    Returns:
        list: Os trechos.
    """
    busy = project.animations + [(clip["t_start"], clip["t_end"]) for clip in project.clips]
    if project.plan.get("promo_t") is not None:
        busy.append((project.plan["promo_t"], project.plan.get("promo_resume") or project.plan["promo_t"]))
    cursor, found = 0.0, []
    for start, end in [*sorted(busy), (project.duration, project.duration)]:
        if start - cursor > MAX_EMPTY:
            found.append((round(cursor, 1), round(start, 1)))
        cursor = max(cursor, end)
    return found


def is_allowed_empty(project, start, end):
    """O trecho é o fecho do vídeo, ou fica quase todo em cenas que podem ficar vazias?

    Args:
        project (Project): Arquivos do projeto conferido.
        start (float): Início, em segundos.
        end (float): Fim, em segundos.

    Returns:
        bool: True se pode ficar vazio.
    """
    length = end - start
    if end >= project.duration - 0.5 and length <= project.duration - project.final_start + MAX_EMPTY:
        return True
    windows = [window for name, window in project.plan["windows"].items() if name in project.allowed_empty]
    covered = sum(max(0.0, min(end, window[1]) - max(start, window[0])) for window in windows)
    return bool(windows) and covered >= length - 1.0


def check_empty(project, report):
    """P6: nada de trecho só com o fundo e a fala.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    for start, end in empty_stretches(project):
        if not is_allowed_empty(project, start, end):
            names = [name for name, window in project.plan["windows"].items() if window[0] <= start + 0.1 and window[1] >= end - 0.1]
            report.fail("P6 janela vazia", f"{start:.1f}–{end:.1f}s ({end - start:.1f}s, cena {','.join(names) or '?'}) só com fundo e fala: coloque animação/B-roll")


def check_clips(project, report):
    """P8: nenhum trecho de vídeo repetido nem clipes sobrepostos.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    used = defaultdict(list)
    for number, clip in enumerate(project.clips, 1):
        for other, start, end in used[clip["file"]]:
            if min(end, clip["out"]) - max(start, clip["in"]) > 0.5:
                report.fail("P8 clipes", f"clip {number} ({clip['in']:.0f}–{clip['out']:.0f}s) repete o trecho do clip {other} ({start:.0f}–{end:.0f}s) de {os.path.basename(clip['file'])}")
        used[clip["file"]].append((number, clip["in"], clip["out"]))
    for number, (before, after) in enumerate(zip(project.clips, project.clips[1:]), 1):
        if after["t_start"] < before["t_end"] - 0.05:
            report.fail("P8 clipes", f"clip {number + 1} começa em {after['t_start']:.1f}s antes de o clip {number} terminar ({before['t_end']:.1f}s)")


def title_end(props, start):
    """Fim de um título: entrada, digitação de cada palavra, permanência e saída.

    Args:
        props (dict): Dados do título.
        start (float): Início, em segundos.

    Returns:
        float: Segundos.
    """
    words = [word for line in props["lines"] for word in re.sub(r"\*([a-z]:)?", "", line).split()]
    return start + 0.25 + 0.4 + sum(max(0.07, len(word) * 0.028) + 0.04 for word in words) + props["dur"] + 0.35


def check_titles(project, report):
    """P9: item de grafo que entra sob um título fica invisível e depois aparece do nada.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    for scene in project.scenes:
        entries = [project.events[name] for piece in pieces_of(scene, "graph") for name in piece["props"].get("events") or [] if name in project.events]
        for title in pieces_of(scene, "title"):
            start = project.events.get(f"{scene['id']}-{title['beat']}")
            if title["slot"] != "overlay" or start is None:
                continue
            end = title_end(title["props"], start)
            for entry in entries:
                if start + 0.05 < entry < end - 0.3:
                    report.fail("P9 título×grafo", f"[{scene['id']}] item de grafo em {entry:.1f}s entra com o título cobrindo o palco ({start:.1f}–{end:.1f}s): encurte o título (dur) ou ancore o item depois")


def check_captions(project, report):
    """P11: a legenda do B-roll não aparece logo depois de uma animação nem de outra legenda.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    captions = sorted(tuple(span) for span in project.plan.get("overlay_light", []))
    for start, end in captions:
        for animation_start, animation_end in project.animations:
            if 0.0 < start - animation_end < MIN_LABEL_GAP and animation_start < start:
                report.fail("P11 legendas", f"legenda do B-roll entra em {start:.1f}s, só {start - animation_end:.1f}s depois de uma animação sair ({animation_end:.1f}s): pisca-pisca; espere ≥ {MIN_LABEL_GAP}s (LABEL_DELAY) ou tire a legenda")
        following = [other for other, _ in captions if other != start and 0 <= other - end < MIN_LABEL_GAP]
        if following:
            report.fail("P11 legendas", f"legenda termina em {end:.1f}s e outra entra em {following[0]:.1f}s: some e volta")


def check_final(project, report):
    """P14: nada novo durante a vinheta final.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    start = project.final_start
    for name, moment in project.plan.get("events", []):
        if name.endswith("-in") and moment > start - 0.2:
            report.fail("P14 final", f"'{name}' entra em {moment:.1f}s, dentro da vinheta final (começa em {start:.1f}s): termine a última animação antes ou encurte-a")
    for moment, _ in project.plan.get("overlay_light", []):
        if moment > start - 0.2:
            report.fail("P14 final", f"legenda de B-roll entra em {moment:.1f}s, dentro da vinheta final ({start:.1f}s)")


# ---------- textos ----------
def visible_texts(node, key=""):
    """Todos os textos que aparecem na tela, em qualquer nível da cena.

    Args:
        node (Any): Parte da cena.
        key (str): Nome do campo onde ela está.

    Yields:
        str: O próximo texto.
    """
    if isinstance(node, dict):
        for name, value in node.items():
            yield from visible_texts(value, name)
    elif isinstance(node, list):
        for value in node:
            yield from visible_texts(value, key)
    elif isinstance(node, str) and key in TEXT_KEYS:
        yield node


def check_quotes(project, report):
    """P12: nada de aspas nem crase na tela.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    for scene in project.scenes:
        for text in visible_texts(scene):
            if QUOTES.search(text):
                report.fail("P12 sem aspas", f"[{scene['id']}] '{text}' tem aspas/crase: nomes técnicos e apps aparecem escritos, sem aspas")


def spoken_words(transcription):
    """(palavra limpa, início) de cada palavra da transcrição.

    Args:
        transcription (dict): Transcrição com tempos por palavra.

    Returns:
        list: Pares (palavra, início).
    """
    words = transcription.get("words") or [word for segment in transcription.get("segments", []) for word in segment.get("words", [])]
    return [(re.sub(r"[^a-z0-9]", "", word["word"].lower()), word["start"]) for word in words]


def check_sync(project, report):
    """P13: item com nome próprio entra perto da fala desse nome.

    Args:
        project (Project): Arquivos do projeto conferido.
        report (Report): Relatório que recebe erros e avisos.
    """
    spoken = spoken_words(project.read("transcription.json", {}))
    for graph in project.graphs:
        for item, event in zip(graph.items, graph.events):
            first = (item.get("label") or "").split()[:1]
            moment = project.events.get(event)
            if moment is None or not first or not first[0][:1].isupper() or len(first[0]) < 4 or first[0].lower().strip(":") in COMMON_WORDS:
                continue
            name = re.sub(r"[^a-z0-9]", "", first[0].lower())
            distances = [abs(start - moment) for word, start in spoken if word.startswith(name) and abs(start - moment) < 12]
            if distances and min(distances) > MAX_SYNC_ERROR:
                report.warn("P13 sincronia", f"[{graph.name.split('/')[0]}] '{item['label']}' entra em {moment:.1f}s mas '{first[0]}' é falado a {min(distances):.1f}s: ancore o item na palavra falada")


# Regras, na ordem em que rodam
CHECKS = (
    check_frame, check_arrows, check_enumerations, check_labels, check_rhythm, check_timelines, check_empty, check_titles, check_clips, check_captions, check_quotes, check_sync, check_final,
)


def inspect(project):
    """Roda todas as regras e devolve o relatório.

    Args:
        project (Project): Arquivos do projeto conferido.

    Returns:
        Report: O relatório.
    """
    sys.path[:0] = [str(project.folder), str(ROOT / "template")]
    report = Report()
    for check in CHECKS:
        check(project, report)
    return report


def main(arguments=None):
    """Confere a pasta atual; devolve 1 se houver erro.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 1 se houver erro.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gap", type=float, help="intervalo mínimo entre itens (padrão: ITEM_GAP do plan_data.py ou 0,9)")
    parser.add_argument("--allow-empty", default="", help="ids, separados por vírgula, de cenas que podem ficar sem nada na tela")
    parser.add_argument("--hook-seconds", type=float, default=35.0, help="duração do gancho")
    options = parser.parse_args(arguments)
    folder = Path.cwd()
    if not (folder / "plan.json").exists():
        raise SystemExit("rode dentro de animacao/ depois do plan.py")
    project = Project(folder, options.gap, options.hook_seconds, set(filter(None, options.allow_empty.split(","))))
    report = inspect(project)
    (folder / "qa").mkdir(exist_ok=True)
    (folder / "qa" / "gate_plan.json").write_text(json.dumps({"errors": report.errors, "warnings": report.warnings, "gap": project.gap}, ensure_ascii=False, indent=1), encoding="utf8")
    for warning in report.warnings:
        print("AVISO ", warning)
    for error in report.errors:
        print("ERRO  ", error)
    print(f"\nGATE 1 (plano): {'FALHOU' if report.errors else 'OK'} — {len(report.errors)} erro(s), {len(report.warnings)} aviso(s)")
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
