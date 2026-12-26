#!/usr/bin/env python3
"""Aviso de assunto: B-roll que talvez não mostre o que está sendo dito.

Para cada clipe, junta os nomes ditos naquele trecho (distro, programa, marca com logo na base) e procura pelo menos um deles
no título do vídeo de origem ou no texto que aparece na tela. Avisa quando:
    NOME      nenhum dos nomes ditos aparece
    COMPARA   o título compara dois sistemas ("SteamOS vs Bazzite") e a tela não confirma qual deles é
    VERSÃO    a fala diz Fedora 45 e o vídeo só mostra outra versão do Fedora

É AVISO, nunca reprova: imagem genérica pode ser uma boa escolha e o OCR erra. Quem edita olha as folhas e decide.

Uso: gate_subject.py [segundos]      o que já foi lido fica guardado; sem tempo, avisa quantos faltam
"""

import re
import sys
import time

import brand_names
import gate_burned_text
import origins
import project

# Pontos lidos em cada clipe, em parte da duração
SAMPLES = (0.15, 0.5, 0.85)
# Título que põe dois sistemas lado a lado
COMPARISON = re.compile(r"\b(?:vs|versus|ou|or)\b|×", re.IGNORECASE)
# Textos de tela já lidos, por vídeo e trecho
CACHE_FILE = project.ANIMATION_DIR / "texto_na_tela.json"


def split_words(text):
    """Separa um texto em palavras, com o ponto das versões.

    Args:
        text (str): O texto.

    Returns:
        list: As palavras.
    """
    return re.findall(r"\w+(?:\.\d+)*", text)


def screen_words(path, start, stop):
    """Palavras que aparecem na tela em alguns pontos do trecho.

    Args:
        path (Path): O vídeo.
        start (float): Começo, em segundos.
        stop (float): Fim.

    Returns:
        list: As palavras, na ordem em que o OCR leu.
    """
    words = []
    for part in SAMPLES:
        moment = start + (stop - start) * part
        frame = next(gate_burned_text.read_frames(path, moment, moment + 1, 1))[1]
        words += [word[0] for word in gate_burned_text.read_words(gate_burned_text.cv2.cvtColor(frame, gate_burned_text.cv2.COLOR_BGR2GRAY))]
    return words


def title_settles(spoken, versions, title, names):
    """True se o título sozinho já garante o assunto, e o OCR é dispensável.

    Args:
        spoken (set): Nomes ditos.
        versions (dict): Versões ditas, por nome.
        title (list): Palavras do título.
        names (dict): Nomes conhecidos.

    Returns:
        bool: True se garante.
    """
    shown = brand_names.find_versions(title, names)
    versions_match = all(numbers & shown.get(name, numbers) for name, numbers in versions.items())
    return bool(spoken & brand_names.find_names(title, names)) and not COMPARISON.search(" ".join(title)) and versions_match


def judge(spoken, versions, title, screen, names):
    """Compara o que foi dito com o que o vídeo mostra.

    Args:
        spoken (set): Nomes ditos no trecho.
        versions (dict): Versões ditas, por nome.
        title (list): Palavras do título do vídeo de origem.
        screen (list): Palavras lidas na tela.
        names (dict): Nomes conhecidos.

    Returns:
        Optional[str]: O aviso, ou None se está de acordo.
    """
    if not spoken:
        return None
    on_title, on_screen = brand_names.find_names(title, names), brand_names.find_names(screen, names)
    if not spoken & (on_title | on_screen):
        return f"NOME: a fala cita {', '.join(sorted(spoken))} e nada disso aparece"
    if COMPARISON.search(" ".join(title)) and not spoken & on_screen:
        return f"COMPARA: o título compara sistemas e a tela não confirma {', '.join(sorted(spoken & on_title))}"
    title_versions, screen_versions = brand_names.find_versions(title, names), brand_names.find_versions(screen, names)
    for name, numbers in sorted(versions.items()):
        shown = title_versions.get(name, set()) | screen_versions.get(name, set())
        if shown and not numbers & shown:
            return f"VERSÃO: a fala diz {name} {'/'.join(sorted(numbers))} e o vídeo mostra {name} {'/'.join(sorted(shown))}"
    return None


def main():
    """Lista os clipes suspeitos.

    Returns:
        int: Sempre 0: é aviso.
    """
    import blocks

    budget = next((float(value) for value in sys.argv[1:] if value.isdigit()), float("inf"))
    deadline = time.monotonic() + budget
    names, known = brand_names.load_names(), project.read_json(CACHE_FILE, {})
    clips = project.read_json(project.ANIMATION_DIR / "plan.json")["clips"]
    phrases = gate_burned_text.spoken_phrases()
    suspects = pending = 0
    for number, clip in enumerate(clips, start=1):
        # A frase vem com o instante na frente ("3:13  texto")
        moment, _, phrase = phrases[number].partition("  ")
        spoken_words = split_words(phrase)
        spoken = brand_names.find_names(spoken_words, names, capitalized=True)
        versions = brand_names.find_versions(spoken_words, names)
        source = blocks.SRC[clip["src"]]
        title_text = project.find_source(origins.original_id(source)).stem.partition(" - ")[2]
        title = split_words(title_text)
        screen = []
        if spoken and not title_settles(spoken, versions, title, names):
            key = f"{source} {clip['in']}-{clip['out']}"
            if key not in known:
                if time.monotonic() > deadline:
                    pending += 1
                    continue
                known[key] = screen_words(project.find_source(source), clip["in"], clip["out"])
            screen = known[key]
        problem = judge(spoken, versions, title, screen, names)
        if problem:
            suspects += 1
            print(f"  ?? g{number:02d} {moment} fonte {clip['src']} ({title_text[:50]}): {problem}")
    project.write_json(CACHE_FILE, known)
    missing = f", faltou ler {pending}" if pending else ""
    print(f"AVISO DE ASSUNTO: {suspects} clipe(s) para conferir nas folhas{missing}")
    return 0


if __name__ == "__main__":
    project.run_cli(main)
