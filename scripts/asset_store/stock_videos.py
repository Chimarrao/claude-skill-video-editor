"""Biblioteca de vídeos de stock: os arquivos ficam em videos/stock, fora do git, e os dados no banco."""

import io
import json
import os
import re
import shutil
import subprocess
import time
import unicodedata
from pathlib import Path

from asset_store import store
from common.settings import TELEGRAM_MAX_BYTES

# Pasta dos vídeos, a partir da raiz da skill
FOLDER = "videos/stock"
# Extensões aceitas
EXTENSIONS = (".mp4", ".mov", ".m4v", ".webm", ".mkv")
# Menor lado aceito sem justificativa: Full HD, em pé ou deitado
MIN_SIDE = 1080
# Colunas da tabela, na ordem de criação
COLUMNS = {
    "name": "TEXT PRIMARY KEY", "file": "TEXT", "title": "TEXT", "subject": "TEXT", "description": "TEXT", "tags": "TEXT", "source": "TEXT", "source_url": "TEXT", "artist": "TEXT", "license": "TEXT",
    "duration": "REAL", "width": "INTEGER", "height": "INTEGER", "fps": "REAL", "codec": "TEXT", "bytes": "INTEGER", "sha256": "TEXT", "added": "TEXT",
    "original_sha256": "TEXT",  # hash do arquivo antes da conversão
    "exception": "TEXT",  # por que entrou abaixo de Full HD
    "remote_id": "INTEGER", "remote_folder": "INTEGER", "uploaded": "TEXT",
    "checked": "TEXT",  # última vez que a cópia do Telegram foi conferida
    "lost": "TEXT",  # quando se percebeu que ela sumiu de lá
}
# Colunas que podem ser alteradas à mão
EDITABLE = ("title", "subject", "description", "tags", "source", "source_url", "artist", "license")
# Texto de cada situação
PLACES = {"both": "no Mac e no Telegram", "local": "só no Mac", "cloud": "só no Telegram (stock-get baixa)", "lost": "SUMIU"}
# Largura da miniatura
THUMB_WIDTH = 480
# Quadros que passam no painel com o mouse em cima, espalhados pelo vídeo
FRAMES = 8
# Altura deles: 720p, para poupar espaço
FRAME_HEIGHT = 720
# Prévia leve, que toca no navegador e fica no Mac mesmo quando o vídeo está só no Telegram
PREVIEW_OPTIONS = ("-map", "0:v:0", "-write_tmcd", "0", "-vf", "scale=854:-2,fps=24", "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-pix_fmt", "yuv420p", "-movflags", "+faststart")


class VideoError(Exception):
    """O vídeo não pode entrar na biblioteca."""


def connect():
    """Abre o banco com a tabela de vídeos de stock.

    Returns:
        sqlite3.Connection: Conexão cujas linhas aceitam o nome da coluna.
    """
    import sqlite3

    connection = store.connect()
    connection.execute("PRAGMA busy_timeout = 30000")
    connection.execute(f"CREATE TABLE IF NOT EXISTS stock_videos({', '.join(f'{name} {kind}' for name, kind in COLUMNS.items())})")
    existing = {row[1] for row in connection.execute("PRAGMA table_info(stock_videos)")}
    for name, kind in COLUMNS.items():
        if name not in existing:
            connection.execute(f"ALTER TABLE stock_videos ADD COLUMN {name} {kind}")
    connection.row_factory = sqlite3.Row
    return connection


def slug(text):
    """Transforma um texto em nome de arquivo.

    Args:
        text (str): Qualquer texto.

    Returns:
        str: Só letras minúsculas sem acento, números e _.
    """
    plain = "".join(char for char in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(char) != "Mn")
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")


def read_details(path):
    """Lê os dados técnicos de um vídeo.

    Args:
        path (Path): O arquivo.

    Returns:
        dict: duration, width, height, fps e codec.

    Raises:
        VideoError: Se o arquivo não for um vídeo inteiro.
    """
    fields = "stream=width,height,avg_frame_rate,codec_name:format=duration"
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", fields, "-of", "json", str(path)]
    answer = subprocess.run(command, capture_output=True, text=True)
    try:
        details = json.loads(answer.stdout)
        stream, duration = details["streams"][0], float(details["format"]["duration"])
        frames, seconds = map(float, stream["avg_frame_rate"].split("/"))
    except (ValueError, KeyError, IndexError) as error:
        raise VideoError(f"{Path(path).name} não é um vídeo que dê para ler") from error
    if duration <= 0:
        raise VideoError(f"{Path(path).name} está vazio")
    return {"duration": round(duration, 3), "width": stream["width"], "height": stream["height"], "fps": round(frames / seconds, 3) if seconds else None, "codec": stream["codec_name"]}


def video_path(video):
    """Arquivo de um vídeo.

    Args:
        video (Mapping): Linha da tabela.

    Returns:
        Path: Caminho completo; o arquivo pode não estar mais aqui.
    """
    return store.ROOT / video["file"]


def thumb_path(name):
    """Miniatura de um vídeo.

    Args:
        name (str): Nome do vídeo.

    Returns:
        Path: Caminho da imagem.
    """
    return store.ROOT / FOLDER / ".thumbs" / f"{name}.jpg"


def preview_path(name):
    """Prévia leve de um vídeo.

    Args:
        name (str): Nome do vídeo.

    Returns:
        Path: Caminho do vídeo pequeno.
    """
    return store.ROOT / FOLDER / ".previews" / f"{name}.mp4"


def frame_path(name, number):
    """Um dos quadros mostrados com o mouse em cima.

    Args:
        name (str): Nome do vídeo.
        number (int): Quadro, de 1 a FRAMES.

    Returns:
        Path: Caminho da imagem.
    """
    return store.ROOT / FOLDER / ".frames" / name / f"{number}.webp"


def make_frames(name, source, duration):
    """Grava os quadros de 720p do vídeo.

    Args:
        name (str): Nome do vídeo.
        source (Path): O arquivo, ou a prévia dele.
        duration (float): Duração, em segundos.
    """
    from PIL import Image

    frame_path(name, 1).parent.mkdir(parents=True, exist_ok=True)
    for number in range(1, FRAMES + 1):
        # até 90%: perto do fim pode não haver mais quadro
        moment = 0.9 * duration * (number - 0.5) / FRAMES
        size = f"scale=-2:'min({FRAME_HEIGHT},ih)'"
        command = ["ffmpeg", "-v", "error", "-ss", f"{moment:.3f}", "-i", str(source), "-frames:v", "1", "-vf", size, "-f", "image2pipe", "-c:v", "png", "-"]
        picture = subprocess.run(command, check=True, capture_output=True).stdout
        Image.open(io.BytesIO(picture)).convert("RGB").save(frame_path(name, number), quality=70, method=4)


def fill_covers():
    """Cria a capa e os quadros que faltam, inclusive de vídeos que estão só no Telegram, a partir da prévia.

    Returns:
        list: Nomes que continuam sem imagem, por não haver de onde tirar.
    """
    missing = []
    for video in find_videos():
        name = video["name"]
        if thumb_path(name).exists() and preview_path(name).exists() and frame_path(name, FRAMES).exists():
            continue
        source = video_path(video)
        if source.exists() and not (thumb_path(name).exists() and preview_path(name).exists()):
            make_preview(name, source, video["duration"])
        source = source if source.exists() else preview_path(name)
        if not source.exists():
            missing.append(name)
            continue
        make_frames(name, source, video["duration"])
        print(f"capa pronta: {name}", flush=True)
    return missing


def make_preview(name, source, duration):
    """Grava a miniatura, tirada de um terço do vídeo, e a prévia leve.

    Args:
        name (str): Nome do vídeo.
        source (Path): O arquivo.
        duration (float): Duração, em segundos.
    """
    target, preview = thumb_path(name), preview_path(name)
    for path in (target, preview):
        path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(duration / 3), "-i", str(source), "-frames:v", "1", "-vf", f"scale={THUMB_WIDTH}:-2", str(target)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), *PREVIEW_OPTIONS, str(preview)], check=True)


def place_file(source, target):
    """Põe o arquivo na biblioteca sem gastar espaço em dobro, quando o disco permite.

    Args:
        source (Path): Arquivo de origem, que continua onde está.
        target (Path): Destino.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)


def free_name(connection, wanted):
    """Primeiro nome livre.

    Args:
        connection (sqlite3.Connection): Banco.
        wanted (str): Nome desejado.

    Returns:
        str: O nome, com _2, _3... se já existir.
    """
    used, name, number = {row["name"] for row in connection.execute("SELECT name FROM stock_videos")}, wanted, 1
    while name in used:
        number += 1
        name = f"{wanted}_{number}"
    return name


def check_size(name, size):
    """Recusa o vídeo que não caberia no Telegram.

    Args:
        name (str): Nome do arquivo, para a mensagem.
        size (int): Tamanho, em bytes.

    Raises:
        VideoError: Se passar do limite.
    """
    if size > TELEGRAM_MAX_BYTES:
        raise VideoError(f"{name} tem {size / 1e9:.2f} GB: o limite é de 2 GB por vídeo. Converta antes com stock-convert")


def find_twin(digest, connection=None):
    """Procura o mesmo conteúdo na biblioteca, convertido ou não.

    Args:
        digest (str): Hash sha256 de um arquivo.
        connection (Optional[sqlite3.Connection]): Banco já aberto.

    Returns:
        Optional[str]: Nome do vídeo, ou None.
    """
    found = (connection or connect()).execute("SELECT name FROM stock_videos WHERE ? IN (sha256, original_sha256)", (digest,)).fetchone()
    return found["name"] if found else None


def add_video(path, subject, exception=None, name=None, original_sha256=None, **details):
    """Inclui um vídeo na biblioteca.

    Args:
        path (Path): Arquivo de origem.
        subject (str): Assunto, que vira a pasta.
        exception (Optional[str]): Por que aceitar um vídeo abaixo de Full HD.
        name (Optional[str]): Nome; sem ele, o do arquivo.
        original_sha256 (Optional[str]): Hash do arquivo antes da conversão, para o original não entrar de novo.
        **details: Outros dados de EDITABLE, como source_url, license e tags.

    Returns:
        dict: A linha gravada.

    Raises:
        VideoError: Se o vídeo for ilegível, repetido, pesado ou pequeno demais, ou de formato desconhecido.
    """
    original, subject = Path(path), slug(subject)
    if original.suffix.lower() not in EXTENSIONS:
        raise VideoError(f"formato não aceito: {original.suffix or original.name}")
    if not subject:
        raise VideoError("falta o assunto")
    unknown = set(details) - set(EDITABLE)
    if unknown:
        raise VideoError(f"dados desconhecidos: {', '.join(sorted(unknown))}")
    check_size(original.name, original.stat().st_size)
    technical = read_details(original)
    if min(technical["width"], technical["height"]) < MIN_SIDE and not exception:
        raise VideoError(f"{original.name} tem {technical['width']}×{technical['height']}: abaixo de Full HD só entra com justificativa")
    digest, connection = store.file_hash(original, "sha256"), connect()
    twin = find_twin(digest, connection) or (original_sha256 and find_twin(original_sha256, connection))
    if twin:
        raise VideoError(f"{original.name} já está na biblioteca: {twin}")
    name = free_name(connection, slug(name or original.stem) or subject)
    file = f"{FOLDER}/{subject}/{name}{original.suffix.lower()}"
    place_file(original, store.ROOT / file)
    make_preview(name, original, technical["duration"])
    make_frames(name, original, technical["duration"])
    row = {"name": name, "file": file, **details, **technical, "bytes": original.stat().st_size, "sha256": digest, "original_sha256": original_sha256, "added": time.strftime("%Y-%m-%d %H:%M"), "exception": exception}
    row["subject"] = subject
    store.insert(connection, "stock_videos", row)
    connection.commit()
    return row


def get_video(name):
    """Dados de um vídeo.

    Args:
        name (str): Nome.

    Returns:
        dict: A linha.

    Raises:
        VideoError: Se ele não existir.
    """
    row = connect().execute("SELECT * FROM stock_videos WHERE name=?", (name,)).fetchone()
    if not row:
        raise VideoError(f"vídeo não encontrado: {name}")
    return dict(row)


def state_of(video):
    """Onde o vídeo está.

    Args:
        video (Mapping): Linha da tabela.

    Returns:
        str: both, no Mac e no Telegram; local, só no Mac; cloud, só no Telegram; ou lost, em lugar nenhum.
    """
    is_here, is_there = video_path(video).exists(), bool(video["remote_id"]) and not video["lost"]
    return {(True, True): "both", (True, False): "local", (False, True): "cloud", (False, False): "lost"}[is_here, is_there]


def find_videos(text="", subject=""):
    """Procura vídeos.

    Args:
        text (str): Palavras que devem aparecer nos dados, em qualquer ordem.
        subject (str): Assunto exato.

    Returns:
        list: Linhas em ordem de assunto e nome, com state, de state_of.
    """
    found = []
    for row in connect().execute("SELECT * FROM stock_videos ORDER BY subject, name"):
        video = dict(row)
        searchable = slug(" ".join(str(video[key] or "") for key in ("name", *EDITABLE)))
        if (not subject or video["subject"] == subject) and all(slug(word) in searchable for word in text.split()):
            found.append({**video, "state": state_of(video)})
    return found


def edit_video(name, **changes):
    """Altera os dados de um vídeo. O arquivo fica onde está.

    Args:
        name (str): Nome do vídeo.
        **changes: Campos de EDITABLE.

    Returns:
        dict: A linha depois da mudança.
    """
    get_video(name)
    changes = {key: value for key, value in changes.items() if key in EDITABLE}
    if "subject" in changes:
        changes["subject"] = slug(changes["subject"])
        if not changes["subject"]:
            raise VideoError("falta o assunto")
    update(name, changes)
    return get_video(name)


def update(name, values):
    """Grava campos de um vídeo.

    Args:
        name (str): Nome do vídeo.
        values (dict): Valores por coluna.
    """
    if values:
        connection = connect()
        connection.execute(f"UPDATE stock_videos SET {', '.join(f'{key}=?' for key in values)} WHERE name=?", (*values.values(), name))
        connection.commit()


def mark_uploaded(name, remote_id, folder_id):
    """Anota que o vídeo está no Telegram Drive.

    Args:
        name (str): Nome do vídeo.
        remote_id (int): Número do arquivo lá.
        folder_id (int): Número da pasta de lá.
    """
    moment = time.strftime("%Y-%m-%d %H:%M")
    update(name, {"remote_id": remote_id, "remote_folder": folder_id, "uploaded": moment, "checked": moment, "lost": None})


def remove_video(name):
    """Tira o vídeo da biblioteca: arquivo, miniatura e dados. Só para o que entrou por engano.

    Args:
        name (str): Nome do vídeo.
    """
    video = get_video(name)
    video_path(video).unlink(missing_ok=True)
    thumb_path(name).unlink(missing_ok=True)
    preview_path(name).unlink(missing_ok=True)
    shutil.rmtree(frame_path(name, 1).parent, ignore_errors=True)
    connection = connect()
    connection.execute("DELETE FROM stock_videos WHERE name=?", (name,))
    connection.commit()


def show_videos(text=""):
    """Mostra os vídeos que combinam com a busca.

    Args:
        text (str): Palavras procuradas.
    """
    for video in find_videos(text):
        place = PLACES[video["state"]]
        print(f"{video['name']} · {video['title'] or 'sem título'} · {video['subject']} · {video['width']}×{video['height']} · {video['duration']:.1f} s · {place} · {video['file']}")
