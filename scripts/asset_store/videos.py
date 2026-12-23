"""Referência dos vídeos de apoio: só os dados e o hash, nunca o vídeo."""

import json
import os
import subprocess
import time

from asset_store import store


def connect():
    """Banco com a tabela de vídeos.

    Returns:
        sqlite3.Connection: A conexão.
    """
    connection = store.connect()
    connection.execute(
        """CREATE TABLE IF NOT EXISTS videos(name TEXT PRIMARY KEY, path TEXT, category TEXT, duration REAL, width INTEGER, height INTEGER,
        fps REAL, bytes INTEGER, sha256 TEXT, codec TEXT, added TEXT, note TEXT)"""
    )
    return connection


def register_video(file, category="video_filler", note=""):
    """Registra um vídeo pelo caminho relativo à skill.

    Args:
        file (str): Caminho do arquivo.
        category (str): Categoria.
        note (str): Observação.
    """
    fields = "stream=width,height,r_frame_rate,codec_name:format=duration"
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", fields, "-of", "json", file]
    details = json.loads(subprocess.run(command, capture_output=True, text=True, check=True).stdout)
    stream, path = details["streams"][0], os.path.relpath(os.path.abspath(file), store.ROOT)
    frames, seconds = map(float, stream["r_frame_rate"].split("/"))
    connection = connect()
    store.insert(connection, "videos", {
        "name": os.path.basename(file), "path": path, "category": category, "duration": float(details["format"]["duration"]), "width": stream["width"], "height": stream["height"],
        "fps": round(frames / seconds, 3), "bytes": os.path.getsize(file), "sha256": store.file_hash(file, "sha256"), "codec": stream["codec_name"], "added": time.strftime("%Y-%m-%d"), "note": note,
    }, replace=True)
    connection.commit()
    print(f"vídeo registrado (referência): {os.path.basename(file)} -> {path}")


def list_videos(category="%"):
    """Mostra os vídeos de uma categoria (aceita %).

    Args:
        category (str): Categoria.
    """
    query = "SELECT name, category, path, ROUND(duration,2), width||'x'||height, fps, ROUND(bytes/1048576.0)||' MB', substr(sha256,1,12) FROM videos WHERE category LIKE ?"
    for row in connect().execute(query, (category,)):
        print(row)
