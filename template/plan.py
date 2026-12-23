#!/usr/bin/env python3
"""Gera as cenas e os eventos da animação a partir de transcription.json e plan_data.py.

Uso, dentro de animacao/:  python plan.py

Lê:     transcription.json (ou TRANSCRIPTION) e plan_data.py (ou PLAN_DATA)
Grava:  src/scenes/*.json, src/scenes/scene1.meta, plan.json e PLAN.md
Opções: STRICT=0 aceita o plano com problemas de proporção; LEAD muda a antecedência das imagens, em segundos

As cenas são contíguas: cada uma vai da sua entrada até a entrada da próxima. O plan_data.py importa daqui as peças e as cenas.
"""

import importlib
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from planner import footage, output, scenes
from planner.dsl import *  # noqa: F401,F403  (as peças que o plan_data.py importa)
from planner.dsl import expand_logos
from planner.images import ensure_icon, pull_mentioned
from planner.speech import DURATION, WORDS, Anchor, At, Phrase, resolve_phrase  # noqa: F401
from planner.state import EXIT_TIME, settings, state, strict

# Ícones que o menu da lista usa sempre
MENU_ICONS = (("files", "gray"), ("search", "gray"), ("git-branch", "gray"), ("user", None))
# Segundos sem nenhuma entrada a partir dos quais vale avisar
MAX_QUIET = 5.0
# Tipos de cena que a lista só com B-roll não aceita
HEAVY_KINDS = ("graph", "impact", "timeline")


@dataclass
class Totals:
    """Segundos do vídeo por conteúdo."""

    images: float = 0
    impact: float = 0  # cenas de título
    text: float = 0  # cenas de título e títulos sobre outras peças
    empty: float = 0

    @property
    def coverage(self):
        """% do vídeo com alguma cena.

        Returns:
            float: Porcentagem.
        """
        return 100 * (self.images + self.impact) / DURATION

    @property
    def text_share(self):
        """% do vídeo com título.

        Returns:
            float: Porcentagem.
        """
        return 100 * self.text / DURATION


def check_scenes(plan_scenes):
    """Recusa cenas que o tipo de vídeo não aceita.

    Args:
        plan_scenes (list): Cenas declaradas no plan_data.py.
    """
    for scene in plan_scenes:
        is_item = scene["kind"] == "item"
        if is_item and settings.titlecard_logo_required and not scene.get("logo"):
            raise SystemExit(f"item '{scene['id']}': cartela sem logo (ListItem(..., logo='logo_x')): o quadro da cartela fica vazio sem a logo do sistema")
        if settings.minimum_overlay and scene["kind"] in HEAVY_KINDS:
            raise SystemExit(f"MINIMUM_OVERLAY: cena '{scene['id']}' do tipo {scene['kind']} nao e permitida na Lista com B-roll (use ListItem(..., pieces=[]), Section ou V)")
        if settings.minimum_overlay and is_item and scene["pieces"]:
            raise SystemExit(f"MINIMUM_OVERLAY: item '{scene['id']}' tem pecas; neste tipo o item fica so com B-roll (pieces=[])")


def scene_starts(plan_scenes):
    """Entrada de cada cena. A primeira começa em zero e a ordem é a da fala.

    Args:
        plan_scenes (list): Cenas declaradas no plan_data.py.

    Returns:
        dict: Segundo de cada cena.
    """
    starts, previous = [], 0.0
    for scene in plan_scenes:
        entry = scene["entry"]
        previous = resolve_phrase(entry["_phrase"], previous) if isinstance(entry, dict) else entry
        starts.append(previous)
    late = [scene["id"] for scene, before, after in zip(plan_scenes, starts, starts[1:]) if after < before]
    if starts[0] != 0.0 or late:
        raise SystemExit(f"a primeira cena precisa começar em 0 e as entradas em ordem; confira: {late or plan_scenes[0]['id']}")
    return starts


def find_promo(starts):
    """Onde a fala para e retoma em volta da propaganda: sempre na entrada de uma cena, para não cortar uma animação ao meio.

    Args:
        starts (dict): Entrada de cada cena, em segundos.

    Returns:
        tuple: Onde a fala para e retoma, ou (None, None).
    """
    if settings.promo_after is None:
        return None, None
    anchor = settings.promo_after
    resume = resolve_phrase(anchor["_phrase"], 0.0) if isinstance(anchor, dict) else float(anchor)
    if not any(abs(resume - start) < 0.06 for start in starts):
        raise SystemExit(f"PROMO_AFTER ({resume:.2f}s) não coincide com o início de uma cena: use Phrase('frase') igual à entrada de uma cena (cenas: {[round(start, 1) for start in starts[:12]]}...)")
    speech_end = max((word["end"] for word in WORDS if word["end"] <= resume + 0.05), default=resume)
    pause = min(speech_end + 0.65, resume - 0.2)
    return round(pause if resume - pause >= 0.2 else resume, 2), round(resume, 2)


def build_scenes(plan_scenes, starts):
    """Monta todas as cenas e só então reprova, com todos os problemas de uma vez.

    Args:
        plan_scenes (list): Cenas declaradas no plan_data.py.
        starts (dict): Entrada de cada cena, em segundos.

    Returns:
        tuple: Cenas montadas e eventos.
    """
    built, events, errors = [], [], []
    for scene, start, end in zip(plan_scenes, starts, [*starts[1:], DURATION]):
        if scene["kind"] == "empty":
            state.quiet_scenes.add(scene["id"])
            continue
        leave = round(end - EXIT_TIME, 2)
        try:
            drawing, scene_events = scenes.BUILDERS[scene["kind"]](scene, start, end)
            late = [name for name, moment in scene_events if moment >= leave]
            if late:
                raise SystemExit(f"{scene['id']}: evento depois da saida ({', '.join(late)})")
        except SystemExit as error:
            errors.append(f"{error}  [{start:.1f}-{end:.1f}]")
            continue
        built.append(drawing)
        events += [*scene_events, (f"{scene['id']}-out", leave)]
    for warning in state.warnings:
        print("AVISO PROPORÇÃO:", warning)
    if state.warnings and strict():
        errors.append(f"{len(state.warnings)} problema(s) de proporção/sobreposição (STRICT=0 ignora)")
    if errors:
        raise SystemExit("\n".join(errors))
    state.warnings.clear()
    return built, [*events, ("end", round(DURATION, 2))]


def check_events(events):
    """Confere a ordem e os nomes dos eventos, e avisa sobre trechos longos sem nenhuma entrada.

    Args:
        events (list): Eventos do plano, como pares (nome, segundo).
    """
    names = [name for name, _ in events]
    if len(names) != len(set(names)):
        raise SystemExit("eventos com o mesmo nome: há cenas com o id repetido")
    disordered = [after for before, after in zip(events, events[1:]) if after[1] < before[1]]
    if disordered:
        raise SystemExit(f"eventos fora de ordem: {disordered}")
    quiet = [
        f"{name} -> {following}: {later - moment:.1f}s"
        for (name, moment), (following, later) in zip(events, events[1:])
        if later - moment > MAX_QUIET and name.split("-")[0] not in state.quiet_scenes and following != "end"
    ]
    if quiet and not settings.minimum_overlay:
        print("AVISO >5s SEM EVENTO (trecho parado é aceito; só adicione beat se houver conteúdo legítimo):\n  " + "\n  ".join(quiet))


def measure(plan_scenes, starts):
    """Soma o tempo de cada conteúdo e confere a cobertura e a quantidade de títulos.

    Args:
        plan_scenes (list): Cenas declaradas no plan_data.py.
        starts (dict): Entrada de cada cena, em segundos.

    Returns:
        Totals: Os totais.
    """
    totals, title_starts = Totals(), [start for start, _ in state.titles]
    for scene, start, end in zip(plan_scenes, starts, [*starts[1:], DURATION]):
        bucket = {"empty": "empty", "impact": "impact"}.get(scene["kind"], "images")
        setattr(totals, bucket, getattr(totals, bucket) + (end - start))
        if scene["kind"] == "impact":
            title_starts.append(start)
    totals.text = totals.impact + sum(duration for _, duration in state.titles)
    if totals.text_share > settings.max_titles:
        raise SystemExit(f"textos de impacto devem ficar em ate {settings.max_titles}% (estao em {totals.text_share:.1f}%)")
    if title_starts and min(title_starts) < settings.title_min_start:
        raise SystemExit(f"nunca coloque titulo no comeco do video (>={settings.title_min_start}s)")
    if not settings.coverage[0] <= totals.coverage <= settings.coverage[1]:
        raise SystemExit(f"cobertura deve ficar entre {settings.coverage[0]}% e {settings.coverage[1]}% (esta em {totals.coverage:.1f}%)")
    return totals


def print_notes(plan_scenes):
    """Avisos que não reprovam o plano.

    Args:
        plan_scenes (list): Cenas declaradas no plan_data.py.
    """
    for tip in state.tips:
        print("DICA:", tip)
    for warning in state.footage_warnings:
        print("AVISO PEÇA×B-ROLL:", warning)
    for warning in state.warnings:
        print("AVISO B-ROLL:", warning)
    for scene in plan_scenes:
        for piece in scene.get("pieces", []):
            if piece["kind"] == "people" and any(person["photo"] is None for person in piece["props"]["people"]):
                print(f"AVISO: [{scene['id']}] Pessoas sem foto (silhueta genérica fica feia): use foto real ou remova a peça")


def main():
    """Lê o plan_data.py, monta as cenas, confere tudo e grava os arquivos."""
    module_name = os.environ.get("PLAN_DATA", "plan_data")
    sys.path.insert(0, os.getcwd())
    plan_data = importlib.import_module(module_name)
    settings.load(plan_data)
    plan_scenes = plan_data.SCENES
    check_scenes(plan_scenes)
    pull_mentioned(Path(f"{module_name}.py").read_text(encoding="utf8"))
    footage.register_clip_windows()
    expand_logos(plan_scenes)
    starts = scene_starts(plan_scenes)
    for name, color in MENU_ICONS:
        ensure_icon(name, color)
    state.promo = find_promo(starts)

    built, events = build_scenes(plan_scenes, starts)
    check_events(events)
    totals = measure(plan_scenes, starts)
    windows = footage.scene_windows(plan_scenes, starts)
    clips = footage.build_footage(windows).clips
    print_notes(plan_scenes)

    output.write_footage(clips)
    output.write_menu()
    output.write_scenes(built, events)
    output.write_plan(windows, events)
    output.write_markdown(plan_scenes, starts, totals)
    print(f"{len(plan_scenes)} blocos, cobertura {totals.coverage:.1f}%, texto {totals.text:.1f}s ({totals.text_share:.1f}%), eventos {len(events)}")


if __name__ == "__main__":
    main()
