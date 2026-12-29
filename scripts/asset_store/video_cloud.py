"""Vídeos de stock no Telegram: enviar, conferir, baixar de volta e liberar espaço no Mac.

O Telegram Drive só atende programas do próprio Mac. Quando a skill roda numa máquina virtual, ela deixa um pedido em videos/stock/.requests, e o painel,
que roda no Mac, baixa o vídeo para a pasta que os dois enxergam.
"""

import fcntl
import json
import os
import sys
import time
import urllib.parse
from pathlib import Path

from asset_store import stock_videos, store

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backup"))

from telegram_drive import DriveError, TelegramDrive  # noqa: E402
from upload_meter import NettopWatch, UploadProgress, baseline_rate, listener_pid  # noqa: E402

# Pedidos de download feitos por quem não alcança o Telegram Drive
REQUESTS = ".requests"
# Voltas do envio em lote: o que falhou é tentado de novo depois dos outros
ROUNDS = 3
# Segundos sem ninguém pegar o pedido até avisar que o painel está fechado
UNCLAIMED = 15
# Segundos sem novidade até considerar que o painel fechou no meio de um download; as novas tentativas levam até uns 3 minutos
STALLED = 300
# Downloads refeitos quando o conteúdo não confere
MAX_CORRUPTED = 2


def progress_printer(label):
    """Cria uma função que mostra o progresso de 10 em 10%.

    Args:
        label (str): Começo da linha.

    Returns:
        Callable: Recebe a fração, de 0 a 1.
    """
    shown = [0]

    def show(fraction):
        """Mostra a porcentagem, se ela mudou de dezena.

        Args:
            fraction (float): Progresso, de 0 a 1.
        """
        step = int(fraction * 10)
        if step != shown[0]:
            shown[0] = step
            print(f"{label} {step * 10}%", flush=True)

    return show


# ---------- envio ----------
def upload_videos(names=None, drive=None):
    """Envia vídeos em lote, um de cada vez. O que falhar volta para o fim da fila.

    Args:
        names (Optional[list]): Nomes; sem eles, todos os que ainda não estão lá.
        drive (Optional[TelegramDrive]): Acesso à pasta.

    Returns:
        list: Nomes que não subiram.
    """
    pending = [video for video in stock_videos.find_videos() if video["state"] == "local" and (not names or video["name"] in names)]
    # os menores primeiro: com a conta limitada, são os que têm mais chance de passar
    pending.sort(key=lambda video: video["bytes"])
    print(f"enviar {len(pending)} vídeo(s), {sum(video['bytes'] for video in pending) / 1e9:.2f} GB", flush=True)
    if not pending:
        return []
    drive = drive or TelegramDrive()
    progress, watch = UploadProgress(store.ROOT / stock_videos.FOLDER), None
    progress.begin(pending)
    try:
        pid = listener_pid(urllib.parse.urlparse(drive.url).port)
        if pid:
            progress.set_rate(baseline_rate(pid))
            watch = NettopWatch(pid, progress.network)
            watch.start()
        else:
            progress.unmeasured()
        drive.on_wait = progress.pause
        already_there = {(file["name"], file["size"]): file["id"] for file in drive.list_files()}
        total, sent = len(pending), 0
        for turn in range(1, ROUNDS + 1):
            failed = []
            for video in pending:
                path, label = stock_videos.video_path(video), f"[{sent + 1}/{total}] {video['name']}:"
                progress.start_file(video["name"], video["bytes"])
                try:
                    known = already_there.get((path.name, video["bytes"]))
                    printer = progress_printer(label)
                    started = time.time()

                    def both(fraction, printer=printer):
                        """Mostra a entrega local e avisa o medidor.

                        Args:
                            fraction (float): Fração lida do disco.
                            printer (Callable): O que imprime as dezenas no log.
                        """
                        printer(fraction)
                        progress.local(fraction)

                    file_id = known or drive.upload(path, progress=both)
                    stock_videos.mark_uploaded(video["name"], file_id, drive.folder_id())
                    progress.file_done(video["bytes"], 0 if known else time.time() - started)
                except (DriveError, OSError) as error:
                    failed.append(video)
                    print(f"{label} falhou nesta volta: {error}", flush=True)
                    continue
                sent += 1
                print(f"{label} {'já estava lá' if known else 'enviado'}", flush=True)
            pending = failed
            if not pending:
                break
            print(f"volta {turn} de {ROUNDS}: faltam {len(pending)}", flush=True)
        return [video["name"] for video in pending]
    finally:
        if watch:
            watch.close()
        progress.finish(len(pending))


# ---------- conferência ----------
def check_videos(names=None, drive=None):
    """Confere no Telegram quais vídeos estão mesmo lá e corrige os dados daqui.

    Args:
        names (Optional[list]): Nomes; sem eles, todos.
        drive (Optional[TelegramDrive]): Acesso à pasta.

    Returns:
        dict: Listas de nomes em found, adopted (estava lá sem registro) e missing (sumiu de lá).
    """
    drive, result = drive or TelegramDrive(), {"found": [], "adopted": [], "missing": []}
    files = drive.list_files()
    by_id, by_content = {file["id"]: file for file in files}, {(file["name"], file["size"]): file["id"] for file in files}
    for video in stock_videos.find_videos():
        if names and video["name"] not in names:
            continue
        content = (Path(video["file"]).name, video["bytes"])
        # a lista às vezes vem com falhas: antes de dizer que sumiu, pergunta pelo arquivo
        stored = (by_id.get(video["remote_id"]) or drive.get(video["remote_id"], video["remote_folder"])) if video["remote_id"] else None
        if is_whole(video, stored):
            stock_videos.update(video["name"], {"checked": time.strftime("%Y-%m-%d %H:%M"), "lost": None})
            result["found"].append(video["name"])
        elif content in by_content:
            stock_videos.mark_uploaded(video["name"], by_content[content], drive.folder_id())
            result["adopted"].append(video["name"])
        elif video["remote_id"]:
            stock_videos.update(video["name"], {"lost": time.strftime("%Y-%m-%d %H:%M")})
            result["missing"].append(video["name"])
    return result


def is_whole(video, stored):
    """Diz se a cópia do Telegram é do tamanho certo.

    Args:
        video (Mapping): Linha da biblioteca.
        stored (Optional[dict]): Dados do arquivo no Telegram Drive.

    Returns:
        bool: True se ela existe e está inteira.
    """
    return bool(stored) and (stored["size"] == video["bytes"] or bool(stored.get("encrypted")) and stored["size"] > video["bytes"])


# ---------- espaço no Mac ----------
def free_video(name, drive=None):
    """Apaga o arquivo do Mac, só depois de confirmar na hora que a cópia do Telegram existe e está inteira.

    Args:
        name (str): Nome do vídeo.
        drive (Optional[TelegramDrive]): Acesso à pasta.

    Returns:
        int: Bytes liberados; 0 se o mesmo arquivo ainda existe em outra pasta.

    Raises:
        VideoError: Se não houver um backup confiável.
    """
    video = stock_videos.get_video(name)
    path = stock_videos.video_path(video)
    if not path.exists():
        raise stock_videos.VideoError(f"{name} já não está no Mac")
    if not video["remote_id"] or video["lost"]:
        raise stock_videos.VideoError(f"{name} não tem backup no Telegram: não foi apagado")
    if path.stat().st_size != video["bytes"]:
        raise stock_videos.VideoError(f"{name} mudou desde que entrou na biblioteca: não foi apagado")
    if not is_whole(video, (drive or TelegramDrive()).get(video["remote_id"], video["remote_folder"])):
        stock_videos.update(name, {"lost": time.strftime("%Y-%m-%d %H:%M")})
        raise stock_videos.VideoError(f"o backup de {name} não está mais no Telegram: não foi apagado")
    is_only_copy = path.stat().st_nlink == 1
    path.unlink()
    return video["bytes"] if is_only_copy else 0


# ---------- download ----------
def download_video(name, drive=None, progress=None):
    """Baixa um vídeo do Telegram para o lugar dele na biblioteca.

    Args:
        name (str): Nome do vídeo.
        drive (Optional[TelegramDrive]): Acesso à pasta.
        progress (Optional[Callable]): Recebe a fração baixada, de 0 a 1.

    Returns:
        Path: O arquivo, com o conteúdo conferido.

    Raises:
        VideoError: Se ele não estiver no Telegram, ou se vier estragado.
        DriveError: Se o Telegram Drive falhar em todas as tentativas.
    """
    video = stock_videos.get_video(name)
    path = stock_videos.video_path(video)
    if path.exists():
        return path
    if not video["remote_id"]:
        raise stock_videos.VideoError(f"{name} não está no Mac nem no Telegram")
    drive = drive or TelegramDrive()
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f".{path.name}.part")
    with path.with_name(f".{path.name}.lock").open("w") as lock:
        # dois programas podem pedir o mesmo vídeo: o segundo espera e aproveita
        fcntl.flock(lock, fcntl.LOCK_EX)
        for _ in range(MAX_CORRUPTED):
            if path.exists():
                break
            drive.download(video["remote_id"], video["remote_folder"], partial, video["bytes"], progress)
            if store.file_hash(partial, "sha256") == video["sha256"]:
                os.replace(partial, path)
            else:
                partial.unlink()
                print(f"   {name} veio diferente do original: baixando de novo", flush=True)
    Path(lock.name).unlink(missing_ok=True)
    if not path.exists():
        raise stock_videos.VideoError(f"{name} veio do Telegram diferente do original")
    if not stock_videos.preview_path(name).exists():
        stock_videos.make_preview(name, path, video["duration"])
    return path


def fetch_video(name, wait=150):
    """Garante o vídeo no Mac: devolve o arquivo se já estiver, senão baixa ou pede ao painel que baixe.

    Args:
        name (str): Nome do vídeo.
        wait (float): Quanto esperar pelo painel, em segundos.

    Returns:
        Optional[Path]: O arquivo, ou None se o painel ainda está baixando.

    Raises:
        VideoError: Se o vídeo não existir ou se o painel não conseguir baixar.
    """
    video = stock_videos.get_video(name)
    path = stock_videos.video_path(video)
    if path.exists():
        return path
    if not video["remote_id"]:
        raise stock_videos.VideoError(f"{name} não está no Mac nem no Telegram")
    drive = open_drive()
    if drive:
        return download_video(name, drive, progress_printer(f"{name}:"))
    return wait_for_panel(name, path, wait)


def open_drive():
    """Acesso ao Telegram Drive, se ele puder ser alcançado daqui.

    Returns:
        Optional[TelegramDrive]: O acesso, ou None.
    """
    try:
        drive = TelegramDrive()
    except DriveError:
        return None
    return drive if drive.is_open() else None


# ---------- pedidos ao painel ----------
def request_file(name):
    """Arquivo do pedido de um vídeo.

    Args:
        name (str): Nome do vídeo.

    Returns:
        Path: O caminho.
    """
    return store.ROOT / stock_videos.FOLDER / REQUESTS / f"{name}.json"


def write_request(name, state, detail=""):
    """Grava a situação de um pedido.

    Args:
        name (str): Nome do vídeo.
        state (str): waiting, downloading ou error.
        detail (str): Porcentagem ou mensagem de erro.
    """
    target = request_file(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps({"state": state, "detail": detail}), encoding="utf8")
    os.replace(temporary, target)


def read_request(name):
    """Situação de um pedido.

    Args:
        name (str): Nome do vídeo.

    Returns:
        dict: state e detail; vazio se não houver pedido.
    """
    try:
        return json.loads(request_file(name).read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


def panel_is_working():
    """Diz se o painel está baixando algum vídeo, este ou outro.

    Returns:
        bool: True se há um download com novidade recente.
    """
    files = request_file("x").parent.glob("*.json")
    return any(read_request(file.stem).get("state") == "downloading" and time.time() - file.stat().st_mtime < STALLED for file in files)


def wait_for_panel(name, path, wait):
    """Pede o vídeo ao painel e espera.

    Args:
        name (str): Nome do vídeo.
        path (Path): Onde ele vai aparecer.
        wait (float): Limite de espera, em segundos.

    Returns:
        Optional[Path]: O arquivo, ou None se ainda está baixando.

    Raises:
        VideoError: Se o painel estiver fechado ou não conseguir baixar.
    """
    # um download sem novidade é de um painel que fechou no meio: refaz o pedido, e ele continua de onde parou
    if read_request(name).get("state") != "downloading" or not panel_is_working():
        write_request(name, "waiting")
    started, shown = time.time(), None
    while time.time() - started < wait:
        if path.exists():
            return path
        request = read_request(name)
        if request.get("state") == "error":
            request_file(name).unlink(missing_ok=True)
            raise stock_videos.VideoError(f"o painel não conseguiu baixar {name}: {request['detail']}")
        if request.get("state") == "waiting" and time.time() - started > UNCLAIMED and not panel_is_working():
            raise stock_videos.VideoError(f"{name} está só no Telegram. Abra o painel e o Telegram Drive no Mac: o download começa sozinho; depois, rode de novo")
        if request.get("detail") and request["detail"] != shown:
            shown = request["detail"]
            print(f"{name}: o painel está baixando {shown}", flush=True)
        time.sleep(1)
    return None


def serve_requests():
    """Atende os pedidos de download que estiverem esperando. É chamada pelo painel, de tempos em tempos.

    Returns:
        int: Quantos pedidos foram atendidos.
    """
    folder, served = store.ROOT / stock_videos.FOLDER / REQUESTS, 0
    for file in sorted(folder.glob("*.json")) if folder.exists() else []:
        name = file.stem
        # um pedido em downloading aqui é de um painel que fechou no meio: continua de onde parou
        if read_request(name).get("state") not in ("waiting", "downloading"):
            continue
        write_request(name, "downloading", "0%")
        try:
            download_video(name, progress=lambda fraction, name=name: write_percent(name, fraction))
            file.unlink(missing_ok=True)
            served += 1
        except (DriveError, stock_videos.VideoError, OSError) as error:
            write_request(name, "error", str(error))
    return served


def write_percent(name, fraction):
    """Atualiza a porcentagem de um pedido, quando ela muda.

    Args:
        name (str): Nome do vídeo.
        fraction (float): Progresso, de 0 a 1.
    """
    percent = f"{int(fraction * 100)}%"
    if read_request(name).get("detail") != percent:
        write_request(name, "downloading", percent)
