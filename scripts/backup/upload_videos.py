#!/usr/bin/env python3
"""Envia para o Telegram Drive os vídeos da biblioteca de stock que ainda não estão lá. Não apaga nem baixa nada.

Uso:
    upload_videos.py              só mostra o que falta
    upload_videos.py --check      testa a chave e a pasta, sem enviar nada
    upload_videos.py --send       envia
    upload_videos.py --send --only NOME

Roda no computador onde o Telegram Drive está aberto. Precisa de TELEGRAM_DRIVE_KEY no .env.
"""

import argparse
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]

from asset_store import stock_videos  # noqa: E402
from telegram_drive import DriveError, TelegramDrive  # noqa: E402


def pending_videos(only=None):
    """Vídeos que estão aqui e ainda não foram enviados.

    Args:
        only (Optional[str]): Limita a um vídeo.

    Returns:
        list: Linhas da biblioteca.
    """
    return [video for video in stock_videos.find_videos() if video["local"] and not video["remote_id"] and only in (None, video["name"])]


def send(drive, videos):
    """Envia os vídeos, um de cada vez.

    Args:
        drive (TelegramDrive): Acesso à pasta.
        videos (list): Linhas da biblioteca.

    Returns:
        int: Quantos falharam.
    """
    failures = 0
    already_there = {(file["name"], file["size"]): file["id"] for file in drive.list_files()}
    for number, video in enumerate(videos, 1):
        path = stock_videos.video_path(video)
        known = already_there.get((path.name, video["bytes"]))
        try:
            stock_videos.mark_uploaded(video["name"], known or drive.upload(path), drive.folder_id())
            print(f"[{number}/{len(videos)}] {path.name}: {'já estava lá' if known else 'enviado'}", flush=True)
        except DriveError as error:
            failures += 1
            print(f"[{number}/{len(videos)}] !! {path.name}: {error}", flush=True)
    return failures


def check_connection():
    """Testa o acesso ao Telegram Drive, só com leituras.

    Returns:
        int: 0 se a chave e a pasta funcionam, 1 se não.
    """
    try:
        drive = TelegramDrive()
        files = drive.list_files()
    except DriveError as error:
        print("!!", error)
        return 1
    print(f"conexão ok: pasta {drive.folder}, com {len(files)} arquivo(s) e {sum(file['size'] for file in files) / 1e9:.2f} GB")
    return 0


def main(arguments=None):
    """Mostra ou envia o que falta.

    Args:
        arguments (Optional[list]): Argumentos; None usa os do programa.

    Returns:
        int: 0 se deu tudo certo, 1 se algo falhou.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--send", action="store_true", help="envia de verdade")
    parser.add_argument("--only", help="nome de um vídeo")
    parser.add_argument("--check", action="store_true", help="testa a conexão, sem enviar nada")
    options = parser.parse_args(arguments)
    if options.check:
        return check_connection()
    videos = pending_videos(options.only)
    print(f"faltam {len(videos)} vídeo(s), {sum(video['bytes'] for video in videos) / 1e9:.2f} GB")
    if not options.send or not videos:
        for video in videos:
            print(f"  {video['name']} ({video['bytes'] / 1e6:.0f} MB)")
        return 0
    try:
        return 1 if send(TelegramDrive(), videos) else 0
    except DriveError as error:
        print("!!", error)
        return 1


if __name__ == "__main__":
    sys.exit(main())
