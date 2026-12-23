"""Caminhos da skill e conexão com o banco."""

import hashlib
import json
import sqlite3
from pathlib import Path

# Raiz da skill; os outros caminhos saem dela
ROOT = Path(__file__).resolve().parents[2]
BLOCK = 1 << 20
# Colunas da tabela de imagens, na ordem de criação
ASSET_COLUMNS = {
    "name": "TEXT PRIMARY KEY", "ext": "TEXT", "mime": "TEXT", "bytes": "INTEGER", "width": "INTEGER", "height": "INTEGER", "category": "TEXT",
    "origin": "TEXT", "added": "TEXT",
    "base64": "TEXT",  # só em bancos antigos
    "file": "TEXT",
    "subject": "TEXT", "kind": "TEXT", "tags": "TEXT", "license": "TEXT", "source_url": "TEXT", "aspect": "REAL", "nonfree": "INTEGER", "quality": "TEXT",
    "description": "TEXT", "description_by": "TEXT",
    "details": "TEXT",  # JSON: ano, variante, fundo, texto na imagem
}


def database_path():
    """Arquivo do banco privado."""
    return ROOT / "database" / "assets.db"


def catalog_path():
    """Catálogo das imagens colhidas."""
    return ROOT / "database" / "image_catalog.json"


def connect():
    """Abre o banco, criando a tabela de imagens e as colunas que faltarem."""
    database_path().parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path())
    connection.execute(f"CREATE TABLE IF NOT EXISTS assets({', '.join(f'{name} {kind}' for name, kind in ASSET_COLUMNS.items())})")
    connection.execute("CREATE INDEX IF NOT EXISTS i_cat ON assets(category)")
    existing = {row[1] for row in connection.execute("PRAGMA table_info(assets)")}
    for name, kind in ASSET_COLUMNS.items():
        if name not in existing:
            connection.execute(f"ALTER TABLE assets ADD COLUMN {name} {kind}")
    return connection


def insert(connection, table, row, replace=False):
    """Inclui uma linha dada como dicionário."""
    verb = "INSERT OR REPLACE" if replace else "INSERT"
    connection.execute(f"{verb} INTO {table}({', '.join(row)}) VALUES({', '.join('?' * len(row))})", tuple(row.values()))


def catalog_images():
    """Dados das imagens colhidas: {nome: dados}."""
    path = catalog_path()
    return json.loads(path.read_text(encoding="utf8")).get("images", {}) if path.exists() else {}


def file_hash(path, algorithm="sha1"):
    """Hash do conteúdo de um arquivo de qualquer tamanho."""
    digest = hashlib.new(algorithm)
    with open(path, "rb") as handle:
        while block := handle.read(BLOCK):
            digest.update(block)
    return digest.hexdigest()
