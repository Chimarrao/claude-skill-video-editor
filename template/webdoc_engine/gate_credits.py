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

# Nome do arquivo, título e formato da linha, do config.json
FORMAT = project.channel_config()["montagem"]["creditos"]
# Lista entregue ao usuário, que vai para a descrição do vídeo
CREDITS_FILE = project.VIDEO_DIR / FORMAT["arquivo"]
# Dados anotados no download
SOURCES_FILE = project.VIDEO_DIR / "Assets" / "fontes.tsv"
# ID do YouTube: 11 caracteres; vídeo próprio ou de banco tem outro nome e não leva link
YOUTUBE_ID = re.compile(r"[\w-]{11}")
# Endereço de um vídeo; o grupo é o ID
VIDEO_LINK = r"https?://(?:youtu\.be/|(?:www\.)?youtube\.com/watch\?v=)([\w-]{11})"


def used_videos(clips, sources):
    """IDs dos vídeos do YouTube usados no plano.

    Args:
        clips (list): Clipes do plano.
        sources (dict): ID do vídeo por letra.

    Returns:
        set: Os IDs originais.
    """
    return {video_id for video_id in (origins.original_id(sources[clip["src"]]) for clip in clips) if YOUTUBE_ID.fullmatch(video_id)}


def read_credits(text, templates=None):
    """Créditos já escritos.

    Args:
        text (str): Conteúdo do links_broll.txt.
        templates (Optional[tuple]): Formatos de linha aceitos; None aceita o do config.json e o "Canal — link", porque o formato
            pode ter mudado desde a última vez.

    Returns:
        dict: Canal por ID.
    """
    credits = {}
    for template in templates or ("{canal} — {link}", FORMAT["linha"]):
        pattern = re.escape(template).replace(re.escape("{canal}"), "(?P<channel>.+?)").replace(re.escape("{link}"), VIDEO_LINK.replace("([", "(?P<video>["))
        found = (re.search(pattern, line) for line in text.splitlines())
        credits.update({match["video"]: match["channel"].strip() for match in found if match})
    return credits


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
    lines = [FORMAT["linha"].replace("{canal}", channel).replace("{link}", f"https://youtu.be/{video_id}") for video_id, channel in sorted(credits.items(), key=lambda item: (item[1].lower(), item[0]))]
    return "\n".join([FORMAT["titulo"], "", *lines] if FORMAT["titulo"] else lines) + "\n"


def main():
    """Compara a lista com o plano; com --write, corrige.

    Returns:
        int: Código de saída do gate.
    """
    import blocks

    used = used_videos(project.read_json(project.ANIMATION_DIR / "plan.json")["clips"], blocks.SRC)
    text = CREDITS_FILE.read_text(encoding="utf8") if CREDITS_FILE.exists() else ""
    listed = read_credits(text)
    outdated = read_credits(text, (FORMAT["linha"],)) != listed or not text.startswith(FORMAT["titulo"])
    channels = {**(read_channels(SOURCES_FILE.read_text(encoding="utf8")) if SOURCES_FILE.exists() else {}), **listed}
    missing, extra = sorted(used - set(listed)), sorted(set(listed) - used)
    unknown = [video_id for video_id in missing if video_id not in channels]
    fixed = "--write" in sys.argv and not unknown
    if fixed and (missing or extra or outdated):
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
