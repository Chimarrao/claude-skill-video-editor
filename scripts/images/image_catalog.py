#!/usr/bin/env python3
"""Catálogo das imagens públicas (images/public): logos, fotos e ícones, cada variação com nome próprio.

Estrutura das pastas:
    images/public/logos/<empresa>/<produto>/<versão>/<layout>_<cor>.png
    images/public/photos/<tema>/<tipo>/<geração>/<descrição>.jpg
    images/public/icons/<conceito>.png
    images/public/catalog.json      tamanho, origem, licença e autor de cada arquivo + apelidos curtos

Layouts de logo: `icon` (só o símbolo), `wordmark` (só a escrita), `icon_wordmark_right` (escrita ao lado),
`icon_wordmark_below` (escrita abaixo).

Uso:
    image_catalog.py find windows 10            lista as variações que casam com as palavras
    image_catalog.py pick debian --use bubble   mostra qual variação seria escolhida para aquele uso
    image_catalog.py check                      gate: tamanho mínimo, arquivo ausente, arquivo fora do catálogo
    image_catalog.py add <arquivo> <destino>    inclui uma imagem (ex.: destino logos/microsoft/windows/10/icon_blue)
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

# Raiz da skill (três níveis acima deste arquivo)
SKILL_ROOT = Path(__file__).resolve().parents[2]
# Pasta das imagens versionadas no git
PUBLIC_DIR = SKILL_ROOT / "images" / "public"
# Nome do índice dentro da pasta pública
CATALOG_NAME = "catalog.json"
# Menor lado MAIOR aceito, em pixels (regra do usuário: logo sempre acima de 500 px)
MIN_SIDE = 500
# Extensões de imagem aceitas no catálogo
EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
# Layouts possíveis, do mais específico para o mais genérico (a ordem importa ao ler o nome do arquivo)
LAYOUTS = ("icon_wordmark_right", "icon_wordmark_below", "wordmark", "icon")
# Para cada uso na tela, a ordem de preferência dos layouts
LAYOUTS_BY_USE = {
    "bubble": ("icon", "icon_wordmark_below", "icon_wordmark_right", "wordmark"),
    "card": ("icon_wordmark_below", "icon", "icon_wordmark_right", "wordmark"),
    "header": ("icon_wordmark_right", "wordmark", "icon_wordmark_below", "icon"),
}
# Cores que somem no fundo escuro dos vídeos: só entram quando não há outra
DARK_COLORS = ("black", "gray")


class CatalogError(Exception):
    """Erro de uso do catálogo (imagem inexistente, pequena demais ou destino inválido)."""


def load_catalog(public_dir=PUBLIC_DIR):
    """Lê o índice de `public_dir` e devolve o dicionário com as chaves `images` e `aliases`."""
    # Caminho do índice em disco
    catalog_path = Path(public_dir) / CATALOG_NAME
    return json.loads(catalog_path.read_text(encoding="utf8"))


def save_catalog(catalog, public_dir=PUBLIC_DIR):
    """Grava o índice com as imagens em ordem alfabética, para o diff do git ficar legível."""
    catalog["images"].sort(key=lambda image: image["path"])
    catalog["aliases"] = dict(sorted(catalog["aliases"].items()))
    # Texto final do índice
    text = json.dumps(catalog, ensure_ascii=False, indent=1)
    (Path(public_dir) / CATALOG_NAME).write_text(text, encoding="utf8")


def identifier(image):
    """Identificador da imagem: o caminho sem a extensão (ex.: `logos/debian/icon_red`)."""
    return image["path"].rsplit(".", 1)[0]


def parse_variant(name):
    """Separa `icon_blue_2` em (`icon`, `blue`). Nome fora do padrão devolve layout `other` e cor vazia."""
    for layout in LAYOUTS:
        if name == layout or name.startswith(layout + "_"):
            # O que sobra depois do layout: cor e, às vezes, um número ou detalhe
            rest = name[len(layout) + 1 :]
            return layout, rest.split("_")[0]
    return "other", ""


def folder_images(catalog, folder):
    """Imagens que estão DIRETAMENTE na pasta (as de versões e subprodutos não contam)."""
    # Prefixo com a barra final, para `linux` não casar com `linux_mint`
    prefix = folder.rstrip("/") + "/"
    return [image for image in catalog["images"] if image["path"].startswith(prefix) and "/" not in image["path"][len(prefix) :]]


def rank_variant(image, use):
    """Nota da variação para um uso (menor é melhor): layout, contraste no fundo escuro e nome mais simples."""
    # Nome do arquivo sem pasta e sem extensão
    name = identifier(image).rsplit("/", 1)[1]
    layout, color = parse_variant(name)
    order = LAYOUTS_BY_USE[use]
    layout_rank = order.index(layout) if layout in order else len(order)
    # Nome mais simples = variação principal (sem número ou detalhe no fim)
    return layout_rank, color in DARK_COLORS, name.count("_"), name


def resolve(catalog, name, use="bubble"):
    """Encontra a imagem certa para `name`, ou devolve None.

    `name` pode ser: um apelido (`debian`), o caminho completo (`logos/debian/icon_red`) ou só a pasta
    (`microsoft/windows/10`); no caso da pasta, a variação é escolhida pelo uso.
    """
    if use not in LAYOUTS_BY_USE:
        raise CatalogError(f"uso desconhecido: {use} (opções: {', '.join(LAYOUTS_BY_USE)})")
    # Índice por identificador, para achar o caminho exato
    by_id = {identifier(image): image for image in catalog["images"]}
    # O prefixo `logos/` pode ser omitido
    candidates = (catalog["aliases"].get(name, name), "logos/" + name)
    for candidate in candidates:
        if candidate in by_id:
            return by_id[candidate]
    for candidate in candidates:
        images = folder_images(catalog, candidate)
        if images:
            return min(images, key=lambda image: rank_variant(image, use))
    return None


def find(catalog, words):
    """Imagens cujo caminho (ou apelido) contém TODAS as palavras, sem diferenciar maiúsculas."""
    # Apelidos agrupados pela imagem para a qual apontam
    aliases = {}
    for alias, target in catalog["aliases"].items():
        aliases.setdefault(target, []).append(alias)
    found = []
    for image in catalog["images"]:
        # Texto pesquisável: caminho + apelidos
        haystack = " ".join([identifier(image), *aliases.get(identifier(image), [])]).lower()
        if all(word.lower() in haystack for word in words):
            found.append(image)
    return found


def check(public_dir=PUBLIC_DIR):
    """Gate do catálogo: devolve a lista de problemas (vazia = tudo certo)."""
    from PIL import Image

    public_dir = Path(public_dir)
    catalog = load_catalog(public_dir)
    problems = []
    # Caminhos conhecidos pelo índice
    known = {image["path"] for image in catalog["images"]}
    for image in catalog["images"]:
        image_path = public_dir / image["path"]
        if not image_path.exists():
            problems.append(f"arquivo ausente: {image['path']}")
            continue
        # Tamanho REAL do arquivo, e não o que o índice diz
        with Image.open(image_path) as opened:
            side = max(opened.size)
        if side < MIN_SIDE:
            problems.append(f"menor que {MIN_SIDE}px: {image['path']} ({side}px)")
    for image_path in public_dir.rglob("*"):
        if image_path.suffix.lower() in EXTENSIONS and image_path.relative_to(public_dir).as_posix() not in known:
            problems.append(f"fora do catálogo: {image_path.relative_to(public_dir).as_posix()}")
    # Apelidos que apontam para o nada
    identifiers = {identifier(image) for image in catalog["images"]}
    problems += [f"apelido quebrado: {alias} -> {target}" for alias, target in catalog["aliases"].items() if target not in identifiers]
    return problems


def add_image(source, target, public_dir=PUBLIC_DIR, alias=None, **metadata):
    """Copia `source` para `target` (caminho sem extensão) e registra no índice. Recusa imagem abaixo de MIN_SIDE."""
    from PIL import Image

    source = Path(source)
    with Image.open(source) as opened:
        width, height = opened.size
    if max(width, height) < MIN_SIDE:
        raise CatalogError(f"{source.name} tem {max(width, height)}px; o mínimo é {MIN_SIDE}px")
    if target.split("/")[0] not in ("logos", "photos", "icons") or ".." in target:
        raise CatalogError(f"destino inválido: {target} (começa com logos/, photos/ ou icons/)")
    catalog = load_catalog(public_dir)
    # Caminho final, com a extensão do arquivo de origem
    relative_path = target + source.suffix.lower()
    destination = Path(public_dir) / relative_path
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    catalog["images"] = [image for image in catalog["images"] if identifier(image) != target]
    catalog["images"].append({"path": relative_path, "width": width, "height": height, **metadata})
    if alias:
        catalog["aliases"][alias] = target
    save_catalog(catalog, public_dir)
    return destination


def main(arguments=None):
    """Linha de comando; devolve o código de saída (0 = certo, 1 = problema ou nada encontrado)."""
    parser = argparse.ArgumentParser(description="Catálogo de imagens públicas da skill")
    commands = parser.add_subparsers(dest="command", required=True)
    find_parser = commands.add_parser("find", help="lista variações")
    find_parser.add_argument("words", nargs="+")
    pick_parser = commands.add_parser("pick", help="mostra a variação escolhida para um uso")
    pick_parser.add_argument("name")
    pick_parser.add_argument("--use", default="bubble", choices=sorted(LAYOUTS_BY_USE))
    commands.add_parser("check", help="gate do catálogo")
    add_parser = commands.add_parser("add", help="inclui uma imagem")
    add_parser.add_argument("source")
    add_parser.add_argument("target")
    add_parser.add_argument("--alias")
    add_parser.add_argument("--license", default="marca registrada (uso editorial)")
    add_parser.add_argument("--source-url")
    options = parser.parse_args(arguments)
    if options.command == "check":
        problems = check()
        print("\n".join(problems) or "CATÁLOGO: ok")
        return 1 if problems else 0
    if options.command == "add":
        try:
            print(add_image(options.source, options.target, alias=options.alias, license=options.license, source_url=options.source_url))
        except CatalogError as error:
            print(f"!! {error}")
            return 1
        return 0
    catalog = load_catalog()
    if options.command == "pick":
        image = resolve(catalog, options.name, options.use)
        print(image["path"] if image else f"nada encontrado para {options.name}")
        return 0 if image else 1
    images = find(catalog, options.words)
    print("\n".join(f"{image['path']}  {image['width']}x{image['height']}" for image in images) or "nada encontrado")
    return 0 if images else 1


if __name__ == "__main__":
    sys.exit(main())
