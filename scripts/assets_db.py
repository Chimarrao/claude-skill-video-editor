#!/usr/bin/env python3
"""Linha de comando do banco de assets da skill (database/assets.db). O código fica em scripts/asset_store.

  sync [pasta...]            importa imagens novas (sem pasta: ./src/images) e espelha images/public
  list [filtro]              lista as imagens; o filtro aceita %
  export <filtro> [pasta]    copia as imagens para a pasta (padrão: src/images)
  externalize                tira as imagens de dentro de um banco antigo
  open                       abre o sqlite3
  transcript-save, transcript-find, transcript-list     transcrições já feitas
  video-register, video-list                            referência dos vídeos de apoio
  stock-list, stock-get, stock-add, stock-edit                biblioteca de vídeos de stock; stock-get baixa do Telegram se for preciso
  stock-covers                                          cria a capa e os quadros que faltam
  stock-import                                          converte e inclui a lista pendente (videos/stock/.imports/pending.json)
  stock-convert                                         converte vídeos pesados para H.264, sem mexer nos originais; se parar, continua de onde estava
  stock-remove                                          tira da biblioteca o que entrou por engano
  variant-save, variant-list, variant-choose, variant-export     variações de lista
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from asset_store import images, stock_convert, stock_videos, store, transcripts, variations, video_cloud, videos  # noqa: E402
from asset_store.images import bank_reference, compact_for_db, write_bank_file  # noqa: E402,F401  (usadas pelo painel)
from asset_store.store import connect  # noqa: E402,F401


def add_stock(options):
    """Inclui um vídeo na biblioteca de stock e mostra o resultado.

    Args:
        options (argparse.Namespace): Opções do comando stock-add.
    """
    details = {field: getattr(options, field) for field in stock_videos.EDITABLE if field != "subject"}
    video = stock_videos.add_video(options.file, options.subject, options.exception, options.name, **details)
    print(f"{video['name']} -> {video['file']}")


def convert_stock(options):
    """Converte vídeos pesados e avisa se faltou tempo.

    Args:
        options (argparse.Namespace): Opções do comando stock-convert.
    """
    if not stock_convert.convert_all(options.files, options.seconds):
        sys.exit(2)


def edit_stock(options):
    """Altera os dados de um vídeo; só muda o que foi informado.

    Args:
        options (argparse.Namespace): Opções do comando stock-edit.
    """
    stock_videos.edit_video(options.name, **{field: getattr(options, field) for field in stock_videos.EDITABLE if getattr(options, field) is not None})


def get_stock(options):
    """Garante um vídeo no Mac e mostra o caminho dele.

    Args:
        options (argparse.Namespace): Opções do comando stock-get.

    Returns:
        int: 0 se o vídeo está pronto; 2 se ainda está baixando, e é só rodar de novo.
    """
    path = video_cloud.fetch_video(options.name, options.wait)
    if path is None:
        print("ainda baixando: rode de novo para continuar esperando")
        return 2
    if options.to:
        target = Path(options.to) / path.name
        if not target.exists():
            stock_videos.place_file(path, target)
        path = target
    print(path)
    return 0


def remove_stock(options):
    """Tira um vídeo da biblioteca, depois de confirmado.

    Args:
        options (argparse.Namespace): Opções do comando stock-remove.

    Raises:
        VideoError: Se faltar a confirmação.
    """
    if not options.confirm:
        raise stock_videos.VideoError("isto apaga o arquivo e os dados de vez; para liberar espaço, use o painel. Se é mesmo engano, repita com --confirm")
    stock_videos.remove_video(options.name)


def build_parser():
    """Comandos e opções; cada comando guarda a função que o executa.

    Returns:
        argparse.ArgumentParser: O leitor de opções.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", metavar="comando")

    def command(name, run, *arguments):
        """Cria um comando com os argumentos dados.

        Args:
            name (str): Nome.
            run (Callable): Função executada.
            *arguments (tuple): Pares (opção, configuração).
        """
        added = commands.add_parser(name)
        added.set_defaults(run=run)
        for flags, options in arguments:
            added.add_argument(flags, **options)

    default_folders = [folder for folder in ("src/images",) if os.path.isdir(folder)]
    note = ("--note", {"default": ""})
    command("sync", lambda o: images.sync(o.folders or default_folders), ("folders", {"nargs": "*"}))
    command("list", lambda o: images.list_assets(o.filter), ("filter", {"nargs": "?", "default": "%"}))
    command("export", lambda o: images.export_assets(o.filter, o.folder), ("filter", {}), ("folder", {"nargs": "?", "default": "src/images"}))
    command("externalize", lambda o: images.externalize())
    command("open", lambda o: subprocess.run(["sqlite3", "-header", "-column", str(store.database_path())]).returncode)
    command(
        "transcript-save", lambda o: transcripts.save_transcript(o.json, o.audio, o.model, o.aligned, o.note),
        ("json", {}), ("audio", {}), ("--model", {"default": "large-v3"}), ("--aligned", {"action": "store_true"}), note,
    )
    command(
        "transcript-find", lambda o: transcripts.find_transcript(o.audio, o.output, o.only_aligned),
        ("audio", {}), ("--output", {"default": "transcription.json"}), ("--only-aligned", {"action": "store_true"}),
    )
    command("transcript-list", lambda o: transcripts.list_transcripts())
    command("video-register", lambda o: videos.register_video(o.file, o.category, o.note), ("file", {}), ("--category", {"default": "video_filler"}), note)
    command("video-list", lambda o: videos.list_videos(o.category), ("category", {"nargs": "?", "default": "%"}))
    details = [(f"--{field.replace('_', '-')}", {"default": None}) for field in stock_videos.EDITABLE if field != "subject"]
    command(
        "stock-add", add_stock, ("file", {}), ("--subject", {"required": True}), ("--name", {}),
        ("--exception", {"help": "por que aceitar um vídeo abaixo de Full HD"}), *details,
    )
    command("stock-convert", convert_stock, ("files", {"nargs": "+"}), ("--seconds", {"type": float, "default": float("inf"), "help": "tempo máximo; saída 2 = falta continuar"}))
    command("stock-covers", lambda o: print("sem imagem:", ", ".join(stock_videos.fill_covers()) or "nenhum"))
    command("stock-import", lambda o: sys.exit(stock_convert.import_pending()))
    command("stock-edit", edit_stock, ("name", {}), ("--subject", {}), *details)
    command("stock-list", lambda o: stock_videos.show_videos(o.text), ("text", {"nargs": "?", "default": ""}))
    command(
        "stock-get", get_stock, ("name", {}), ("--to", {"help": "põe também nesta pasta, como a Assets do vídeo"}),
        ("--wait", {"type": float, "default": 150, "help": "segundos de espera pelo painel"}),
    )
    command("stock-remove", remove_stock, ("name", {}), ("--confirm", {"action": "store_true"}))
    command("variant-save", lambda o: variations.save_variant(o.file, o.thumbs, o.origin), ("file", {}), ("--thumbs", {}), ("--origin", {"default": ""}))
    command("variant-list", lambda o: variations.list_variants())
    command("variant-choose", lambda o: variations.choose_variant(o.id, o.note), ("id", {}), note)
    command("variant-export", lambda o: variations.export_variant(o.names, o.output), ("names", {}), ("output", {"nargs": "?", "default": variations.DEFAULT_OUTPUT}))
    return parser


def main(arguments=None):
    """Executa o comando pedido; sem comando, mostra a ajuda (o sync grava no banco e só roda quando pedido). Devolve o código de saída.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: Código de saída.
    """
    options = build_parser().parse_args(arguments or sys.argv[1:] or ["--help"])
    try:
        return options.run(options) or 0
    except (stock_videos.VideoError, video_cloud.DriveError) as error:
        print(f"!! {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
