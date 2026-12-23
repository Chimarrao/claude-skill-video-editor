#!/usr/bin/env python3
"""Busca logos no Wikimedia Commons e baixa as candidatas para conferência.

Uso: search_commons_logo.py <pasta de saída> "<consulta>" ["<consulta>" ...] [--n 3]

Grava <consulta>_<k>.png e um .txt com título e página de origem. Confira com logo_sheet.py (fundo claro e escuro) e só então
registre a escolhida: scripts/images/image_catalog.py add
"""

import argparse
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

# O Wikimedia exige identificação; sem ela a busca é recusada
HEADERS = {"User-Agent": "animacao-narracao/1.0 (https://github.com/Chimarrao/claude-skill-video-editor)"}
# Endereço da API do Wikimedia Commons
API = "https://commons.wikimedia.org/w/api.php"
# Largura pedida: o gate de imagens exige pelo menos 500 px no maior lado
WIDTH = 1000
# Pausa entre chamadas, em segundos, para não estourar o limite do servidor
PAUSE = 3


def fetch(url):
    """Baixa uma URL e devolve os bytes.

    Args:
        url (str): Endereço.

    Returns:
        bytes: O conteúdo.
    """
    return urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=40).read()


def slug_of(query):
    """Consulta em forma de nome de arquivo.

    Args:
        query (str): Texto procurado.

    Returns:
        str: O nome.
    """
    return re.sub(r"\W+", "_", query.lower()).strip("_")[:40]


def search_url(query, limit):
    """Endereço da busca de arquivos, já pedindo a miniatura em PNG.

    Args:
        query (str): Texto procurado.
        limit (int): Máximo de resultados.

    Returns:
        str: O endereço.
    """
    parameters = {
        "action": "query", "format": "json", "generator": "search", "gsrsearch": query, "gsrnamespace": 6, "gsrlimit": limit,
        "prop": "imageinfo", "iiprop": "url|size|mime", "iiurlwidth": WIDTH,
    }
    return f"{API}?{urllib.parse.urlencode(parameters)}"


def candidates(response):
    """(título, endereço da imagem, página) de cada resultado, na ordem de relevância.

    Args:
        response (dict): Resposta da busca.

    Yields:
        tuple: Título, endereço da imagem e página.
    """
    pages = sorted(response.get("query", {}).get("pages", {}).values(), key=lambda page: page.get("index", 0))
    for page in pages:
        info = page["imageinfo"][0]
        yield page["title"], info.get("thumburl") or info["url"], info["descriptionurl"]


def main(arguments=None):
    """Busca cada consulta e grava as candidatas; um erro numa delas não interrompe as outras.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    parser = argparse.ArgumentParser(description="Busca logos no Wikimedia Commons")
    parser.add_argument("output", type=Path)
    parser.add_argument("queries", nargs="+")
    parser.add_argument("--n", type=int, default=3, help="candidatas por consulta")
    options = parser.parse_args(arguments)
    options.output.mkdir(parents=True, exist_ok=True)
    for query in options.queries:
        time.sleep(PAUSE)
        try:
            response = json.loads(fetch(search_url(query, options.n)))
        except (OSError, ValueError) as error:
            print("ERRO", query, error)
            continue
        for index, (title, image_url, page_url) in enumerate(candidates(response)):
            time.sleep(PAUSE)
            target = options.output / f"{slug_of(query)}_{index}.png"
            try:
                target.write_bytes(fetch(image_url))
            except OSError as error:
                print("falhou", title, error)
                continue
            target.with_suffix(".txt").write_text(f"{title}\n{page_url}\n", encoding="utf8")
            print(target, "<-", title)


if __name__ == "__main__":
    main()
