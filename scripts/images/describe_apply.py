#!/usr/bin/env python3
"""Aplica descrições escritas olhando a imagem ao catálogo do banco e ao assets.db.

Uso: describe_apply.py lote.json [--map mapa.json] [--manual]
  lote.json  {"nome da imagem": "descrição"}, ou linhas "nome<TAB>descrição"
  --map      as chaves do lote são os números da folha de describe_sheet.py
  --manual   marca a descrição como "manual" em vez de "visual"

Descrição que começa com "⚠" diz que a imagem não combina com o assunto: a qualidade vira "check:fora-do-assunto".
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import describe_auto  # noqa: E402

# Qualidade dada às imagens que não combinam com o assunto
OFF_TOPIC = "check:fora-do-assunto"


def parse_batch(text, number_map=None):
    """Lê o lote nos dois formatos e troca números por nomes quando há mapa.

    Args:
        text (str): Texto.
        number_map (Optional[dict]): Nome de cada número da folha.

    Returns:
        dict: Descrição por nome.
    """
    text = text.strip()
    batch = json.loads(text) if text.startswith("{") else dict(line.split("\t", 1) for line in text.splitlines() if "\t" in line)
    return {(number_map or {}).get(key, key): value for key, value in batch.items()}


def apply_batch(images, batch, author):
    """Grava as descrições em `images`. Devolve (aplicadas, nomes não encontrados).

    Args:
        images (dict): Imagens do catálogo, por nome.
        batch (dict): Descrição por nome.
        author (str): Quem descreveu.

    Returns:
        tuple: Quantidade aplicada e nomes não encontrados.
    """
    applied = missing = 0
    for name, description in batch.items():
        entry = images.get(name)
        if entry is None:
            missing += 1
            continue
        entry["description"], entry["description_by"] = description.strip(), author
        if entry["description"].startswith("⚠") and (entry.get("quality") or "ok") == "ok":
            entry["quality"] = OFF_TOPIC
        applied += 1
    return applied, missing


def main(arguments=None):
    """Aplica o lote e sincroniza o banco.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    parser = argparse.ArgumentParser(description="Aplica descrições visuais ao catálogo")
    parser.add_argument("batch", type=Path)
    parser.add_argument("--map", type=Path)
    parser.add_argument("--manual", action="store_true")
    options = parser.parse_args(arguments)
    number_map = json.loads(options.map.read_text(encoding="utf8")) if options.map else None
    catalog_file = Path(describe_auto.CATALOG)
    catalog = json.loads(catalog_file.read_text(encoding="utf8"))
    author = "manual" if options.manual else "visual"
    applied, missing = apply_batch(catalog["images"], parse_batch(options.batch.read_text(encoding="utf8"), number_map), author)
    catalog_file.write_text(json.dumps(catalog, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf8")
    print(f"{applied} descrições {author} aplicadas ({missing} nomes não encontrados)")
    describe_auto.sync_db(catalog)


if __name__ == "__main__":
    main()
