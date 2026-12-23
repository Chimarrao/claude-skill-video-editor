"""Variações de lista: o código de cada uma, o código comum a todas e a miniatura."""

import base64
import re
import shutil
import time
from pathlib import Path

from asset_store import store

# Linha que abre cada variação no arquivo
MARKER = re.compile(r"^// ---------- (V\d+): (.+?) ---------- *$", re.M)
# Começo da lista de variações no código
LIST_START = "const VARS: [string, string, string, (r: Node) => ThreadGenerator][] = [\n"
# Onde as variações são gravadas
DEFAULT_OUTPUT = "src/scenes/variations.tsx"


def connect():
    """Banco com as tabelas de variações.

    Returns:
        sqlite3.Connection: A conexão.
    """
    connection = store.connect()
    prepare(connection)
    return connection


def prepare(connection):
    """Cria as tabelas que faltarem.

    Args:
        connection (sqlite3.Connection): Conexão com o banco.
    """
    connection.execute(
        """CREATE TABLE IF NOT EXISTS list_variations(id TEXT PRIMARY KEY, name TEXT, usage TEXT, description TEXT, code TEXT, thumb_base64 TEXT,
        chosen INTEGER DEFAULT 0, note TEXT, origin TEXT, created TEXT, thumb_file TEXT)"""
    )
    connection.execute("CREATE TABLE IF NOT EXISTS variation_base(key TEXT PRIMARY KEY, code TEXT)")
    if "thumb_file" not in {row[1] for row in connection.execute("PRAGMA table_info(list_variations)")}:
        connection.execute("ALTER TABLE list_variations ADD COLUMN thumb_file TEXT")


def thumb_reference(variation):
    """Caminho da miniatura, relativo à skill.

    Args:
        variation (str): Código da variação, como V07.

    Returns:
        str: O caminho.
    """
    return f"images/private/variations/{variation}.png"


def copy_thumb(folder, variation):
    """Copia a miniatura da pasta, se houver. Devolve a referência ou None.

    Args:
        folder (Path): Pasta.
        variation (str): Código da variação, como V07.

    Returns:
        Optional[str]: A referência, ou None.
    """
    source = Path(folder) / f"{variation}.png" if folder else None
    if not source or not source.exists():
        return None
    target = store.ROOT / thumb_reference(variation)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(source, target)
    return thumb_reference(variation)


def save_variant(file, thumbs=None, origin=""):
    """Guarda as variações de um .tsx, separadas pelos marcadores `// ---------- V01: Nome ----------`. Preserva a escolha já feita.

    Args:
        file (str): Caminho do arquivo.
        thumbs (Optional[str]): Pasta das miniaturas.
        origin (str): De onde veio.
    """
    source = Path(file).read_text(encoding="utf8")
    markers, table = list(MARKER.finditer(source)), re.search(r"^const VARS", source, re.M)
    if not markers or not table:
        raise SystemExit("o arquivo precisa dos marcadores '// ---------- Vnn: Nome ----------' e da lista VARS")
    labels = {match[1]: (match[2], match[3]) for match in re.finditer(r"\['(V\d+)', '([^']*)', '([^']*)', v\d+\]", source)}
    connection = connect()
    for key, code in (("helpers", source[: markers[0].start()]), ("main", source[source.index("export default makeScene2D") :])):
        store.insert(connection, "variation_base", {"key": key, "code": code}, replace=True)
    ends = [marker.start() for marker in markers[1:]] + [table.start()]
    for marker, end in zip(markers, ends):
        variation, description = marker.groups()
        name, usage = labels.get(variation, (description, ""))
        chosen, note = connection.execute("SELECT chosen, note FROM list_variations WHERE id=?", (variation,)).fetchone() or (0, "")
        store.insert(connection, "list_variations", {
            "id": variation, "name": name, "usage": usage, "description": description, "code": source[marker.start() : end].rstrip() + "\n", "thumb_file": copy_thumb(thumbs, variation),
            "chosen": chosen, "note": note, "origin": origin, "created": time.strftime("%Y-%m-%d %H:%M"),
        }, replace=True)
    connection.commit()
    print(f"{len(markers)} variações salvas em {store.database_path()}")


def list_variants():
    """Mostra as variações; ★ marca a escolhida."""
    for variation, name, usage, chosen, note in connect().execute("SELECT id, name, usage, chosen, note FROM list_variations ORDER BY id"):
        print(f"{variation}  {'★' if chosen else ' '} {name:28s} {usage}" + (f"  [{note}]" if note else ""))


def choose_variant(variation, note=""):
    """Marca uma variação como escolhida.

    Args:
        variation (str): Código da variação, como V07.
        note (str): Observação.
    """
    connection = connect()
    connection.execute("UPDATE list_variations SET chosen=1, note=? WHERE id=?", (note, variation))
    connection.commit()
    print("marcada:", variation)


def export_variant(names, destination=DEFAULT_OUTPUT):
    """Remonta um .tsx executável com as variações pedidas ("V07,V03" ou "everything") e copia as logos que elas usam.

    Args:
        names (str): Códigos separados por vírgula, ou everything.
        destination (str): Onde gravar.
    """
    connection = connect()
    base = dict(connection.execute("SELECT key, code FROM variation_base"))
    known = {row[0]: row[1:] for row in connection.execute("SELECT id, name, usage, code FROM list_variations ORDER BY id")}
    chosen = list(known) if names == "everything" else [name.strip() for name in names.split(",")]
    missing = [name for name in chosen if name not in known]
    if missing:
        raise SystemExit(f"variação que não existe: {', '.join(missing)}")
    body = "".join(known[name][2] + "\n" for name in chosen)
    rows = "\n".join(f"  ['{name}', '{known[name][0]}', '{known[name][1]}', v{name[1:]}]," for name in chosen)
    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(f"{base['helpers']}{body}{LIST_START}{rows}\n];\n\n{base['main']}", encoding="utf8")
    print(f"gravado {destination} com {len(chosen)} variações; imagens usadas: {sorted(set(re.findall(r'logo_[a-z0-9_]+', body + base['helpers'])))}")
    images = output.parent.parent / "images"
    if images.is_dir():
        from asset_store.images import export_assets

        export_assets("logo_%", str(images))


def externalize_thumbs(connection):
    """Passa as miniaturas de um banco antigo para arquivos. Devolve quantas.

    Args:
        connection (sqlite3.Connection): Conexão com o banco.

    Returns:
        int: Quantas miniaturas passaram para arquivos.
    """
    prepare(connection)
    rows = connection.execute("SELECT id, thumb_base64 FROM list_variations WHERE thumb_base64 IS NOT NULL").fetchall()
    for variation, encoded in rows:
        path = store.ROOT / thumb_reference(variation)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(encoded))
        connection.execute("UPDATE list_variations SET thumb_file=?, thumb_base64=NULL WHERE id=?", (thumb_reference(variation), variation))
    return len(rows)
