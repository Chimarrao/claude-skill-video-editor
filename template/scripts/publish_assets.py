#!/usr/bin/env python3
"""Copia para o banco privado da skill as imagens deste projeto que ainda não existem lá, para outros projetos usarem.

Uso, em animacao/: publish_assets.py
"""

import shutil
import sys
from pathlib import Path

# Onde o banco fica, a partir da pasta que contém .claude
LIBRARY = Path(".claude/skills/animacao-narracao/images/private/originals")


def find_library(start):
    """Sobe as pastas a partir de `start` até achar o banco; None se não existir.

    Args:
        start (Path): Pasta de partida.

    Returns:
        Optional[Path]: O banco, ou None.
    """
    start = Path(start).resolve()
    return next((folder / LIBRARY for folder in (start, *start.parents) if (folder / LIBRARY).is_dir()), None)


def is_generated(name):
    """Imagens que os scripts recriam sozinhos não vão para o banco.

    Args:
        name (str): Nome.

    Returns:
        bool: True se é gerada.
    """
    return name.startswith(("ic-", "placeholder")) or name.endswith("-mono.svg")


def publish(images_dir, library):
    """Copia as imagens novas. Devolve quantas foram.

    Args:
        images_dir (Path): Pasta de imagens do projeto.
        library (Path): O banco.

    Returns:
        int: Quantidade de imagens.
    """
    new_files = [path for path in sorted(Path(images_dir).glob("*")) if path.is_file() and not is_generated(path.name) and not (library / path.name).exists()]
    for path in new_files:
        shutil.copy(path, library / path.name)
    return len(new_files)


def main():
    """Publica as imagens de src/images."""
    library = find_library(Path.cwd())
    if library is None:
        sys.exit("biblioteca de assets não encontrada")
    print(f"{publish('src/images', library)} imagem(ns) nova(s) publicadas em {library}")


if __name__ == "__main__":
    main()
