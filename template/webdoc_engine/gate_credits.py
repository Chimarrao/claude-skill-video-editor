#!/usr/bin/env python3
"""Gate dos créditos: o links_broll.txt tem que citar exatamente os vídeos usados no plano.

Trocar um clipe muda a lista, e esquecer um canal é fácil. O nome do canal vem do próprio links_broll.txt ou do Assets/fontes.tsv
(ID, título, canal e duração, separados por tabulação), que o download_1080.sh preenche.

Uso:
  gate_credits.py            só confere
  gate_credits.py --write    corrige a lista: inclui o que falta e tira o que não é mais usado
Saída: 0 = ok · 1 = lista diferente do plano, ou canal desconhecido.
"""

import re
import sys

import origins
import project

# Lista entregue ao usuário, que vai para a descrição do vídeo
CREDITS_FILE = project.VIDEO_DIR / "links_broll.txt"
# Dados anotados no download
SOURCES_FILE = project.VIDEO_DIR / "Assets" / "fontes.tsv"
# Primeira linha da lista
HEADER = "Vídeos de apoio (B-roll) — créditos:"
# ID do YouTube: 11 caracteres; vídeo próprio ou de banco tem outro nome e não leva link
YOUTUBE_ID = re.compile(r"[\w-]{11}")
# Linha do arquivo: Canal — https://youtu.be/ID
CREDIT_LINE = re.compile(r"^(.*?)\s+[—-]\s+https?://(?:youtu\.be/|(?:www\.)?youtube\.com/watch\?v=)([\w-]{11})")


def used_videos(clips, sources):
    """IDs dos vídeos do YouTube usados no plano.

    Args:
        clips (list): Clipes do plano.
        sources (dict): ID do vídeo por letra.

    Returns:
        set: Os IDs originais.
    """
    return {video_id for video_id in (origins.original_id(sources[clip["src"]]) for clip in clips) if YOUTUBE_ID.fullmatch(video_id)}


def read_credits(text):
    """Créditos já escritos.

    Args:
        text (str): Conteúdo do links_broll.txt.

    Returns:
        dict: Canal por ID.
    """
    return {match[2]: match[1].strip() for match in map(CREDIT_LINE.match, text.splitlines()) if match}


def read_channels(text):
    """Canais anotados na hora de baixar.

    Args:
        text (str): Conteúdo do fontes.tsv.

    Returns:
        dict: Canal por ID.
    """
    rows = (line.split("\t") for line in text.splitlines())
    return {row[0]: row[2].strip() for row in rows if len(row) > 2 and row[2].strip()}


def render(credits):
    """Texto do links_broll.txt.

    Args:
        credits (dict): Canal por ID.

    Returns:
        str: O conteúdo do arquivo, em ordem de canal.
    """
    lines = sorted((f"{channel} — https://youtu.be/{video_id}" for video_id, channel in credits.items()), key=str.lower)
    return "\n".join([HEADER, "", *lines]) + "\n"


def main():
    """Compara a lista com o plano; com --write, corrige.

    Returns:
        int: Código de saída do gate.
    """
    import blocks

    used = used_videos(project.read_json(project.ANIMATION_DIR / "plan.json")["clips"], blocks.SRC)
    listed = read_credits(CREDITS_FILE.read_text(encoding="utf8")) if CREDITS_FILE.exists() else {}
    channels = {**(read_channels(SOURCES_FILE.read_text(encoding="utf8")) if SOURCES_FILE.exists() else {}), **listed}
    missing, extra = sorted(used - set(listed)), sorted(set(listed) - used)
    unknown = [video_id for video_id in missing if video_id not in channels]
    fixed = "--write" in sys.argv and not unknown
    if fixed and (missing or extra):
        CREDITS_FILE.write_text(render({video_id: channels[video_id] for video_id in used}), encoding="utf8")
    for video_id in missing:
        print(f"  {'incluído' if fixed else '!! falta'}: {channels.get(video_id, 'canal desconhecido, anotar em Assets/fontes.tsv')} — {video_id}")
    for video_id in extra:
        print(f"  {'tirado' if fixed else '!! não é mais usado'}: {listed[video_id]} — {video_id}")
    failed = bool(missing or extra) and not fixed
    print("GATE CRÉDITOS: a lista não bate com o plano (--write corrige)" if failed else f"GATE CRÉDITOS: ok ({len(used)} vídeos)")
    return 1 if failed else 0


if __name__ == "__main__":
    project.run_cli(main)
