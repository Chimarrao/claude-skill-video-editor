#!/usr/bin/env python3
"""Vídeos de stock no Telegram Drive. Roda no Mac, com o aplicativo aberto; o painel usa estes mesmos comandos.

Uso:
    sync_videos.py test                 testa a chave e a pasta, só com leituras
    sync_videos.py upload [NOME...]     envia os que faltam, ou só estes
    sync_videos.py check [NOME...]      confere o que está mesmo no Telegram
    sync_videos.py download NOME...     baixa para o Mac
    sync_videos.py free NOME...         apaga do Mac os que têm backup conferido

Tudo tenta de novo sozinho quando a API falha. Precisa de TELEGRAM_DRIVE_KEY no .env.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asset_store import video_cloud  # noqa: E402
from asset_store.stock_videos import VideoError  # noqa: E402
from asset_store.video_cloud import DriveError, TelegramDrive  # noqa: E402


def test_connection():
    """Mostra o que há na pasta.

    Returns:
        int: Sempre 0; um problema vira DriveError.
    """
    drive = TelegramDrive()
    files = drive.list_files()
    print(f"conexão ok: pasta {drive.folder}, com {len(files)} arquivo(s) e {sum(file['size'] for file in files) / 1e9:.2f} GB")
    return 0


def upload(names):
    """Envia vídeos.

    Args:
        names (list): Nomes; vazia envia todos os que faltam.

    Returns:
        int: 1 se algum não subiu.
    """
    failed = video_cloud.upload_videos(names)
    print(f"!! não subiram, tente de novo mais tarde: {', '.join(failed)}" if failed else "tudo enviado")
    return 1 if failed else 0


def check(names):
    """Confere vídeos e mostra o resultado.

    Args:
        names (list): Nomes; vazia confere todos.

    Returns:
        int: 1 se algum sumiu do Telegram.
    """
    result = video_cloud.check_videos(names)
    print(f"no Telegram: {len(result['found']) + len(result['adopted'])} · reencontrados: {len(result['adopted'])} · sumiram de lá: {len(result['missing'])}")
    for name in result["missing"]:
        print(f"!! {name} não está mais no Telegram")
    return 1 if result["missing"] else 0


def each(names, action):
    """Aplica uma ação a cada vídeo; um problema não interrompe os outros.

    Args:
        names (list): Nomes.
        action (Callable): Recebe o começo da linha e o nome, e devolve o texto do resultado.

    Returns:
        int: 1 se algum falhou.
    """
    failures = 0
    for number, name in enumerate(names, 1):
        label = f"[{number}/{len(names)}] {name}:"
        try:
            print(label, action(label, name), flush=True)
        except (DriveError, VideoError, OSError) as error:
            failures += 1
            print(f"{label} !! {error}", flush=True)
    print(f"prontos: {len(names) - failures} de {len(names)}")
    return 1 if failures else 0


def download(label, name):
    """Baixa um vídeo.

    Args:
        label (str): Começo da linha de progresso.
        name (str): Nome do vídeo.

    Returns:
        str: O resultado.
    """
    video_cloud.download_video(name, progress=video_cloud.progress_printer(label))
    return "está no Mac"


def free(_label, name):
    """Apaga um vídeo do Mac.

    Args:
        _label (str): Não é usado.
        name (str): Nome do vídeo.

    Returns:
        str: O resultado.
    """
    freed = video_cloud.free_video(name)
    return f"apagado do Mac, {freed / 1e6:.0f} MB livres" if freed else "apagado da biblioteca, mas o mesmo arquivo ainda existe em outra pasta do Mac"


def main(arguments=None):
    """Executa o comando.

    Args:
        arguments (Optional[list]): Argumentos; None usa os do programa.

    Returns:
        int: 0 se deu tudo certo, 1 se algo falhou.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("test", "upload", "check", "download", "free"))
    parser.add_argument("names", nargs="*", help="nomes dos vídeos")
    options = parser.parse_args(arguments)
    if options.command in ("download", "free") and not options.names:
        parser.error("diga os nomes dos vídeos")
    try:
        if options.command == "test":
            return test_connection()
        if options.command in ("upload", "check"):
            return {"upload": upload, "check": check}[options.command](options.names)
        return each(options.names, {"download": download, "free": free}[options.command])
    except DriveError as error:
        print("!!", error)
        return 1


if __name__ == "__main__":
    sys.exit(main())
