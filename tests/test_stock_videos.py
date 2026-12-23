"""Biblioteca de vídeos de stock e envio ao Telegram Drive, com um servidor falso no lugar do aplicativo."""

import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from helpers import ROOT, load, make_video, needs_ffmpeg

sys.path.insert(0, str(ROOT / "scripts"))
upload_videos = load("scripts/backup/upload_videos.py")
import telegram_drive  # noqa: E402
from asset_store import stock_videos, store, transcripts  # noqa: E402

KEY, FOLDER_ID = "chave", -1007


@pytest.fixture
def library(tmp_path, monkeypatch):
    """Biblioteca vazia em uma pasta temporária.

    Returns:
        Path: A pasta.
    """
    monkeypatch.setattr(store, "ROOT", tmp_path / "skill")
    return tmp_path / "skill"


@pytest.fixture
def drive(monkeypatch):
    """Telegram Drive falso; received guarda os arquivos que chegaram.

    Yields:
        list: Os arquivos recebidos.
    """
    received = []

    class Handler(BaseHTTPRequestHandler):
        """As poucas rotas usadas pela skill."""

        def reply(self, status, body):
            """Responde em JSON.

            Args:
                status (int): Código HTTP.
                body (Any): Conteúdo da resposta.
            """
            content = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            """Pastas e arquivos.
            """
            files = [{key: file[key] for key in ("id", "name", "size")} for file in received]
            if self.headers["X-API-Key"] != KEY:
                self.reply(401, {"error": {"code": "UNAUTHORIZED"}})
            elif self.path.endswith("/folders"):
                self.reply(200, [{"id": FOLDER_ID, "name": "claude-editor"}, {"id": 2, "name": "outra"}])
            else:
                self.reply(200, {"data": files, "files": files, "complete": True, "pagination": {"has_next": False}})

        def do_POST(self):
            """Recebe um arquivo."""
            body = self.rfile.read(int(self.headers["Content-Length"]))
            folder, name, content = re.search(rb'name="folder_id"\r\n\r\n(-?\d+)\r\n.*filename="([^"]+)"\r\n[^\r]+\r\n\r\n(.*)\r\n--', body, re.S).groups()
            received.append({"id": len(received) + 10, "name": name.decode(), "size": len(content), "folder": int(folder), "content": content})
            self.reply(201, {key: received[-1][key] for key in ("id", "name", "size")})

        def log_message(self, *arguments):
            """Sem mensagens no terminal.

            Args:
                *arguments (Any): Ignorados.
            """

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("TELEGRAM_DRIVE_KEY", KEY)
    monkeypatch.setenv("TELEGRAM_DRIVE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("TELEGRAM_DRIVE_FOLDER", "claude-editor")
    yield received
    server.shutdown()


@needs_ffmpeg
def test_library(library, tmp_path):
    """Entra só vídeo legível, novo e em Full HD, ou com justificativa."""
    big, small = make_video(tmp_path / "Mãos no teclado.mp4", 1, "1920x1080"), make_video(tmp_path / "velho.mp4", 1, "640x480")
    video = stock_videos.add_video(big, "Programação", license="CC0", source="Pexels")
    assert (library / "videos/stock/programacao/maos_no_teclado.mp4").exists() and stock_videos.thumb_path(video["name"]).exists() and big.exists()
    with pytest.raises(stock_videos.VideoError, match="já está"):
        stock_videos.add_video(big, "outro")
    with pytest.raises(stock_videos.VideoError, match="Full HD"):
        stock_videos.add_video(small, "historia")
    stock_videos.add_video(small, "historia", "só existe assim")
    (tmp_path / "texto.mp4").write_text("nada")
    with pytest.raises(stock_videos.VideoError, match="não é um vídeo"):
        stock_videos.add_video(tmp_path / "texto.mp4", "x")
    assert [found["name"] for found in stock_videos.find_videos("TECLADO cc0")] == ["maos_no_teclado"]
    stock_videos.remove_video("velho")
    assert len(stock_videos.find_videos()) == 1


@needs_ffmpeg
def test_upload(library, tmp_path, drive, capsys):
    """Sem --send nada sai daqui; com ele, cada vídeo sobe uma vez e inteiro."""
    source = make_video(tmp_path / "a.mp4", 1, "1920x1080")
    stock_videos.add_video(source, "tema")
    assert upload_videos.main([]) == 0 and not drive
    assert upload_videos.main(["--send"]) == 0 and upload_videos.main(["--send"]) == 0
    assert [(file["name"], file["folder"]) for file in drive] == [("a.mp4", FOLDER_ID)] and drive[0]["content"] == source.read_bytes()
    stock_videos.update("a", {"remote_id": None})
    assert upload_videos.main(["--send"]) == 0 and len(drive) == 1 and stock_videos.get_video("a")["remote_id"] == 10
    assert "já estava lá" in capsys.readouterr().out


def test_connection_check(drive, monkeypatch, capsys):
    """O teste de conexão só lê, e diz o que há de errado."""
    assert upload_videos.main(["--check"]) == 0 and not drive and "conexão ok" in capsys.readouterr().out
    monkeypatch.setenv("TELEGRAM_DRIVE_KEY", "errada")
    assert upload_videos.main(["--check"]) == 1 and "401" in capsys.readouterr().out


def test_drive_problems(monkeypatch, drive, tmp_path):
    """Chave errada, pasta inexistente, aplicativo fechado e arquivo grande demais viram mensagens claras."""
    with pytest.raises(telegram_drive.DriveError, match="401"):
        telegram_drive.TelegramDrive(key="errada").folder_id()
    with pytest.raises(telegram_drive.DriveError, match="0 pastas"):
        telegram_drive.TelegramDrive(folder="nada").folder_id()
    with pytest.raises(telegram_drive.DriveError, match="aberto"):
        telegram_drive.TelegramDrive(url="http://127.0.0.1:9").folder_id()
    monkeypatch.setattr(telegram_drive, "MAX_BYTES", 1)
    (tmp_path / "a.mp4").write_bytes(b"12")
    with pytest.raises(telegram_drive.DriveError, match="2 GB"):
        telegram_drive.TelegramDrive().upload(tmp_path / "a.mp4")


def test_only_large_models(library, tmp_path):
    """Modelos menores são recusados, e a transcrição feita com eles não é reaproveitada."""
    speech_model = load("scripts/common/speech_model.py")
    assert [speech_model.pick_local_model(name) for name in (None, "small", "large-v3-turbo", "large-v2")] == ["large-v3", "large-v3", "large-v3", "large-v2"]
    audio, result = tmp_path / "a.wav", tmp_path / "t.json"
    audio.write_bytes(b"1")
    result.write_text("{}")
    transcripts.save_transcript(result, audio, "small")
    assert transcripts.find_transcript(audio, tmp_path / "saida.json") == transcripts.NOT_FOUND
    transcripts.save_transcript(result, audio, "whisper-large-v3 (groq)")
    assert transcripts.find_transcript(audio, tmp_path / "saida.json") == 0
