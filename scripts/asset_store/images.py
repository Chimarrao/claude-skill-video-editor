"""Imagens do banco: importar, listar, exportar e espelhar a biblioteca pública."""

import base64
import io
import json
import mimetypes
import os
import re
import time
from pathlib import Path

from PIL import Image

from asset_store import store

# Extensões aceitas
EXTENSIONS = ("png", "jpg", "jpeg", "webp", "svg", "gif")
# Imagem maior que isto é reduzida ao entrar no banco; o original fica em images/private/originals
MAX_SIDE, MAX_BYTES = 1600, 600_000
# Qualidade do JPEG gravado, de 0 a 100
JPEG_QUALITY = 85
# Categoria pelo começo do nome
CATEGORY_BY_PREFIX = (("logo_", "logo"), ("foto_", "person"), ("tela_", "screen"), ("ic-", "icon"), ("placeholder", "placeholder"))
# Categoria do banco para cada tipo do catálogo
CATEGORY_BY_KIND = {"logo": "logo", "tela": "screen", "foto": "photo", "obj": "object"}
# Pasta de cada categoria
FOLDER_BY_CATEGORY = {"logo": "logos", "icon": "logos", "screen": "screens", "photo": "photos", "person": "people", "object": "objects"}
# Pasta da biblioteca pública -> (categoria, tipo)
PUBLIC_KINDS = {"logos": ("logo", "logo"), "icons": ("icon", "icone"), "photos": ("photo", "foto")}
# Dados copiados do catálogo da colheita
CATALOG_FIELDS = ("subject", "kind", "tags", "license", "source_url", "aspect", "nonfree", "quality", "description", "description_by")
# Dados que uma revisão preserva
REVIEWED_FIELDS = ("tags", "description", "description_by")
# Quem descreveu a imagem olhando para ela no próprio banco, e não no catálogo
REVIEWERS = ("grok", "usuario")
# Diferença de proporção a partir da qual o catálogo fala de outro arquivo com o mesmo nome
MAX_ASPECT_CHANGE = 0.03


def bank_folder():
    """Pasta dos arquivos do banco.

    Returns:
        Path: A pasta.
    """
    return store.ROOT / "images" / "private" / "bank"


def category(name):
    """Categoria pelo começo do nome.

    Args:
        name (str): Nome.

    Returns:
        str: A categoria.
    """
    return next((value for prefix, value in CATEGORY_BY_PREFIX if name.startswith(prefix)), "object")


def dimensions(path, extension):
    """(largura, altura) em pixels, ou (None, None) se não der para medir. Em SVG, usa o viewBox.

    Args:
        path (Path): Caminho do arquivo.
        extension (str): Extensão do arquivo.

    Returns:
        tuple: Largura e altura, ou (None, None).
    """
    if extension == "svg":
        box = re.search(r'viewBox="[\d.\-]+ [\d.\-]+ ([\d.]+) ([\d.]+)"', Path(path).read_text(encoding="utf8", errors="ignore"))
        return (int(float(box.group(1))), int(float(box.group(2)))) if box else (None, None)
    try:
        with Image.open(path) as image:
            return image.size
    except OSError:
        return None, None


def bank_reference(name, extension, kind, subject=None):
    """Caminho da imagem no banco, relativo à skill: pasta do tipo e do assunto. Sem assunto, deduz do nome.

    Args:
        name (str): Nome.
        extension (str): Extensão do arquivo.
        kind (str): Tipo.
        subject (Optional[str]): Assunto.

    Returns:
        str: O caminho.
    """
    folder = subject or re.sub(r"^(logo|foto|tela|obj)_", "", re.sub(r"_\d+$", "", name))
    folder = re.sub(r"[^a-z0-9_.]", "_", folder.lower()).removeprefix("si_")
    return f"images/private/bank/{FOLDER_BY_CATEGORY.get(kind, 'objects')}/{folder}/{name}.{extension}"


def write_bank_file(reference, data):
    """Grava os bytes da imagem no caminho do banco.

    Args:
        reference (str): Caminho relativo à skill.
        data (bytes): Conteúdo.
    """
    path = store.ROOT / reference
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def compact_for_db(path, extension):
    """Bytes a guardar: imagem grande sai reduzida e recomprimida, se isso a deixar menor.

    Args:
        path (Path): Caminho do arquivo.
        extension (str): Extensão do arquivo.

    Returns:
        tuple: Bytes e extensão.
    """
    raw = Path(path).read_bytes()
    if extension in ("svg", "gif"):
        return raw
    try:
        image = Image.open(io.BytesIO(raw))
        if len(raw) <= MAX_BYTES and max(image.size) <= MAX_SIDE:
            return raw
        image.load()
    except OSError:
        return raw
    if max(image.size) > MAX_SIDE:
        image.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    output = io.BytesIO()
    if extension in ("jpg", "jpeg"):
        image.convert("RGB").save(output, "JPEG", quality=JPEG_QUALITY, optimize=True)
    elif extension == "webp":
        image.save(output, "WEBP", quality=JPEG_QUALITY)
    else:
        image.save(output, "PNG", optimize=True)
    return min(raw, output.getvalue(), key=len)


# ---------- importar ----------
def catalog_row(entry):
    """Dados do catálogo no formato das colunas do banco.

    Args:
        entry (dict): Registro da imagem no catálogo.

    Returns:
        dict: Valores por coluna.
    """
    row = {field: entry.get(field) for field in CATALOG_FIELDS}
    return {**row, "tags": " ".join(entry.get("tags", [])), "nonfree": int(bool(entry.get("nonfree"))), "quality": entry.get("quality", "ok"), "license": entry.get("license", ""), "source_url": entry.get("source_url", "")}


def is_same_picture(entry, width, height):
    """O catálogo fala deste arquivo, ou de outro com o mesmo nome? A proporção denuncia.

    Args:
        entry (dict): Registro da imagem no catálogo.
        width (int): Largura, em pixels.
        height (int): Altura, em pixels.

    Returns:
        bool: True se a proporção combina, ou se não dá para comparar.
    """
    aspect = entry.get("aspect")
    return not (aspect and width and height) or abs(width / height - aspect) / aspect <= MAX_ASPECT_CHANGE


def update_from_catalog(connection, name, entry):
    """Atualiza os dados de uma imagem já importada, sem apagar o que foi revisado.

    Args:
        connection (sqlite3.Connection): Conexão com o banco.
        name (str): Nome.
        entry (dict): Registro da imagem no catálogo.
    """
    width, height, reviewer = connection.execute("SELECT width, height, description_by FROM assets WHERE name=?", (name,)).fetchone()
    if not is_same_picture(entry, width, height):
        return
    row = catalog_row(entry)
    if reviewer in REVIEWERS:
        row = {field: value for field, value in row.items() if field not in REVIEWED_FIELDS}
    connection.execute(f"UPDATE assets SET {', '.join(f'{field}=?' for field in row)} WHERE name=?", (*row.values(), name))


def import_image(connection, path, entry):
    """Inclui uma imagem nova: arquivo no banco de imagens e linha na tabela.

    Args:
        connection (sqlite3.Connection): Conexão com o banco.
        path (Path): Caminho do arquivo.
        entry (dict): Registro do catálogo; vazio se não houver.
    """
    name, extension = path.stem, path.suffix[1:].lower()
    width, height = dimensions(path, extension)
    if entry and not is_same_picture(entry, width, height):
        entry = None
    kind = CATEGORY_BY_KIND.get(entry["kind"]) if entry else category(name)
    reference, data = bank_reference(name, extension, kind, entry["subject"] if entry else None), compact_for_db(path, extension)
    write_bank_file(reference, data)
    store.insert(connection, "assets", {
        "name": name, "ext": extension, "mime": mimetypes.guess_type(path.name)[0] or f"image/{extension}", "bytes": len(data), "width": width, "height": height,
        "category": kind, "origin": os.path.relpath(path.parent), "added": time.strftime("%Y-%m-%d"), "file": reference, **(catalog_row(entry) if entry else {}),
    })


def sync(folders):
    """Importa as imagens novas das pastas e espelha a biblioteca pública. Ignora ícones e versões em cinza, que o plano gera.

    Args:
        folders (list): Pastas.
    """
    connection, catalog = store.connect(), store.catalog_images()
    added = sync_public(connection)
    for path in (path for folder in folders for path in sorted(Path(folder).glob("*"))):
        if path.suffix[1:].lower() not in EXTENSIONS or path.stem.endswith("-mono") or path.stem.startswith("ic-"):
            continue
        entry = catalog.get(path.stem)
        if not connection.execute("SELECT 1 FROM assets WHERE name=?", (path.stem,)).fetchone():
            import_image(connection, path, entry)
            added += 1
        elif entry:
            update_from_catalog(connection, path.stem, entry)
    connection.commit()
    print(f"{added} novo(s); total {connection.execute('SELECT COUNT(*) FROM assets').fetchone()[0]}  -> {store.database_path()}")


def public_row(image, size):
    """Linha do banco para uma imagem da biblioteca pública; o nome é o caminho sem extensão.

    Args:
        image (dict): Registro da biblioteca pública.
        size (int): Bytes do arquivo.

    Returns:
        dict: Valores por coluna.
    """
    name, extension = image["path"].rsplit(".", 1)
    kind, *folder = name.split("/")[:-1]
    group, label = PUBLIC_KINDS.get(kind, PUBLIC_KINDS["photos"])
    return {
        "name": name, "ext": extension, "mime": "image/" + ("jpeg" if extension == "jpg" else extension), "bytes": size, "width": image["width"], "height": image["height"],
        "category": group, "origin": "images/public", "added": time.strftime("%Y-%m-%d"), "file": f"images/public/{image['path']}", "subject": "/".join(folder), "kind": label,
        "tags": name.replace("/", " ").replace("_", " "), "license": image.get("license"), "source_url": image.get("source_url"),
        "aspect": round(image["width"] / image["height"], 3), "nonfree": 0, "quality": image.get("quality", "ok"), "description": image.get("description") or image.get("title"),
    }


def sync_public(connection):
    """Espelha images/public/catalog.json no banco. Devolve quantas linhas mudaram.

    Args:
        connection (sqlite3.Connection): Conexão com o banco.

    Returns:
        int: Linhas incluídas, alteradas ou apagadas.
    """
    folder = store.ROOT / "images" / "public"
    if not (folder / "catalog.json").exists():
        return 0
    images = {image["path"].rsplit(".", 1)[0]: image for image in json.loads((folder / "catalog.json").read_text(encoding="utf8"))["images"]}
    known = dict(connection.execute("SELECT name, bytes FROM assets WHERE file LIKE 'images/public/%'"))
    changed = [name for name in images if known.get(name) != (folder / images[name]["path"]).stat().st_size]
    removed = set(known) - set(images)
    connection.executemany("DELETE FROM assets WHERE name=?", [(name,) for name in (*removed, *changed)])
    for name in changed:
        store.insert(connection, "assets", public_row(images[name], (folder / images[name]["path"]).stat().st_size))
    return len(removed) + len(changed)


# ---------- consultar ----------
def list_assets(pattern="%"):
    """Mostra as imagens cujo nome casa com o padrão.

    Args:
        pattern (str): Filtro de nomes, que aceita %.
    """
    query = "SELECT category, name, ext, width, height, bytes FROM assets WHERE name LIKE ? ORDER BY category, name"
    for group, name, extension, width, height, size in store.connect().execute(query, (pattern,)):
        print(f"{group:11} {name:34} {extension:4} {width}x{height}  {size // 1024} KB")


def read_asset(reference, encoded=None):
    """Bytes de uma imagem: do arquivo ou, em bancos antigos, do próprio banco. None se não existir.

    Args:
        reference (Optional[str]): Caminho relativo à skill.
        encoded (Optional[str]): Conteúdo em base64.

    Returns:
        Optional[bytes]: O conteúdo, ou None.
    """
    path = store.ROOT / reference if reference else None
    if path and path.exists():
        return path.read_bytes()
    return base64.b64decode(encoded) if encoded else None


def export_assets(pattern, destination="src/images"):
    """Copia para `destination` as imagens cujo nome casa com o padrão.

    Args:
        pattern (str): Filtro de nomes, que aceita %.
        destination (str): Onde gravar.
    """
    folder, count = Path(destination), 0
    folder.mkdir(parents=True, exist_ok=True)
    for name, extension, encoded, reference in store.connect().execute("SELECT name, ext, base64, file FROM assets WHERE name LIKE ?", (pattern,)):
        data = read_asset(reference, encoded)
        if data is None:
            print(f"  aviso: arquivo de '{name}' não encontrado ({reference}); rode o sync para recriar")
            continue
        path = folder / f"{name}.{extension}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        count += 1
    print(f"{count} arquivo(s) exportado(s) para {destination}")


def externalize():
    """Tira as imagens de dentro de um banco antigo, passa para arquivos e compacta o banco."""
    from asset_store import variations

    connection = store.connect()
    rows = connection.execute("SELECT name, ext, base64, category FROM assets WHERE base64 IS NOT NULL").fetchall()
    for name, extension, encoded, kind in rows:
        reference = bank_reference(name, extension, kind)
        write_bank_file(reference, base64.b64decode(encoded))
        connection.execute("UPDATE assets SET file=?, base64=NULL WHERE name=?", (reference, name))
    thumbs = variations.externalize_thumbs(connection)
    connection.commit()
    connection.execute("VACUUM")
    print(f"{len(rows)} imagem(ns) e {thumbs} miniatura(s) movidas para {bank_folder()}; banco agora com {store.database_path().stat().st_size / 1e6:.1f} MB")
