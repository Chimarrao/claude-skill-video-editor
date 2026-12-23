"""Biblioteca de vídeos de stock: lista, miniatura, reprodução, envio, edição e exclusão."""

import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from . import audit, auth, config
from asset_store import stock_videos

router = APIRouter(prefix="/api/videos", tags=["videos"])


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
def list_videos(q: str = "", subject: str = "", place: str = "", user=Depends(auth.current_user)):
    """Vídeos que combinam com os filtros.

    Args:
        q (str): Palavras procuradas.
        subject (str): Assunto exato.
        place (str): cloud, para os que estão na nuvem, ou pending, para os que faltam enviar.
        user (dict): Usuário conectado.

    Returns:
        dict: items, subjects (todos os assuntos) e o total de bytes.
    """
    found = stock_videos.find_videos(q, subject)
    if place:
        found = [video for video in found if bool(video["remote_id"]) == (place == "cloud")]
    subjects = sorted({video["subject"] for video in stock_videos.find_videos()})
    return dict(items=found, subjects=subjects, bytes=sum(video["bytes"] for video in found))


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
        raise HTTPException(404, "Sem miniatura")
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
        raise HTTPException(404, "O arquivo não está neste computador")
    return FileResponse(path)


@router.post("")
def add(
    file: UploadFile = File(...), subject: str = Form(...), description: str = Form(""), tags: str = Form(""), source: str = Form(""), source_url: str = Form(""),
    artist: str = Form(""), license: str = Form(""), exception: str = Form(""), user=Depends(auth.editor),
):
    """Inclui um vídeo enviado pelo navegador.

    Args:
        file (UploadFile): Vídeo recebido.
        subject (str): Assunto.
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
    # dentro da biblioteca, para o arquivo só mudar de lugar no fim, sem uma segunda cópia
    incoming = config.SKILL_ROOT / stock_videos.FOLDER
    incoming.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=incoming, prefix=".envio-") as folder:
        path = Path(folder) / f"video{original.suffix.lower()}"
        with path.open("wb") as target:
            shutil.copyfileobj(file.file, target, stock_videos.store.BLOCK)
        try:
            video = stock_videos.add_video(
                path, subject, exception.strip() or None, original.stem, description=description, tags=tags, source=source, source_url=source_url, artist=artist, license=license,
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


@router.delete("/{name}")
def remove(name: str, user=Depends(auth.editor)):
    """Apaga um vídeo daqui. A cópia do Telegram Drive, se houver, não é tocada.

    Args:
        name (str): Nome.
        user (dict): Usuário conectado.

    Returns:
        dict: Confirmação.
    """
    find_or_404(name)
    stock_videos.remove_video(name)
    audit.log(user["username"], "video.excluir", name)
    return dict(ok=True)
