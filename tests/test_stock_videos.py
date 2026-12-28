"""Biblioteca de vídeos de stock, ida e volta ao Telegram, com um servidor falso (e tão instável quanto o verdadeiro) no lugar do aplicativo."""

import json
import re
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from helpers import ROOT, load, make_video, needs_ffmpeg

sys.path.insert(0, str(ROOT / "scripts"))
from asset_store import stock_convert, stock_videos, store, transcripts, video_cloud  # noqa: E402

sync_videos = load("scripts/backup/sync_videos.py")
assets_db = load("scripts/assets_db.py")
import telegram_drive  # noqa: E402

KEY, FOLDER_ID = "chave", -1007
REAL_SLEEP = time.sleep


@pytest.fixture
def library(tmp_path, monkeypatch):
    """Biblioteca vazia em uma pasta temporária."""
    monkeypatch.setattr(store, "ROOT", tmp_path / "skill")
    return tmp_path / "skill"


@pytest.fixture
def drive(monkeypatch):
    """Telegram Drive falso. received guarda o que chegou, e problems, os defeitos que ele vai ter, na ordem."""

    class Fake:
        """Estado do servidor."""

        received, problems, ranges, uploads = [], [], [], 0

    fake = Fake()
    fake.received, fake.problems, fake.ranges = [], [], []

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

        def fail(self, kind):
            """Diz se este pedido deve falhar.

            Args:
                kind (str): Defeito que este ponto sabe produzir.

            Returns:
                bool: True se for a vez dele.
            """
            if fake.problems and fake.problems[0] == kind:
                fake.problems.pop(0)
                return True
            return False

        def do_GET(self):
            """Saúde, pastas, listagem, um arquivo e download."""
            path = self.path.split("?")[0]
            files = [{key: file[key] for key in ("id", "name", "size")} for file in fake.received]
            one = next((file for file in fake.received if f"/files/{file['id']}" in path), None)
            if path.endswith("/health"):
                self.reply(200, {"status": "ok"})
            elif self.headers["X-API-Key"] != KEY:
                self.reply(401, {"error": {"code": "UNAUTHORIZED"}})
            elif path.endswith("/folders"):
                self.reply(200, [{"id": FOLDER_ID, "name": "claude-editor"}, {"id": 2, "name": "outra"}])
            elif path.endswith("/files"):
                files = [] if self.fail("lista vazia") else files
                self.reply(503 if self.fail("lista 503") else 200, {"data": files, "files": files, "complete": True, "pagination": {"has_next": False}})
            elif not one:
                self.reply(404, {"error": {"code": "NOT_FOUND"}})
            elif path.endswith("/download"):
                self.send_file(one["content"])
            else:
                self.reply(200, {key: one[key] for key in ("id", "name", "size")})

        def send_file(self, content):
            """Manda o arquivo a partir do Range; com o defeito, corta no meio.

            Args:
                content (bytes): O arquivo.
            """
            start = int(self.headers["Range"][6:-1])
            fake.ranges.append(start)
            body = content[start:]
            self.send_response(206)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body[: len(body) // 2] if self.fail("corte") else b"x" * len(body) if self.fail("lixo") else body)

        def do_POST(self):
            """Recebe um arquivo."""
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.fail("limite"):
                fake.uploads += 1
                self.reply(500, {"error": {"code": "UPLOAD_FAILED", "message": "rpc error 420: FLOOD_PREMIUM_WAIT caused by upload.saveBigFilePart (value: 13)"}})
                return
            if self.fail("recusa"):
                self.reply(500, {"error": {"code": "TELEGRAM"}})
                return
            folder, name, content = re.search(rb'name="folder_id"\r\n\r\n(-?\d+)\r\n.*filename="([^"]+)"\r\n[^\r]+\r\n\r\n(.*)\r\n--', body, re.S).groups()
            content = content[:-1] if self.fail("incompleto") else content
            fake.received.append({"id": max([9, *(file["id"] for file in fake.received)]) + 1, "name": name.decode(), "size": len(content), "folder": int(folder), "content": content})
            if self.fail("recebe mas diz que falhou"):
                self.reply(502, {"error": {"code": "TELEGRAM"}})
                return
            self.reply(200, {key: fake.received[-1][key] for key in ("id", "name", "size")})

        def do_DELETE(self):
            """Apaga um arquivo."""
            fake.received[:] = [file for file in fake.received if f"/files/{file['id']}?" not in self.path]
            self.reply(200, {"success": True})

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
    # as esperas entre as tentativas não precisam ser de verdade
    monkeypatch.setattr(time, "sleep", lambda seconds: REAL_SLEEP(0.01))
    yield fake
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
    assert stock_videos.frame_path("maos_no_teclado", stock_videos.FRAMES).exists()
    # só no Telegram e sem imagem nenhuma além da prévia: a capa volta a partir dela
    shutil.rmtree(stock_videos.frame_path("maos_no_teclado", 1).parent)
    stock_videos.video_path(video).rename(tmp_path / "guardado.mp4")
    assert stock_videos.fill_covers() == [] and stock_videos.frame_path("maos_no_teclado", 1).exists()
    with (tmp_path / "pesado.mp4").open("wb") as heavy:
        heavy.truncate(2_000_000_001)
    with pytest.raises(stock_videos.VideoError, match="limite é de 2 GB"):
        stock_videos.add_video(tmp_path / "pesado.mp4", "x")
    with pytest.raises(telegram_drive.DriveError, match="2 GB"):
        telegram_drive.TelegramDrive(key="x", folder="1").upload(tmp_path / "pesado.mp4")
    assert [found["name"] for found in stock_videos.find_videos("TECLADO cc0")] == ["maos_no_teclado"]
    stock_videos.remove_video("velho")
    assert len(stock_videos.find_videos()) == 1


@needs_ffmpeg
def test_convert(library, tmp_path, capsys):
    """A conversão mantém os quadros, continua de onde parou e não repete conteúdo."""
    source = make_video(tmp_path / "bruto.mp4", 5, "1920x1080")
    copy = tmp_path / "bruto (1).mp4"
    copy.write_bytes(source.read_bytes())
    before = source.read_bytes()
    assert not stock_convert.convert_all([source], -1)
    with pytest.raises(stock_convert.OutOfTime):
        stock_convert.convert_video(source, 0)
    assert stock_convert.convert_all([source, copy])
    assert "mesmo conteúdo de bruto.mp4" in capsys.readouterr().out and source.read_bytes() == before
    target = library / stock_convert.FOLDER / "bruto.mp4"
    assert stock_convert.read_frames(target) == stock_convert.read_frames(source) and not list(target.parent.glob("*.parts"))
    digest = stock_convert.original_hash(source)
    stock_videos.add_video(target, "tema", original_sha256=digest)
    for repeated in (source, copy, target):
        with pytest.raises(stock_videos.VideoError, match="já está"):
            stock_videos.add_video(repeated, "outro")
    stock_convert.convert_all([source])
    assert "mesmo conteúdo de bruto," in capsys.readouterr().out


@needs_ffmpeg
def test_convert_broken_color(library, tmp_path):
    """Um código de cor inválido no ProRes, que o ffmpeg 8 recusa, não impede a conversão; cor correta não é tocada."""
    good, broken = tmp_path / "certo.mov", tmp_path / "invalido.mov"
    options = ["-c:v", "prores_ks", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(make_video(tmp_path / "base.mp4", 1, "1920x1080")), "-vf", "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709", *options, str(good)], check=True)
    content = bytearray(good.read_bytes())
    # no cabeçalho de cada quadro, o código da curva de cor fica 19 bytes depois da marca icpf
    start = content.find(b"icpf")
    while start >= 0:
        content[start + 19] = 234
        start = content.find(b"icpf", start + 4)
    # e também no resumo de cor do arquivo
    summary = content.find(b"colrnclc")
    if summary >= 0:
        content[summary + 10:summary + 12] = (234).to_bytes(2, "big")
    broken.write_bytes(content)
    assert stock_convert.color_filter(good) == [] and "color_trc=bt709" in stock_convert.color_filter(broken)[1]
    assert stock_convert.read_frames(stock_convert.convert_video(broken)) == stock_convert.read_frames(broken)


def test_frames_after_the_end_do_not_count(monkeypatch):
    """Um quadro guardado depois do fim da duração não é exibido, e não pode reprovar a conversão."""
    stream = {"nb_frames": "787", "r_frame_rate": "30000/1001", "duration": "26.217900"}
    monkeypatch.setattr(subprocess, "run", lambda *_, **__: subprocess.CompletedProcess([], 0, json.dumps({"streams": [stream]})))
    assert stock_convert.read_frames("x.mov")[0] == 786
    stream["duration"] = "26.259567"
    assert stock_convert.read_frames("x.mov")[0] == 787


@needs_ffmpeg
def test_import_keeps_ready_and_transparent(library, tmp_path):
    """Entra como está o que já é H.264, o que tem transparência e o que foi marcado; as listas são juntadas."""
    ready = make_video(tmp_path / "pronto.mp4", 3, "1920x1080")
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(ready), "-frames:v", "25", "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", str(tmp_path / "alfa.mov")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(ready), "-frames:v", "26", "-c:v", "prores_ks", str(tmp_path / "bruto.mov")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(ready), "-frames:v", "27", "-c:v", "prores_ks", str(tmp_path / "verde.mov")], check=True)
    with pytest.raises(stock_videos.VideoError, match="transparente"):
        stock_convert.convert_video(tmp_path / "alfa.mov")
    items = [{"file": str(tmp_path / name), "subject": "x", "title": name} for name in ("pronto.mp4", "alfa.mov", "bruto.mov")]
    stock_convert.write_pending(items)
    (stock_convert.pending_path().parent / "outra.json").write_text(json.dumps([{"file": str(tmp_path / "verde.mov"), "subject": "x", "title": "verde", "keep": True}]))
    assert len(stock_convert.read_pending()) == 4 and stock_convert.import_pending() == 0
    codecs = {video["title"]: video["codec"] for video in stock_videos.find_videos()}
    assert codecs == {"pronto.mp4": "h264", "alfa.mov": "prores", "bruto.mov": "h264", "verde": "prores"}
    assert stock_convert.has_alpha(stock_videos.video_path(stock_videos.get_video("alfa_mov"))) and not list(stock_convert.pending_path().parent.glob("*.json"))


@needs_ffmpeg
def test_import_pending(library, tmp_path, capsys):
    """A lista pendente entra convertida e com os dados; repetido é pulado e o que falha continua na lista."""
    source = make_video(tmp_path / "bruto.mov", 3, "1920x1080")
    copy = tmp_path / "copia.mov"
    copy.write_bytes(source.read_bytes())
    lost = {"file": str(tmp_path / "sumiu.mov"), "subject": "espaco"}
    stock_convert.write_pending([lost, {"file": str(source), "subject": "espaco", "title": "Foguete na base", "tags": "foguete"}, {"file": str(copy), "subject": "espaco", "title": "Outro"}])
    assert stock_convert.import_pending() == 1
    output = capsys.readouterr().out
    assert "o HD está ligado?" in output and "repetido de foguete_na_base" in output
    video = stock_videos.get_video("foguete_na_base")
    assert (video["codec"], video["tags"], video["title"]) == ("h264", "foguete", "Foguete na base") and stock_videos.video_path(video).exists() and source.exists()
    assert stock_convert.read_pending() == [lost] and not list((library / stock_convert.FOLDER).iterdir())
    stock_convert.write_pending([])
    assert stock_convert.read_pending() == [] and stock_convert.import_pending() == 0


@pytest.fixture
def clip(library, tmp_path):
    """Biblioteca com um vídeo, chamado a; devolve o conteúdo dele."""
    source = make_video(tmp_path / "a.mp4", 1, "1920x1080")
    stock_videos.add_video(source, "tema")
    return source.read_bytes()


def state(name="a"):
    """Situação de um vídeo.

    Args:
        name (str): Nome do vídeo.

    Returns:
        str: Como em stock_videos.state_of.
    """
    return stock_videos.state_of(stock_videos.get_video(name))


@needs_ffmpeg
def test_round_trip(clip, drive, tmp_path):
    """Envia, apaga do Mac, baixa de volta igual e não envia duas vezes."""
    assert state() == "local"
    assert sync_videos.main(["upload"]) == 0 and sync_videos.main(["upload"]) == 0
    assert len(drive.received) == 1 and drive.received[0]["folder"] == FOLDER_ID and drive.received[0]["content"] == clip and state() == "both"
    assert sync_videos.main(["free", "a"]) == 0 and state() == "cloud"
    assert stock_videos.thumb_path("a").exists()
    assert assets_db.main(["stock-get", "a", "--to", str(tmp_path / "Assets")]) == 0
    assert (tmp_path / "Assets/a.mp4").read_bytes() == clip and state() == "both"


@needs_ffmpeg
@pytest.mark.parametrize("problem", ["recusa", "recebe mas diz que falhou", "incompleto", "lista 503"])
def test_upload_survives_a_bad_api(clip, drive, problem):
    """Cada defeito conhecido da API termina com uma cópia só, e inteira."""
    drive.problems += [problem, problem] if problem != "recebe mas diz que falhou" else [problem]
    assert sync_videos.main(["upload", "a"]) == 0
    assert [file["content"] for file in drive.received] == [clip] and state() == "both"


@needs_ffmpeg
def test_upload_waits_when_telegram_limits(clip, drive, monkeypatch, capsys):
    """Com a conta limitada, espera minutos e não gasta a tentativa conferindo uma pasta em que o arquivo não pode estar."""
    waits = []
    monkeypatch.setattr(time, "sleep", waits.append)
    monkeypatch.setattr(telegram_drive.TelegramDrive, "find", lambda *_: pytest.fail("não precisava conferir"))
    drive.problems += ["limite", "limite"]
    assert sync_videos.main(["upload", "a"]) == 0
    assert drive.uploads == 2 and [wait for wait in waits if wait >= 60] == list(telegram_drive.COOLDOWN_WAITS[:2])
    assert [file["content"] for file in drive.received] == [clip] and "limitou a velocidade" in capsys.readouterr().out


@needs_ffmpeg
def test_batch_goes_on_after_a_failure(clip, drive, tmp_path, capsys):
    """Um vídeo que falha em todas as tentativas não para o lote, e é tentado de novo no fim."""
    stock_videos.add_video(make_video(tmp_path / "b.mp4", 2, "1920x1080"), "tema")
    drive.problems += ["recusa"] * (len(telegram_drive.RETRY_WAITS) + 1)
    assert sync_videos.main(["upload"]) == 0
    assert "volta 1 de 3: faltam 1" in capsys.readouterr().out and {state("a"), state("b")} == {"both"}


@needs_ffmpeg
def test_download_resumes(clip, drive):
    """Conexão cortada continua de onde parou; conteúdo trocado é baixado de novo."""
    sync_videos.main(["upload"])
    video_cloud.free_video("a")
    drive.problems += ["corte", "corte"]
    assert video_cloud.download_video("a").read_bytes() == clip
    assert drive.ranges[0] == 0 and 0 < drive.ranges[1] < drive.ranges[2]
    video_cloud.free_video("a")
    drive.problems.append("lixo")
    assert video_cloud.download_video("a").read_bytes() == clip
    assert not [path.name for path in stock_videos.video_path(stock_videos.get_video("a")).parent.iterdir() if path.name.startswith(".")]


@needs_ffmpeg
def test_only_frees_what_has_a_backup(clip, drive, capsys):
    """Sem backup, com backup incompleto ou sumido, o arquivo do Mac não é tocado."""
    assert sync_videos.main(["free", "a"]) == 1 and state() == "local"
    sync_videos.main(["upload"])
    drive.received[0]["size"] -= 1
    assert sync_videos.main(["free", "a"]) == 1
    drive.received.clear()
    assert sync_videos.main(["free", "a"]) == 1 and state() == "local"
    assert stock_videos.video_path(stock_videos.get_video("a")).read_bytes() == clip and "não foi apagado" in capsys.readouterr().out


@needs_ffmpeg
def test_check(clip, drive):
    """Uma listagem com defeito não vira sumiço; um sumiço de verdade aparece; e o que já estava lá é reconhecido."""
    sync_videos.main(["upload"])
    drive.problems.append("lista vazia")
    assert sync_videos.main(["check"]) == 0 and state() == "both"
    kept = drive.received.pop()
    assert sync_videos.main(["check"]) == 1 and state() == "local"
    drive.received.append({**kept, "id": 50})
    assert sync_videos.main(["check"]) == 0 and state() == "both" and stock_videos.get_video("a")["remote_id"] == 50


@needs_ffmpeg
def test_panel_downloads_for_the_skill(clip, drive, monkeypatch, tmp_path):
    """Quem não alcança o Telegram Drive deixa um pedido, e o painel baixa."""
    sync_videos.main(["upload"])
    video_cloud.free_video("a")
    monkeypatch.setattr(video_cloud, "open_drive", lambda: None)
    monkeypatch.setattr(video_cloud, "UNCLAIMED", 0.1)
    with pytest.raises(stock_videos.VideoError, match="Abra o painel"):
        video_cloud.fetch_video("a", 5)
    # o pedido continua valendo: quando o painel abre, ele atende
    assert video_cloud.serve_requests() == 1 and state() == "both" and not video_cloud.read_request("a")
    video_cloud.free_video("a")
    monkeypatch.setattr(video_cloud, "UNCLAIMED", 30)
    threading.Thread(target=lambda: (REAL_SLEEP(0.3), video_cloud.serve_requests())).start()
    assert video_cloud.fetch_video("a", 20).read_bytes() == clip
    video_cloud.free_video("a")
    drive.received.clear()
    threading.Thread(target=lambda: (REAL_SLEEP(0.3), video_cloud.serve_requests())).start()
    with pytest.raises(stock_videos.VideoError, match="não conseguiu baixar"):
        video_cloud.fetch_video("a", 20)


def test_connection_test(drive, monkeypatch, capsys):
    """O teste de conexão só lê, e diz o que há de errado."""
    assert sync_videos.main(["test"]) == 0 and not drive.received and "conexão ok" in capsys.readouterr().out
    monkeypatch.setenv("TELEGRAM_DRIVE_KEY", "errada")
    assert sync_videos.main(["test"]) == 1 and "401" in capsys.readouterr().out


def test_drive_problems(monkeypatch, drive, tmp_path):
    """Chave errada, pasta inexistente, aplicativo fechado e arquivo grande demais viram mensagens claras."""
    with pytest.raises(telegram_drive.DriveError, match="401"):
        telegram_drive.TelegramDrive(key="errada").folder_id()
    with pytest.raises(telegram_drive.DriveError, match="0 pastas"):
        telegram_drive.TelegramDrive(folder="nada").folder_id()
    closed = telegram_drive.TelegramDrive(url="http://127.0.0.1:9")
    assert not closed.is_open()
    with pytest.raises(telegram_drive.DriveError, match="aberto"):
        closed.folder_id()
    monkeypatch.setattr(telegram_drive, "TELEGRAM_MAX_BYTES", 1)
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
