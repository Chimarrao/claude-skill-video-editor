#!/usr/bin/env python3
"""Exporta um rascunho do CapCut para um projeto do Kdenlive, com as mesmas trilhas, cortes, velocidades e volumes.

DESLIGADO POR PADRÃO no fluxo da skill. Para ligar: EXPORT_KDENLIVE=1 bash assemble.sh

Uso:
    export_kdenlive.py <pasta do rascunho> [--output arquivo.kdenlive] [--replace pasta_antiga=pasta_nova] [--allow-missing]

    --replace        troca o começo dos caminhos, para abrir o projeto em outro computador (pode repetir)
    --allow-missing  gera mesmo com arquivos ausentes (o Kdenlive vai pedir para localizar)
"""

import argparse
import sys
from pathlib import Path

import draft_reader
import project_writer


def replace_prefix(path, replacements):
    """Aplica a primeira troca `antigo=novo` que servir ao começo do caminho.

    Args:
        path (str): Caminho original.
        replacements (list): Trocas no formato antigo=novo.

    Returns:
        str: O caminho.
    """
    for replacement in replacements:
        old, new = replacement.split("=", 1)
        if path.startswith(old):
            return new + path[len(old) :]
    return path


def main(arguments=None):
    """Lê o rascunho, confere a mídia e grava o projeto. Devolve o código de saída.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: Código de saída.
    """
    parser = argparse.ArgumentParser(description="Rascunho do CapCut -> projeto do Kdenlive")
    parser.add_argument("draft", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--replace", action="append", default=[], metavar="ANTIGO=NOVO")
    parser.add_argument("--allow-missing", action="store_true")
    options = parser.parse_args(arguments)
    try:
        timeline = draft_reader.read_draft(options.draft)
    except draft_reader.DraftError as error:
        print(f"!! {error}")
        return 1
    # Confere antes de trocar os caminhos: os novos podem ser de outro computador
    missing = draft_reader.missing_files(timeline)
    for track in timeline.tracks:
        for clip in track.clips:
            clip.path = replace_prefix(clip.path, options.replace)
    if missing:
        print(f"arquivos que não existem neste computador ({len(missing)}):")
        print("\n".join(f"  {path}" for path in missing))
        if not options.allow_missing:
            print("!! nada foi gravado (use --allow-missing para gerar assim mesmo)")
            return 1
    output = options.output or options.draft / f"{options.draft.name}.kdenlive"
    created = project_writer.write_project(timeline, options.draft.name, output.absolute(), lambda path: replace_prefix(path, options.replace))
    print(f"Kdenlive: {len(timeline.tracks)} trilhas, {len(timeline.captions)} legendas -> {created[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
