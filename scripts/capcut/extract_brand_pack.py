#!/usr/bin/env python3
"""Extrai o pacote de marca (música, avatar, propaganda e vinheta final) de projetos do CapCut editados à mão.

Uso:
  extract_brand_pack.py --ref "<rascunho com avatar, propaganda e música>" [--ref-ending "<rascunho com a vinheta>"]
      [--avatar NOME] [--promo NOME] [--music NOME] [--ending NOME] [--output private/brand_pack]

NOME é um pedaço do nome que o CapCut deu à predefinição. O pacote é privado: a pasta fica fora do git.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import brand  # noqa: E402

# Papel no pacote -> opção da linha de comando, quando o nome difere
FLAG_NAMES = {"final": "ending"}


def build_parser():
    """Opções da linha de comando; os nomes padrão vêm de brand.DEFAULT_NAMES.

    Returns:
        argparse.ArgumentParser: O leitor de opções.
    """
    parser = argparse.ArgumentParser(description="Extrai o pacote de marca de um rascunho do CapCut")
    parser.add_argument("--ref", required=True)
    parser.add_argument("--ref-ending", default=None)
    for role, default in brand.DEFAULT_NAMES.items():
        flags = {f"--{FLAG_NAMES.get(role, role)}", f"--{role}"}
        parser.add_argument(*sorted(flags), dest=role, default=default)
    parser.add_argument("--output", default=str(brand.DEFAULT_PACK))
    return parser


def main(arguments=None):
    """Lê as opções e extrai o pacote.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    options = build_parser().parse_args(arguments)
    names = {role: getattr(options, role) for role in brand.DEFAULT_NAMES}
    brand.extract(options.ref, options.ref_ending, names, options.output)


if __name__ == "__main__":
    main()
