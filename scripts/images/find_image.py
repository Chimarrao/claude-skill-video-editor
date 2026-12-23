#!/usr/bin/env python3
"""Procura imagens no catálogo do banco privado.

Uso: find_image.py windows xp                          tudo que casa com as palavras (assunto, nome, tags, descrição)
     find_image.py linux --kind logo --aspect square
     find_image.py beos --sheet /tmp/beos.png          também gera a folha de contato
     find_image.py --subjects                          lista os assuntos e quantas imagens cada um tem
Filtros: --kind logo|tela|foto|obj, --aspect tall|square|wide|ultrawide, --min-width N, --strict (só verificadas), --all (inclui descartadas).
"CONFIRA" marca imagem que pode estar fora do assunto; "USO-JUSTO", imagem não livre. Para as imagens públicas, use image_catalog.py find.
"""

import argparse
import collections
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "database" / "image_catalog.json"
# Máximo de imagens na folha de contato
SHEET_LIMIT = 60


def quality_of(entry):
    """Qualidade registrada; sem registro, vale "ok"."""
    return entry.get("quality", "ok")


def searchable_text(name, entry):
    """Texto onde as palavras são procuradas."""
    parts = [entry["subject"].replace("_", " "), name.replace("_", " "), *entry.get("tags", []), entry.get("description", "")]
    return " ".join(parts).lower()


def search(images, words, kind=None, aspect=None, min_width=0, strict=False, include_low=False):
    """Imagens que têm todas as palavras e passam nos filtros, por assunto, tipo e nome."""
    found = []
    for name, entry in images.items():
        quality = quality_of(entry)
        wrong_quality = (quality.startswith("low") and not include_low) or (strict and quality != "ok")
        wrong_shape = (kind and entry["kind"] != kind) or (aspect and entry["aspect_class"] != aspect) or entry["width"] < min_width
        if not wrong_quality and not wrong_shape and all(word.lower() in searchable_text(name, entry) for word in words):
            found.append(entry)
    return sorted(found, key=lambda entry: (entry["subject"], entry["kind"], entry["name"]))


def subject_counts(images, include_low=False):
    """Quantidade de imagens por assunto."""
    return collections.Counter(entry["subject"] for entry in images.values() if include_low or not quality_of(entry).startswith("low"))


def describe(entry):
    """Linha do resultado."""
    flags = ("CONFIRA " if quality_of(entry).startswith("check") else "") + ("USO-JUSTO " if entry["nonfree"] else "")
    return f"{entry['name']:38} {entry['width']:>5}x{entry['height']:<5} {entry['kind']:5} {entry['aspect_class']:9} {flags}{entry['license'][:28]}"


def main(arguments=None):
    """Busca e mostra o resultado."""
    parser = argparse.ArgumentParser(description="Busca no catálogo do banco de imagens")
    parser.add_argument("words", nargs="*")
    parser.add_argument("--kind")
    parser.add_argument("--aspect")
    parser.add_argument("--min-width", type=int, default=0)
    parser.add_argument("--all", action="store_true", help="inclui as descartadas")
    parser.add_argument("--strict", action="store_true", help="só as verificadas")
    parser.add_argument("--sheet")
    parser.add_argument("--subjects", action="store_true")
    options = parser.parse_args(arguments)
    images = json.loads(CATALOG.read_text(encoding="utf8"))["images"]
    if options.subjects:
        for subject, count in sorted(subject_counts(images, options.all).items()):
            print(f"{subject:34} {count}")
        return
    found = search(images, options.words, options.kind, options.aspect, options.min_width, options.strict, options.all)
    print("\n".join(describe(entry) for entry in found))
    print(f"\n{len(found)} imagem(ns)")
    if options.sheet and found:
        patterns = ",".join(f"{entry['name']}.*" for entry in found[:SHEET_LIMIT])
        subprocess.run([sys.executable, str(Path(__file__).with_name("sheet.py")), patterns, options.sheet], check=True)


if __name__ == "__main__":
    main()
