#!/usr/bin/env python3
"""Leva para os catálogos as descrições que a IA de visão gravou no banco (description_by "grok").

Uso: adopt_descriptions.py [--dry-run]

Só lê o banco e só grava os dois catálogos, então pode rodar com a IA ainda trabalhando e ser repetido no fim.
Imagem que no banco é outro arquivo com o mesmo nome fica de fora: a descrição não valeria para a do catálogo.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from asset_store import store  # noqa: E402
from describe_apply import OFF_TOPIC  # noqa: E402

# Marca de quem descreveu olhando a imagem
AUTHOR = "grok"
# Maior diferença de proporção para ainda ser a mesma imagem
SAME_ASPECT = 0.03
# Descrição escrita à mão não é trocada
KEPT_AUTHORS = ("manual", "usuario")
# Aviso no começo da descrição quando a imagem não é do assunto, ou a origem é de outra
WARNING = "⚠"


def is_same_file(row, entry):
    """Diz se a imagem do banco é a mesma do catálogo.

    Args:
        row (Mapping): Linha do banco.
        entry (dict): Registro do catálogo.

    Returns:
        bool: False se o formato ou a proporção forem outros.
    """
    if Path(row["file"] or "").suffix != Path(entry["file"]).suffix:
        return False
    if not (row["width"] and row["height"] and entry.get("width") and entry.get("height")):
        return True
    expected = entry["width"] / entry["height"]
    return abs(row["width"] / row["height"] - expected) / expected <= SAME_ASPECT


def adopt_private(rows, images):
    """Atualiza o catálogo da biblioteca privada.

    Args:
        rows (list): Linhas do banco descritas pela IA.
        images (dict): Imagens do catálogo, por nome.

    Returns:
        tuple: Quantidade alterada e nomes que são outro arquivo.
    """
    changed, different = 0, []
    for row in rows:
        entry = images.get(row["name"])
        if entry is None or entry.get("description_by") in KEPT_AUTHORS:
            continue
        if not is_same_file(row, entry):
            different.append(row["name"])
            continue
        fresh = {"description": row["description"], "description_by": AUTHOR, "tags": list(dict.fromkeys([*entry.get("tags", []), *row["tags"].split()]))}
        if row["description"].startswith(WARNING) and (entry.get("quality") or "ok") == "ok":
            fresh["quality"] = OFF_TOPIC
        changed += any(entry.get(key) != value for key, value in fresh.items())
        entry.update(fresh)
    return changed, different


def adopt_public(rows, images):
    """Atualiza o catálogo da biblioteca pública, onde o nome é o caminho sem extensão.

    Args:
        rows (list): Linhas do banco descritas pela IA.
        images (list): Imagens do catálogo.

    Returns:
        int: Quantidade alterada.
    """
    by_name, changed = {image["path"].rsplit(".", 1)[0]: image for image in images}, 0
    for row in rows:
        image = by_name.get(row["name"])
        text = row["description"].lstrip(f"{WARNING} ")
        if image is not None and image.get("description") != text:
            image["description"], changed = text, changed + 1
    return changed


def save(path, data, sort_keys):
    """Grava um catálogo sem risco de deixá-lo pela metade.

    Args:
        path (Path): O arquivo.
        data (dict): O conteúdo.
        sort_keys (bool): Se as chaves vão em ordem alfabética.
    """
    unfinished = path.with_suffix(".tmp")
    ending = "\n" if path.read_text(encoding="utf8").endswith("\n") else ""
    unfinished.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=sort_keys) + ending, encoding="utf8")
    unfinished.replace(path)


def main(arguments=None):
    """Executa o comando.

    Args:
        arguments (Optional[list]): Argumentos; None usa os do programa.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="só mostra o que mudaria")
    options = parser.parse_args(arguments)
    columns = ("name", "file", "width", "height", "tags", "description")
    query = f"SELECT {', '.join(columns)} FROM assets WHERE description_by=? AND description<>''"
    rows = [dict(zip(columns, values)) for values in store.connect().execute(query, (AUTHOR,))]
    private_file, public_file = store.ROOT / "database" / "image_catalog.json", store.ROOT / "images" / "public" / "catalog.json"
    private, public = (json.loads(path.read_text(encoding="utf8")) for path in (private_file, public_file))
    changed, different = adopt_private(rows, private["images"])
    published = adopt_public(rows, public["images"])
    if not options.dry_run:
        save(private_file, private, sort_keys=True)
        save(public_file, public, sort_keys=False)
    print(f"{len(rows)} descritas · biblioteca privada: {changed} atualizada(s) · pública: {published}")
    if different:
        print(f"{len(different)} de fora, porque no banco são outro arquivo: {', '.join(sorted(different)[:8])}…")


if __name__ == "__main__":
    main()
