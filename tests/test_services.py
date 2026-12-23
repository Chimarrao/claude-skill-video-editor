"""Serviços externos, sem acesso à rede: opções do .env, transcrição pelo Groq e backup no Backblaze."""

import os
from types import SimpleNamespace

import pytest
from helpers import load, make_tone, needs_ffmpeg

settings = load("scripts/common/settings.py")
backup = load("scripts/backup/backup_assets.py")
import b2_client  # noqa: E402
import groq_speech  # noqa: E402
import web  # noqa: E402


def test_settings(tmp_path, monkeypatch):
    """O ambiente vale mais que o .env, e comentários não contam."""
    file = tmp_path / ".env"
    file.write_text('# A=0\nA=1\nB="dois"\nVAZIA=\n')
    monkeypatch.setattr(settings, "ENV_FILE", file)
    monkeypatch.setenv("A", "9")
    assert [settings.get_setting(name, "x") for name in ("A", "B", "VAZIA", "NADA")] == ["9", "dois", "x", "x"]


# ---------- Groq ----------
def word(text, start):
    """Palavra de 0,4 s.

    Args:
        text (str): Texto.
        start (float): Início, em segundos.

    Returns:
        dict: A palavra.
    """
    return {"word": text, "start": start, "end": start + 0.4}


def test_words_are_grouped_by_phrase():
    """Cada palavra vai para a frase certa, e nenhuma se perde."""
    words = [word(f"p{index}", index * 0.5) for index in range(6)]
    phrases = groq_speech.group_words(words, [{"start": 0, "end": 1.0, "text": "a "}, {"start": 1.0, "end": 2.0, "text": "b"}])
    assert [len(phrase["words"]) for phrase in phrases] == [2, 4]
    assert groq_speech.group_words(words, [])[0]["text"].startswith("p0 p1")
    assert groq_speech.group_words([], []) == []


@needs_ffmpeg
def test_blocks_never_cut_a_phrase(tmp_path, monkeypatch):
    """O bloco seguinte recomeça na última frase do anterior, e os tempos contam do início do áudio."""
    audio, asked = make_tone(tmp_path / "a.wav", 5), []
    monkeypatch.setattr(groq_speech, "get_setting", lambda name: "chave")
    monkeypatch.setattr(groq_speech, "MAX_BLOCK", 3)

    def answer(url, headers, body, timeout):
        """Duas frases por bloco.

        Args:
            url (str): Endereço.
            headers (dict): Cabeçalhos.
            body (bytes): Corpo do pedido.
            timeout (float): Limite de espera, em segundos.

        Returns:
            dict: A resposta.
        """
        asked.append(body)
        return {"words": [word("um", 0.1), word("dois", 2.0)], "segments": [{"start": 0, "end": 1, "text": "um"}, {"start": 2, "end": 3, "text": "dois"}]}

    monkeypatch.setattr(groq_speech, "request_json", answer)
    phrases = groq_speech.transcribe_file(audio, 5, "Nome")
    starts = [phrase["start"] for phrase in phrases]
    assert len(asked) == 3 and starts == sorted(starts) and starts[:2] == [0.1, 2.05]
    assert b"Nome" in asked[0] and b"whisper-large-v3" in asked[0]


@needs_ffmpeg
def test_no_credits(tmp_path, monkeypatch):
    """Sem créditos, quem chamou fica sabendo e pode transcrever aqui."""
    monkeypatch.setattr(groq_speech, "get_setting", lambda name: "chave")

    def refuse(*arguments, **options):
        """Resposta de limite atingido.

        Args:
            *arguments (Any): Ignorados.
            **options (Any): Ignoradas.
        """
        raise web.HttpError(429, "rate limit")

    monkeypatch.setattr(groq_speech, "request_json", refuse)
    with pytest.raises(groq_speech.SpeechUnavailable, match="créditos"):
        groq_speech.transcribe_block(make_tone(tmp_path / "a.wav"))


# ---------- backup ----------
def remote(name, size=3, modified=0, sha1="", version="1"):
    """Arquivo guardado no bucket.

    Args:
        name (str): Nome.
        size (int): Bytes.
        modified (int): Data, em milissegundos.
        sha1 (str): Hash do conteúdo.
        version (str): Identificador da versão.

    Returns:
        RemoteFile: O arquivo.
    """
    return b2_client.RemoteFile(version, name, size, sha1, modified)


@pytest.fixture
def files(tmp_path):
    """Três arquivos locais de 3 bytes.

    Returns:
        dict: Arquivo por nome.
    """
    found = {}
    for name in "abc":
        (tmp_path / name).write_text(name * 3)
        os.utime(tmp_path / name, (1000, 1000))
        found[name] = tmp_path / name
    return found


def test_plan_sends_only_what_changed(files):
    """Igual fica; trocado sobe e a versão antiga sai; apagado aqui sai de lá."""
    versions = [remote("a", modified=1_000_000), remote("b", size=9), remote("b", size=9, version="0"), remote("sumiu")]
    plan = backup.make_plan(files, versions, 1000)
    assert [name for name, _ in plan.uploads] == ["b", "c"] and [file.name for file in plan.removed] == ["sumiu"]
    assert len(plan.old_versions) == 2 and plan.total == 9


def test_plan_compares_content_when_only_the_date_changed(files):
    """Data diferente com o mesmo conteúdo não sobe de novo."""
    import hashlib

    assert backup.is_same(files["a"], remote("a", sha1=hashlib.sha1(b"aaa").hexdigest()))
    assert not backup.is_same(files["a"], remote("a", sha1="outro"))


def test_plan_respects_the_limit(files):
    """O total nunca passa do limite, e o que não coube é listado."""
    plan = backup.make_plan(files, [], 7)
    assert plan.total == 6 and plan.left_out == ["c"] and "SEM ESPAÇO" in backup.describe(plan, 7)


def test_mass_delete_needs_confirmation():
    """Sumiço de muitos arquivos parece acidente."""
    plan = backup.Plan(removed=[remote(str(index)) for index in range(60)])
    assert backup.is_mass_delete(plan, 100) and not backup.is_mass_delete(plan, 5000)


def test_missing_folder_stops_everything(tmp_path):
    """Pasta que sumiu não pode virar exclusão no backup."""
    with pytest.raises(SystemExit, match="sumiu"):
        backup.local_files(tmp_path)


def test_old_version_leaves_only_after_the_new_one_arrives(files):
    """Se o envio falhar, a versão antiga continua guardada."""
    deleted = []

    def upload(path, name):
        """Falha em um dos arquivos.

        Args:
            path (Path): Caminho do arquivo.
            name (str): Nome.
        """
        if name == "b":
            raise web.HttpError(500, "erro")

    client = SimpleNamespace(upload=upload, delete=lambda file: deleted.append(file.name))
    plan = backup.Plan(uploads=[("a", files["a"]), ("b", files["b"])], old_versions=[remote("a"), remote("b")])
    sent, failures = backup.run_plan(client, plan, None)
    assert sent == 1 and len(failures) == 1 and deleted == ["a"]


def test_retry_only_when_it_helps(monkeypatch):
    """Erro passageiro tenta de novo; erro definitivo aparece na hora."""
    monkeypatch.setattr(b2_client, "FIRST_WAIT", 0)
    attempts = []

    def fail(status, times):
        """Ação que falha algumas vezes.

        Args:
            status (int): Código HTTP do erro.
            times (int): Falhas antes do acerto.

        Returns:
            str: ok.
        """
        attempts.append(status)
        if len(attempts) <= times:
            raise web.HttpError(status, "")
        return "ok"

    assert b2_client.retry(lambda: fail(503, 2)) == "ok" and len(attempts) == 3
    attempts.clear()
    with pytest.raises(web.HttpError):
        b2_client.retry(lambda: fail(403, 2))
    assert len(attempts) == 1


def test_the_client_cannot_download():
    """Por decisão do usuário, nada é baixado do backup."""
    source = open(b2_client.__file__, encoding="utf8").read()
    assert "download" not in source.lower()
