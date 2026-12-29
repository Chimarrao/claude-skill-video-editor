"""Medição do envio ao Telegram: bytes de rede, teto antes da confirmação e estimativa."""

import json

from helpers import ROOT
from upload_meter import UploadProgress, parse_bytes_out, read_json, remember_speed, speed_of, state_path, write_json


def test_parse_bytes_out():
    """A linha do processo vira o total; o cabeçalho não."""
    assert parse_bytes_out("app.7,120,340,\n") == 340
    assert parse_bytes_out(",bytes_out,\n") is None


def test_speed_of_uses_the_recent_window():
    """A velocidade é a variação dentro da janela, e não desde o começo."""
    assert speed_of([(0, 0), (10, 1000), (12, 3000)], 12, 5) == 1000


def test_network_progress_caps_before_the_api_confirms(tmp_path):
    """Os bytes que saem do processo enchem a barra, mas ela fica em 99 até o lote terminar."""
    progress = UploadProgress(tmp_path, beat=False)
    progress.begin([{"name": "clipe", "bytes": 1000}])
    progress.start_file("clipe", 1000)
    progress.network(5000, now=10)
    progress.network(5500, now=12)
    state = read_json(state_path(tmp_path))
    assert state["file_sent"] == 500 and state["file_percent"] == 50 and state["source"] == "rede"
    assert state["speed"] == 250
    progress.network(9000, now=14)
    assert read_json(state_path(tmp_path))["file_percent"] == 99
    progress.file_done(1000, 4)
    progress.finish(0)
    done = read_json(state_path(tmp_path))
    assert done["status"] == "done" and done["sent_count"] == 1 and done["sent_bytes"] == 1000 and done["file_percent"] == 100


def test_quiet_network_becomes_an_estimate(tmp_path):
    """Sem bytes saindo depois da entrega local, a segunda fase é estimada pela média anterior."""
    remember_speed(tmp_path, 1000, 10)
    progress = UploadProgress(tmp_path, beat=False)
    progress.begin([{"name": "clipe", "bytes": 1000}])
    progress.start_file("clipe", 1000)
    progress.local(1)
    progress.publish(progress.local_done + 21)
    state = read_json(state_path(tmp_path))
    assert state["source"] == "estimado" and state["phase"] == "enviando"
    assert state["file_sent"] == 999 and state["file_percent"] == 99 and state["speed"] == 100


def test_pause_replaces_a_zero_speed(tmp_path):
    """No limite do Telegram a barra diz até quando esperar, em vez de mostrar velocidade zero."""
    progress = UploadProgress(tmp_path, beat=False)
    progress.begin([{"name": "clipe", "bytes": 1000}])
    progress.start_file("clipe", 1000)
    progress.pause(120)
    state = read_json(state_path(tmp_path))
    assert state["phase"] == "pausado" and state["speed"] is None and state["pause_until"] > state["updated"]


def test_write_json_replaces_the_file_whole(tmp_path):
    """A gravação troca o arquivo inteiro, e a leitura devolve o mesmo objeto."""
    target = tmp_path / "estado.json"
    write_json(target, {"status": "running", "file_percent": 40})
    assert json.loads(target.read_text(encoding="utf8"))["file_percent"] == 40
    assert not list(tmp_path.glob("*.tmp"))


def test_batch_percent_is_by_bytes(tmp_path):
    """O lote anda pelos bytes, não pela quantidade de arquivos."""
    progress = UploadProgress(tmp_path, beat=False)
    progress.begin([{"name": "a", "bytes": 100}, {"name": "b", "bytes": 900}])
    progress.start_file("a", 100)
    progress.file_done(100, 0)
    progress.start_file("b", 900)
    progress.network(0, now=1)
    progress.network(450, now=3)
    state = read_json(state_path(tmp_path))
    assert state["batch_bytes"] == 1000 and state["batch_done"] == 550 and state["batch_percent"] == 55
    assert ROOT.joinpath("scripts/backup/upload_meter.py").exists()
