#!/usr/bin/env python3
"""Exporta um rascunho do CapCut para um projeto do Kdenlive, com as mesmas trilhas, cortes, velocidades e volumes.

DESLIGADO POR PADRÃO no fluxo da skill. Para ligar: EXPORT_KDENLIVE=1 bash assemble.sh

Uso:
    export_kdenlive.py <pasta do rascunho> [--output arquivo.kdenlive] [--replace pasta_antiga=pasta_nova] [--allow-missing]
                       [--compound trilha=arquivo] [--collect pasta] [--markers arquivo.txt] [--davinci] [--rates 30,60] [--light pasta]

    --replace        troca o começo dos caminhos, para abrir o projeto em outro computador (pode repetir)
    --allow-missing  gera mesmo com arquivos ausentes (o Kdenlive vai pedir para localizar)
    --compound       usa um arquivo pronto no lugar da composição de uma trilha (ex.: a vinheta com fundo verde recortado)
    --collect        copia toda a mídia usada para uma pasta: o projeto deixa de depender do CapCut e do rascunho
    --markers        marcadores na régua: uma linha por marcador, `segundos=texto`
    --davinci        grava também um .fcpxml ao lado, para o DaVinci Resolve
    --rates          uma versão de cada arquivo por taxa de quadros, com _30, _60... no nome; sem ele, uma só, na taxa do rascunho
    --light          usa a mídia leve da pasta (light_media.py): toca sem travar em computador fraco
"""

import argparse
import copy
import json
import shutil
import sys
from pathlib import Path

import draft_reader
import fcpxml_writer
import light_media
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


def collect_media(timeline, folder):
    """Copia para uma pasta só a mídia usada e aponta os clipes para as cópias.

    Args:
        timeline (Timeline): Linha do tempo lida do rascunho.
        folder (Path): Pasta de destino.

    Returns:
        int: Quantos arquivos o projeto usa.
    """
    folder.mkdir(parents=True, exist_ok=True)
    copies = {}
    for clip in (clip for track in timeline.tracks for clip in track.clips):
        source = Path(clip.path)
        if source not in copies:
            target, number = folder / source.name, 2
            while target in copies.values():
                # Dois arquivos diferentes com o mesmo nome
                target, number = folder / f"{source.stem} {number}{source.suffix}", number + 1
            copies[source] = target
            if source.exists() and not (target.exists() and target.stat().st_size == source.stat().st_size):
                shutil.copyfile(source, target)
        clip.path = str(copies[source])
    return len(copies)


def change_rate(timeline, fps):
    """Troca os quadros por segundo sem mexer nos cortes: antes, prende cada corte no quadro do rascunho.

    Args:
        timeline (Timeline): Linha do tempo lida do rascunho.
        fps (float): Quadros por segundo novos.
    """
    frame = draft_reader.MICROSECONDS / timeline.fps
    for clip in (clip for track in timeline.tracks for clip in track.clips):
        start, end = round(clip.start / frame) * frame, round((clip.start + clip.duration) / frame) * frame
        clip.start, clip.duration = start, end - start
    timeline.fps = fps


def close_slivers(timeline):
    """Fecha as frestas de um quadro entre dois clipes de imagem, em que o fundo piscaria: o de antes dura um quadro a mais.

    Args:
        timeline (Timeline): Linha do tempo lida do rascunho.
    """
    frame = draft_reader.MICROSECONDS / timeline.fps
    for track in (track for track in timeline.tracks if track.kind == "video"):
        clips = sorted(track.clips, key=lambda clip: clip.start)
        for before, after in zip(clips, clips[1:]):
            gap = after.start - before.start - before.duration
            if 0 < gap < 1.5 * frame:
                before.duration += gap


def use_light_media(timeline, folder):
    """Troca cada vídeo com transparência pela versão leve dele.

    Args:
        timeline (Timeline): Linha do tempo lida do rascunho.
        folder (Path): Pasta criada pelo light_media.py.

    Returns:
        int: Quantos clipes foram trocados.
    """
    places_file = folder / light_media.PLACES_FILE
    places = json.loads(places_file.read_text(encoding="utf8")) if places_file.exists() else {}
    changed = 0
    for clip in (clip for track in timeline.tracks for clip in track.clips):
        path = Path(clip.path)
        merged = folder / f"{path.stem}.mp4"
        if path.suffix == ".mov" and path.name in places:
            left, top, width, height = places[path.name]
            # O recorte cabe pela altura: a escala é a altura dele em relação ao quadro
            clip.scale = height / timeline.height
            clip.offset_x = (left + width / 2) / (timeline.width / 2) - 1
            clip.offset_y = 1 - (top + height / 2) / (timeline.height / 2)
            clip.path = str(folder / path.name)
        elif merged.exists():
            clip.path = str(merged)
        else:
            continue
        changed += 1
    return changed


def read_markers(path):
    """Lê o arquivo de marcadores.

    Args:
        path (Optional[Path]): Arquivo com uma linha `segundos=texto` por marcador.

    Returns:
        list: Pares (segundos, texto).
    """
    lines = path.read_text(encoding="utf8").splitlines() if path else []
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return [(float(moment), text.strip()) for moment, text in pairs]


def write_versions(timeline, options, output, markers, davinci):
    """Grava o projeto do Kdenlive e, se pedirem, o do DaVinci Resolve ao lado.

    Args:
        timeline (Timeline): Linha do tempo, com os caminhos deste computador.
        options (argparse.Namespace): Argumentos da linha de comando.
        output (Path): Arquivo do Kdenlive.
        markers (list): Pares (segundos, texto) dos marcadores.
        davinci (bool): Grava também o .fcpxml.
    """

    def translate(path):
        """Caminho no computador de destino.

        Args:
            path (str): Caminho neste computador.

        Returns:
            str: O caminho.
        """
        return replace_prefix(path, options.replace)

    if davinci:
        print(f"DaVinci Resolve: {fcpxml_writer.write_fcpxml(timeline, output.stem, output.with_suffix('.fcpxml'), translate, markers)}")
    for clip in (clip for track in timeline.tracks for clip in track.clips):
        clip.path = translate(clip.path)
    created = project_writer.write_project(timeline, options.draft.name, output, translate, markers)
    print(f"Kdenlive: {len(timeline.tracks)} trilhas, {len(timeline.captions)} legendas -> {created[0]}")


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
    parser.add_argument("--compound", action="append", default=[], metavar="TRILHA=ARQUIVO")
    parser.add_argument("--collect", type=Path, metavar="PASTA")
    parser.add_argument("--markers", type=Path, metavar="ARQUIVO")
    parser.add_argument("--davinci", action="store_true")
    parser.add_argument("--light", type=Path, metavar="PASTA")
    parser.add_argument("--rates", default="", metavar="30,60")
    options = parser.parse_args(arguments)
    try:
        timeline = draft_reader.read_draft(options.draft, dict(item.split("=", 1) for item in options.compound))
    except draft_reader.DraftError as error:
        print(f"!! {error}")
        return 1
    close_slivers(timeline)
    keyed = sorted({clip.path for track in timeline.tracks for clip in track.clips if clip.keyed})
    if keyed:
        print("!! fundo verde recortado não é exportado; passe a composição pronta com --compound:\n" + "\n".join(f"  {path}" for path in keyed))
        return 1
    # Confere antes de trocar os caminhos: os novos podem ser de outro computador
    for track in timeline.tracks:
        for clip in track.clips:
            # Uma troca que leva a um arquivo daqui (ex.: a música copiada do CapCut) já vale na conferência
            moved = replace_prefix(clip.path, options.replace)
            clip.path = moved if not Path(clip.path).exists() and Path(moved).exists() else clip.path
    missing = draft_reader.missing_files(timeline)
    if options.collect and (options.allow_missing or not missing):
        print(f"mídia copiada: {collect_media(timeline, options.collect.absolute())} arquivos em {options.collect}")
    if missing:
        print(f"arquivos que não existem neste computador ({len(missing)}):")
        print("\n".join(f"  {path}" for path in missing))
        if not options.allow_missing:
            print("!! nada foi gravado (use --allow-missing para gerar assim mesmo)")
            return 1
    if options.light:
        print(f"mídia leve: {use_light_media(timeline, options.light.absolute())} clipes")
    output = options.output or options.draft / f"{options.draft.name}.kdenlive"
    markers = read_markers(options.markers)
    rates = [int(rate) for rate in options.rates.split(",") if rate]
    for rate in rates or [None]:
        version = copy.deepcopy(timeline)
        target = output.absolute()
        if rate:
            change_rate(version, rate)
            target = target.with_name(f"{target.stem}_{rate}{target.suffix}")
        write_versions(version, options, target, markers, davinci=options.davinci and not missing)
    return 0


if __name__ == "__main__":
    sys.exit(main())
