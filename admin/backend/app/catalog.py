"""Acesso ao catálogo de imagens (database/image_catalog.json) e ao banco privado (database/assets.db): leitura em cache, escrita atômica com backup."""

import hashlib
import json
import os
import shutil
import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional

from . import config

_lock = threading.RLock()
_cache = dict(mtime=0.0, data=None)

# Categoria do banco para cada tipo do catálogo
KIND_CATEGORY = dict(logo="logo", tela="screen", foto="photo", obj="object")
# Extensões de imagem aceitas
EXTS = ("png", "jpg", "jpeg", "webp", "svg", "gif")


def load() -> dict:
    """Catálogo de imagens, relido só quando o arquivo muda.

    Returns:
        dict: Imagens e assuntos.
    """
    with _lock:
        m = config.CATALOG.stat().st_mtime if config.CATALOG.exists() else 0
        if _cache["data"] is None or m != _cache["mtime"]:
            _cache["data"] = json.loads(config.CATALOG.read_text(encoding="utf8")) if config.CATALOG.exists() else dict(images={}, subjects={})
            _cache["mtime"] = m
        return _cache["data"]


def save(data: dict, backup: bool = True) -> None:
    """Grava o catálogo no mesmo formato dos scripts da skill (indent=1, chaves ordenadas), de forma atômica; guarda 1 backup por dia.

    Args:
        data (dict): Catálogo completo.
        backup (bool): Guarda uma cópia antes.
    """
    with _lock:
        if backup and config.CATALOG.exists():
            b = config.BACKUPS / f"image_catalog.{time.strftime('%Y%m%d')}.json"
            if not b.exists():
                shutil.copy2(config.CATALOG, b)
        tmp = config.CATALOG.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf8")
        os.replace(tmp, config.CATALOG)
        _cache["data"] = data
        _cache["mtime"] = config.CATALOG.stat().st_mtime


def images() -> dict:
    """Só as imagens do catálogo.

    Returns:
        dict: Registro de cada imagem, por nome.
    """
    return load().get("images", {})


def category_of(entry: dict) -> str:
    """Categoria do banco para o tipo da imagem.

    Args:
        entry (dict): Registro da imagem no catálogo.

    Returns:
        str: Categoria usada no banco.
    """
    return KIND_CATEGORY.get(entry.get("kind"), "object")


def is_public(entry: dict) -> bool:
    """Regra do banco público (scripts/build_public_db.py): só logos/ícones livres e de boa qualidade.

    Args:
        entry (dict): Registro da imagem no catálogo.

    Returns:
        bool: True se ela pode ser publicada.
    """
    return category_of(entry) in ("logo", "icon") and (entry.get("quality") or "ok") == "ok" and not entry.get("nonfree")


def public_reason(entry: dict) -> str:
    """Explica por que a imagem vai, ou não, para o repositório público.

    Args:
        entry (dict): Registro da imagem no catálogo.

    Returns:
        str: A explicação.
    """
    if is_public(entry):
        return "vai para o GitHub (logo livre e ok)"
    why = []
    if category_of(entry) not in ("logo", "icon"):
        why.append(f"tipo '{entry.get('kind')}' não sobe (direitos de terceiros)")
    if (entry.get("quality") or "ok") != "ok":
        why.append(f"qualidade {entry.get('quality')}")
    if entry.get("nonfree"):
        why.append("uso justo (nonfree)")
    return "fora do GitHub: " + "; ".join(why)


def file_of(entry: dict) -> Path:
    """Caminho do arquivo da imagem.

    Args:
        entry (dict): Registro da imagem no catálogo.

    Returns:
        Path: O arquivo, que pode não existir.
    """
    return config.LIB / (entry.get("file") or "")


def sha1_of(path: Path) -> str:
    """SHA-1 de um arquivo.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        str: O hash.
    """
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def recount_subjects(data: dict, only=None) -> None:
    """Atualiza data['subjects'][slug]['images'] SÓ para os assuntos afetados (`only`): contar tudo mudaria os números históricos da colheita.

    Args:
        data (dict): Catálogo completo.
        only (set): Assuntos afetados.
    """
    only = {x for x in (only or []) if x}
    if not only:
        return
    counts = {s: 0 for s in only}
    for e in data.get("images", {}).values():
        if e.get("subject") in counts:
            counts[e["subject"]] += 1
    subs = data.setdefault("subjects", {})
    for s, n in counts.items():
        if n == 0 and subs.get(s, {}).get("panel"):
            subs.pop(s)  # assunto criado pelo painel e esvaziado: some do catálogo
        elif s in subs or n:
            subs.setdefault(s, dict(done=time.strftime("%Y-%m-%d"), panel=True))["images"] = n


# ---------------- banco privado ----------------
def db() -> Optional[sqlite3.Connection]:
    """Conexão com o banco privado, ou None se ele não existir.

    Returns:
        Optional[sqlite3.Connection]: A conexão, ou None.
    """
    if not config.ASSETS_DB.exists():
        return None
    c = sqlite3.connect(config.ASSETS_DB, timeout=20)
    c.row_factory = sqlite3.Row
    return c


def db_row(name: str) -> Optional[dict]:
    """Linha da imagem no banco, ou None.

    Args:
        name (str): Nome.

    Returns:
        Optional[dict]: A linha, ou None.
    """
    c = db()
    if not c:
        return None
    try:
        r = c.execute("SELECT name, ext, mime, bytes, width, height, category, origin, added, file, quality, nonfree FROM assets WHERE name=?", (name,)).fetchone()
        return dict(r) if r else None
    finally:
        c.close()


def db_delete(name: str) -> bool:
    """Apaga a imagem do banco; diz se apagou.

    Args:
        name (str): Nome.

    Returns:
        bool: True se havia o que apagar.
    """
    c = db()
    if not c:
        return False
    try:
        c.execute("DELETE FROM assets WHERE name=?", (name,))
        c.commit()
        return True
    finally:
        c.close()


def db_update_meta(name: str, fields: dict) -> None:
    """Atualiza os metadados da imagem no banco.

    Args:
        name (str): Nome.
        fields (dict): Valores por coluna.
    """
    c = db()
    if not c:
        return
    try:
        cols = {r[1] for r in c.execute("PRAGMA table_info(assets)")}
        sets = {k: v for k, v in fields.items() if k in cols}
        if sets:
            c.execute(f"UPDATE assets SET {', '.join(k + '=?' for k in sets)} WHERE name=?", (*sets.values(), name))
            c.commit()
    finally:
        c.close()
