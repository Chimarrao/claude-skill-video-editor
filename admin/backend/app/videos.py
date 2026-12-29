"""Biblioteca de vídeos de stock: lista, miniatura, reprodução, inclusão e edição. O que envolve o Telegram roda como tarefa (jobs.py)."""

import json
import shutil
import tempfile
import time
from pathlib import Path

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from . import audit, auth, config
from asset_store import stock_convert, stock_videos, video_cloud
from common.settings import TELEGRAM_MAX_BYTES

router = APIRouter(prefix="/api/videos", tags=["videos"])
# Segundos entre as olhadas nos pedidos da skill
REQUEST_INTERVAL = 2


def find_or_404(name: str) -> dict:
    """Busca um vídeo.

    Args:
        name (str): Nome do vídeo.

    Returns:
        dict: Os dados dele.

    Raises:
        HTTPException: 404 se ele não existir.
    """
    try:
        return stock_videos.get_video(name)
    except stock_videos.VideoError as error:
        raise HTTPException(404, str(error)) from error


@router.get("")
def list_videos(q: str = "", subject: str = "", state: str = "", sort: str = "bytes", user=Depends(auth.current_user)):
    """Vídeos que combinam com os filtros.

    Args:
        q (str): Palavras procuradas.
        subject (str): Assunto exato.
        state (str): Situação, como em stock_videos.state_of.
        sort (str): Campo da ordem: name, ou bytes, duration e added, do maior para o menor.
        user (dict): Usuário conectado.

    Returns:
        dict: items, subjects (todos os assuntos), frames (quadros por vídeo), pending (vídeos esperando conversão), max_bytes (limite por vídeo) e totals, com quantidade e bytes de cada situação da biblioteca inteira.
    """
    library = stock_videos.find_videos()
    totals = {name: dict(count=0, bytes=0) for name in stock_videos.PLACES}
    for video in library:
        totals[video["state"]]["count"] += 1
        totals[video["state"]]["bytes"] += video["bytes"]
    found = [video for video in stock_videos.find_videos(q, subject) if state in ("", video["state"])]
    field = sort if sort in ("name", "duration", "added") else "bytes"
    found.sort(key=lambda video: video[field], reverse=field != "name")
    return dict(items=found, subjects=sorted({video["subject"] for video in library}), totals=totals, frames=stock_videos.FRAMES, pending=len(stock_convert.read_pending()), max_bytes=TELEGRAM_MAX_BYTES)


@router.get("/upload-progress")
def upload_progress(user=Depends(auth.current_user)):
    """Progresso do envio ao Telegram, gravado pelo próprio envio.

    Returns:
        dict: O estado; idle quando não há envio.
    """
    folder = config.SKILL_ROOT / "videos" / "stock" / ".upload.json"
    try:
        return json.loads(folder.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {"status": "idle"}


@router.get("/{name}/thumb")
def thumb(name: str, user=Depends(auth.current_user)):
    """Miniatura de um vídeo.

    Args:
        name (str): Nome.
        user (dict): Usuário conectado.

    Returns:
        FileResponse: A imagem.
    """
    find_or_404(name)
    path = stock_videos.thumb_path(name)
    if not path.exists():
        path = stock_videos.frame_path(name, 3)
    if not path.exists():
        raise HTTPException(404, "Sem miniatura")
    return FileResponse(path)


@router.get("/{name}/frame/{number}")
def frame(name: str, number: int, user=Depends(auth.current_user)):
    """Um dos quadros que passam com o mouse em cima.

    Args:
        name (str): Nome do vídeo.
        number (int): Quadro, a partir de 1.
        user (dict): Usuário conectado.

    Returns:
        FileResponse: A imagem.
    """
    find_or_404(name)
    path = stock_videos.frame_path(name, number)
    if not path.exists():
        raise HTTPException(404, "Sem esse quadro")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})


@router.get("/{name}/preview")
def preview(name: str, user=Depends(auth.current_user)):
    """Prévia leve, que existe mesmo quando o vídeo está só no Telegram.

    Args:
        name (str): Nome do vídeo.
        user (dict): Usuário conectado.

    Returns:
        FileResponse: O vídeo pequeno.
    """
    find_or_404(name)
    path = stock_videos.preview_path(name)
    if not path.exists():
        raise HTTPException(404, "Sem prévia")
    return FileResponse(path)


@router.get("/{name}/file")
def file(name: str, user=Depends(auth.current_user)):
    """O vídeo, para assistir no navegador.

    Args:
        name (str): Nome.
        user (dict): Usuário conectado.

    Returns:
        FileResponse: O vídeo.
    """
    path = stock_videos.video_path(find_or_404(name))
    if not path.exists() or not config.inside(path, config.SKILL_ROOT / stock_videos.FOLDER):
        raise HTTPException(404, "O vídeo está só no Telegram: baixe antes")
    return FileResponse(path)


@router.post("")
def add(
    file: UploadFile = File(...), subject: str = Form(...), title: str = Form(""), description: str = Form(""), tags: str = Form(""), source: str = Form(""), source_url: str = Form(""),
    artist: str = Form(""), license: str = Form(""), exception: str = Form(""), user=Depends(auth.editor),
):
    """Inclui um vídeo enviado pelo navegador.

    Args:
        file (UploadFile): Vídeo recebido.
        subject (str): Assunto.
        title (str): Título.
        description (str): Descrição.
        tags (str): Palavras-chave.
        source (str): Banco de origem.
        source_url (str): Página de origem.
        artist (str): Autor.
        license (str): Licença.
        exception (str): Justificativa para aceitar abaixo do mínimo.
        user (dict): Usuário conectado.

    Returns:
        dict: Dados do vídeo incluído.

    Raises:
        HTTPException: 400 se a biblioteca recusar o vídeo.
    """
    original = Path(file.filename or "video.mp4")
    try:
        stock_videos.check_size(original.name, file.size or 0)
    except stock_videos.VideoError as error:
        raise HTTPException(400, str(error)) from error
    # dentro da biblioteca, para o arquivo só mudar de lugar no fim, sem uma segunda cópia
    incoming = config.SKILL_ROOT / stock_videos.FOLDER
    incoming.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=incoming, prefix=".envio-") as folder:
        path = Path(folder) / f"video{original.suffix.lower()}"
        with path.open("wb") as target:
            shutil.copyfileobj(file.file, target, stock_videos.store.BLOCK)
        try:
            video = stock_videos.add_video(
                path, subject, exception.strip() or None, original.stem, title=title, description=description, tags=tags, source=source, source_url=source_url, artist=artist, license=license,
            )
        except stock_videos.VideoError as error:
            raise HTTPException(400, str(error).replace(path.name, original.name)) from error
    audit.log(user["username"], "video.enviar", video["name"])
    return video


@router.patch("/{name}")
def edit(name: str, body: dict = Body(...), user=Depends(auth.editor)):
    """Altera os dados de um vídeo.

    Args:
        name (str): Nome.
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Dados depois da mudança.

    Raises:
        HTTPException: 400 se um dado for inválido; 404 se o vídeo não existir.
    """
    find_or_404(name)
    try:
        video = stock_videos.edit_video(name, **body)
    except stock_videos.VideoError as error:
        raise HTTPException(400, str(error)) from error
    audit.log(user["username"], "video.editar", name)
    return video


def serve_downloads():
    """Fica de olho nos vídeos que a skill pede e que estão só no Telegram."""
    while True:
        try:
            video_cloud.serve_requests()
        except Exception as error:  # um pedido ruim não pode parar a fila
            print(f"pedidos de vídeo: {error}")
        time.sleep(REQUEST_INTERVAL)
