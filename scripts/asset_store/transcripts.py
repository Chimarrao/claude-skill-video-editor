"""Transcrições já feitas, reencontradas pelo conteúdo do áudio, para não transcrever duas vezes."""

import json
import os
import time
from pathlib import Path

from asset_store import store

# Modelo do alinhamento fino
ALIGNER = "wav2vec2-large-xlsr-53-portuguese (CTC)"
# Código de saída quando não há transcrição guardada
NOT_FOUND = 3


def connect():
    """Banco com a tabela de transcrições: uma linha por áudio, modelo e alinhamento.

    Returns:
        sqlite3.Connection: A conexão.
    """
    connection = store.connect()
    connection.execute(
        """CREATE TABLE IF NOT EXISTS transcripts(sha1 TEXT, model TEXT, aligned INTEGER, file TEXT, bytes INTEGER, duration REAL,
        aligner TEXT, language TEXT, created TEXT, note TEXT, json TEXT, PRIMARY KEY(sha1, model, aligned))"""
    )
    return connection


def save_transcript(source, audio, model="large-v3", aligned=False, note=""):
    """Guarda a transcrição de um áudio.

    Args:
        source (Path): JSON da transcrição.
        audio (Path): Arquivo de áudio.
        model (str): Modelo usado.
        aligned (bool): Tem o alinhamento fino.
        note (str): Observação.
    """
    text = Path(source).read_text(encoding="utf8")
    connection = connect()
    store.insert(connection, "transcripts", {
        "sha1": store.file_hash(audio), "model": model, "aligned": int(aligned), "file": os.path.basename(audio), "bytes": os.path.getsize(audio),
        "duration": json.loads(text).get("duration"), "aligner": ALIGNER if aligned else None, "language": "pt", "created": time.strftime("%Y-%m-%d %H:%M"), "note": note, "json": text,
    }, replace=True)
    connection.commit()
    print(f"transcrição salva (modelo {model}, {'aligned' if aligned else 'bruta'}) para {os.path.basename(audio)}")


def find_transcript(audio, output="transcription.json", only_aligned=False):
    """Grava em `output` a melhor transcrição guardada. Devolve o código de saída: 0 se achou.

    Args:
        audio (Path): Arquivo de áudio.
        output (Path): Onde gravar.
        only_aligned (bool): Aceita só as alinhadas.

    Returns:
        int: 0 se achou; NOT_FOUND se não.
    """
    # as feitas com modelos menores que large não servem mais: o áudio é transcrito de novo
    condition = " AND model LIKE '%large%'" + (" AND aligned=1" if only_aligned else "")
    query = f"SELECT json, model, aligned, created FROM transcripts WHERE sha1=?{condition} ORDER BY aligned DESC, created DESC"
    row = connect().execute(query, (store.file_hash(audio),)).fetchone()
    if not row:
        print("transcrição não encontrada no banco")
        return NOT_FOUND
    text, model, aligned, created = row
    Path(output).write_text(text, encoding="utf8")
    print(f"transcrição reaproveitada do banco ({model}, {'aligned' if aligned else 'bruta'}, {created}) -> {output}")
    return 0


def list_transcripts():
    """Mostra as transcrições guardadas."""
    for row in connect().execute("SELECT file, model, aligned, ROUND(duration), created, substr(sha1,1,8) FROM transcripts ORDER BY created"):
        print(row)
