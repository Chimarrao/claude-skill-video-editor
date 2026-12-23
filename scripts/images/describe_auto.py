#!/usr/bin/env python3
"""Descrição automática das imagens do banco, montada com o que a fonte já diz (nome do arquivo, assunto, tipo).

É a primeira passada. A segunda (describe_apply.py) grava o que se vê na imagem; descrições "visual" e "manual" nunca são sobrescritas.
Uso: describe_auto.py [--force-auto]     (--force-auto refaz também as automáticas)
"""

import json
import re
import sqlite3
import sys
import urllib.parse
from pathlib import Path

# Raiz da skill
ROOT = Path(__file__).resolve().parents[2]
# Catálogo do banco privado, banco de dados e lista de assuntos
CATALOG = ROOT / "database" / "image_catalog.json"
# Banco privado
DATABASE = ROOT / "database" / "assets.db"
# Código com os assuntos e os títulos
SUBJECTS = ROOT / "scripts" / "images" / "subjects.py"
# Quem escreveu descrições que não podem ser trocadas
PROTECTED_AUTHORS = ("visual", "manual")


def wiki_titles(source=None):
    """Mapa assunto -> título legível, lido do código de subjects.py.

    Args:
        source (str): Código de subjects.py.

    Returns:
        dict: Título por assunto.
    """
    text = source if source is not None else SUBJECTS.read_text(encoding="utf8")
    return dict(re.findall(r'^\s*\("([a-z0-9_]+)",\s*"((?:[^"\\]|\\.)*)",', text, re.M))


def clean_title(source_key):
    """'commons.wikimedia.org:File:Foo_Bar baz.png' → 'Foo Bar baz'.

    Args:
        source_key (str): Origem registrada no catálogo.

    Returns:
        str: O título.
    """
    if not source_key or "File:" not in source_key:
        return ""
    title = urllib.parse.unquote(source_key.split("File:", 1)[1])
    title = re.sub(r"\.(png|jpe?g|svg|webp|gif|tiff?|xcf|bmp)$", "", title, flags=re.I)
    return re.sub(r"\s+", " ", title.replace("_", " ").strip())[:140]


def describe(entry, titles):
    """Descrição em português de uma imagem do catálogo.

    Args:
        entry (dict): Registro da imagem no catálogo.
        titles (dict): Título por assunto.

    Returns:
        str: A descrição.
    """
    subject, source = entry.get("subject") or "", entry.get("source_key") or ""
    subject_name = titles.get(subject) or subject.replace("_", " ")
    if source.startswith("simpleicons.org:"):
        return f"Logo da marca {source.split(':', 1)[1]} (Simple Icons, ícone monocromático na cor oficial)."
    if source.startswith("github.com/microsoft/fluentui-emoji"):
        return f"Emoji 3D (Fluent Emoji): {source.split(': ', 1)[-1]}."
    title, kind = clean_title(source), entry.get("kind")
    if kind == "logo":
        return f"Logo/ícone de {subject_name} (arquivo: {title})." if title else f"Logo/ícone de {subject_name}."
    if kind == "tela" and "frame" in (entry.get("tags") or []):
        return f"Quadro extraído de vídeo sobre {subject_name}."
    prefix = {"tela": "Captura de tela", "foto": "Foto", "obj": "Objeto/produto"}.get(kind)
    if prefix is None:
        return f"Imagem de {subject_name}."
    return f"{prefix} — {title} (assunto: {subject_name})." if title else f"{prefix} (assunto: {subject_name})."


def needs_description(entry, force):
    """A imagem precisa (ou pode) receber descrição automática?

    Args:
        entry (dict): Registro da imagem no catálogo.
        force (bool): Refaz também as automáticas.

    Returns:
        bool: True se deve ser descrita.
    """
    if not entry.get("description"):
        return True
    return entry.get("description_by") not in PROTECTED_AUTHORS and (force or entry.get("description_by") != "auto")


def sync_db(catalog, database=None):
    """Copia as descrições do catálogo para o banco, criando as colunas se faltarem.

    Args:
        catalog (dict): Catálogo completo.
        database (Path): Banco privado.
    """
    database = Path(database or DATABASE)
    if not database.exists():
        return
    connection = sqlite3.connect(database, timeout=60)
    columns = {row[1] for row in connection.execute("PRAGMA table_info(assets)")}
    for column in ("description", "description_by"):
        if column not in columns:
            connection.execute(f"ALTER TABLE assets ADD COLUMN {column} TEXT")
    rows = [(entry["description"], entry.get("description_by"), name) for name, entry in catalog["images"].items() if entry.get("description")]
    connection.executemany("UPDATE assets SET description=?, description_by=? WHERE name=?", rows)
    connection.commit()
    connection.close()
    print(f"banco atualizado: {len(rows)} linhas")


def main(force=False):
    """Descreve o que falta, grava o catálogo e sincroniza o banco.

    Args:
        force (bool): Refaz também as automáticas.
    """
    catalog = json.loads(CATALOG.read_text(encoding="utf8"))
    titles, written = wiki_titles(), 0
    for entry in catalog["images"].values():
        if needs_description(entry, force):
            entry["description"], entry["description_by"] = describe(entry, titles), "auto"
            written += 1
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf8")
    print(f"{written} descrições automáticas gravadas no catálogo")
    sync_db(catalog)


if __name__ == "__main__":
    main("--force-auto" in sys.argv)
