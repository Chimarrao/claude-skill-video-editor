#!/usr/bin/env python3
"""Catálogo das imagens públicas (images/public): logos, fotos, telas e ícones, cada variação com nome próprio.

Estrutura das pastas:
    images/public/logos/<empresa>/<produto>/<versão>/<layout>_<cor>.png
    images/public/photos/people/<nome_sobrenome>/<ano ou década>_<cena>.jpg
    images/public/photos/<tema>/<tipo>/<geração>/<descrição>.jpg
    images/public/icons/<conceito>.png
    images/public/catalog.json      tamanho, origem, licença, autor, ano e descrição de cada arquivo + apelidos curtos

Layouts de logo: `icon` (só o símbolo), `wordmark` (só a escrita), `icon_wordmark_right` (escrita ao lado),
`icon_wordmark_below` (escrita abaixo).

Uso:
    image_catalog.py find windows 10            lista as variações que casam com as palavras
    image_catalog.py pick debian --use bubble   mostra qual variação seria escolhida para aquele uso
    image_catalog.py pick people/linus_torvalds --year 1995    escolhe a foto mais próxima da época
    image_catalog.py check [--remeasure]        gate: qualidade, arquivo ausente, arquivo fora do catálogo
    image_catalog.py exceptions                 lista as imagens aceitas abaixo do mínimo
    image_catalog.py add <arquivo> <destino>    inclui uma imagem (ex.: destino logos/microsoft/windows/10/icon_blue)

Imagem abaixo do mínimo só entra com --reason e --approved-by (regras em image_quality.py).
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import image_quality  # noqa: E402

# Raiz da skill (três níveis acima deste arquivo)
SKILL_ROOT = Path(__file__).resolve().parents[2]
# Pasta das imagens versionadas no git
PUBLIC_DIR = SKILL_ROOT / "images" / "public"
# Nome do índice dentro da pasta pública
CATALOG_NAME = "catalog.json"
# Pastas de primeiro nível aceitas
TOP_FOLDERS = ("logos", "photos", "screens", "icons")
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
# Distância, em anos, dada à foto sem ano quando a época importa
UNKNOWN_YEAR_DISTANCE = 1000


class CatalogError(Exception):
    """Erro de uso do catálogo (imagem inexistente, de baixa qualidade ou destino inválido)."""


def load_catalog(public_dir=PUBLIC_DIR):
    """Lê o índice.

    Args:
        public_dir (Path): Pasta da biblioteca.

    Returns:
        dict: O índice, com as chaves images (lista) e aliases (apelido -> imagem).
    """
    return json.loads((Path(public_dir) / CATALOG_NAME).read_text(encoding="utf8"))


def save_catalog(catalog, public_dir=PUBLIC_DIR):
    """Grava o índice em ordem alfabética, para o diff do git ficar legível.

    Args:
        catalog (dict): O índice.
        public_dir (Path): Pasta da biblioteca.
    """
    catalog["images"].sort(key=lambda image: image["path"])
    catalog["aliases"] = dict(sorted(catalog["aliases"].items()))
    (Path(public_dir) / CATALOG_NAME).write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf8")


def identifier(image):
    """Identificador da imagem.

    Args:
        image (dict): Entrada do índice.

    Returns:
        str: O caminho sem a extensão, como logos/debian/icon_red.
    """
    return image["path"].rsplit(".", 1)[0]


def parse_variant(name):
    """Separa o nome de uma variação de logo.

    Args:
        name (str): Nome do arquivo sem extensão, como icon_blue_2.

    Returns:
        tuple: Layout e cor. Nome fora do padrão dá ("other", "").
    """
    for layout in LAYOUTS:
        if name == layout or name.startswith(layout + "_"):
            # O que sobra depois do layout: cor e, às vezes, um número ou detalhe
            return layout, name[len(layout) + 1 :].split("_")[0]
    return "other", ""


def folder_images(catalog, folder):
    """Imagens que estão diretamente numa pasta; as de versões e subprodutos não contam.

    Args:
        catalog (dict): O índice.
        folder (str): Pasta, como logos/microsoft/windows/10.

    Returns:
        list: Entradas do índice.
    """
    # Prefixo com a barra final, para `linux` não casar com `linux_mint`
    prefix = folder.rstrip("/") + "/"
    return [image for image in catalog["images"] if image["path"].startswith(prefix) and "/" not in image["path"][len(prefix) :]]


def rank_variant(image, use, year=None):
    """Nota de uma variação para um uso.

    Args:
        image (dict): Entrada do índice.
        use (str): bubble, card ou header.
        year (Optional[int]): Época de que o vídeo fala.

    Returns:
        tuple: Chave de ordenação, menor é melhor: época, preferida (só quando não há época), exceção de qualidade, layout, contraste no fundo escuro e nome mais simples.
    """
    name = identifier(image).rsplit("/", 1)[1]
    layout, color = parse_variant(name)
    order = LAYOUTS_BY_USE[use]
    distance = 0 if year is None else abs(image["year"] - year) if image.get("year") else UNKNOWN_YEAR_DISTANCE
    unwanted = year is None and not image.get("preferred")
    return distance, unwanted, "exception" in image, order.index(layout) if layout in order else len(order), color in DARK_COLORS, name.count("_"), name


def resolve(catalog, name, use="bubble", year=None):
    """Encontra a imagem certa para um nome.

    Args:
        catalog (dict): O índice.
        name (str): Apelido (debian), caminho completo (logos/debian/icon_red) ou só a pasta (microsoft/windows/10, people/linus_torvalds).
            Na pasta, a variação é escolhida pelo uso e pela época.
        use (str): bubble, card ou header.
        year (Optional[int]): Época de que o vídeo fala.

    Returns:
        Optional[dict]: Entrada do índice, ou None se não houver.

    Raises:
        CatalogError: Se o uso não existir.
    """
    if use not in LAYOUTS_BY_USE:
        raise CatalogError(f"uso desconhecido: {use} (opções: {', '.join(LAYOUTS_BY_USE)})")
    by_id = {identifier(image): image for image in catalog["images"]}
    # Os prefixos `logos/` e `photos/` podem ser omitidos
    candidates = (catalog["aliases"].get(name, name), "logos/" + name, "photos/" + name)
    for candidate in candidates:
        if candidate in by_id:
            return by_id[candidate]
    for candidate in candidates:
        images = folder_images(catalog, candidate)
        if images:
            return min(images, key=lambda image: rank_variant(image, use, year))
    return None


def find(catalog, words):
    """Procura imagens por palavras no caminho, nos apelidos e na descrição.

    Args:
        catalog (dict): O índice.
        words (list): Palavras que precisam aparecer todas, sem diferenciar maiúsculas.

    Returns:
        list: Entradas do índice.
    """
    aliases = {}
    for alias, target in catalog["aliases"].items():
        aliases.setdefault(target, []).append(alias)
    found = []
    for image in catalog["images"]:
        haystack = " ".join([identifier(image), *aliases.get(identifier(image), []), str(image.get("description") or ""), str(image.get("year") or "")]).lower()
        if all(word.lower() in haystack for word in words):
            found.append(image)
    return found


def check_quality(image, public_dir, remeasure=False):
    """Confere a qualidade de uma imagem, medindo-a na primeira vez.

    Args:
        image (dict): Entrada do índice; ganha real_side quando é medida.
        public_dir (Path): Pasta da biblioteca.
        remeasure (bool): Mede de novo, mesmo já tendo a medida.

    Returns:
        list: Problemas em texto. Vazia se a imagem serve ou tem exceção aprovada.
    """
    kind = image_quality.kind_of(image["path"])
    if remeasure or not image.get("real_side"):
        image.update(image_quality.measure_file(Path(public_dir) / image["path"], kind))
    problems = image_quality.find_problems(image, kind)
    approved = image.get("exception") or {}
    if problems and approved.get("reason") and approved.get("approved_by") in image_quality.APPROVERS:
        return []
    return [f"{image['path']}: {problem}" for problem in problems]


def check(public_dir=PUBLIC_DIR, remeasure=False):
    """Gate do catálogo.

    Args:
        public_dir (Path): Pasta da biblioteca.
        remeasure (bool): Mede de novo todas as imagens.

    Returns:
        list: Problemas em texto; vazia se está tudo certo.
    """
    public_dir = Path(public_dir)
    catalog, problems = load_catalog(public_dir), []
    before = json.dumps(catalog, sort_keys=True)
    known = {image["path"] for image in catalog["images"]}
    for image in catalog["images"]:
        if (public_dir / image["path"]).exists():
            problems += check_quality(image, public_dir, remeasure)
        else:
            problems.append(f"arquivo ausente: {image['path']}")
    if json.dumps(catalog, sort_keys=True) != before:
        save_catalog(catalog, public_dir)
    files = (path.relative_to(public_dir).as_posix() for path in public_dir.rglob("*") if path.suffix.lower() in EXTENSIONS)
    problems += [f"fora do catálogo: {path}" for path in files if path not in known]
    identifiers = {identifier(image) for image in catalog["images"]}
    problems += [f"apelido quebrado: {alias} -> {target}" for alias, target in catalog["aliases"].items() if target not in identifiers]
    return problems


def add_image(source, target, public_dir=PUBLIC_DIR, alias=None, exception=None, **metadata):
    """Copia uma imagem para a biblioteca e a registra no índice.

    Args:
        source (Path): Arquivo de origem.
        target (str): Destino sem extensão, como logos/debian/icon_red.
        public_dir (Path): Pasta da biblioteca.
        alias (Optional[str]): Apelido curto.
        exception (Optional[dict]): Argumentos de image_quality.make_exception, para imagem abaixo do mínimo.
        **metadata: Outros dados: license, source_url, artist, year, description, preferred.

    Returns:
        Path: O arquivo criado.

    Raises:
        CatalogError: Se o destino for inválido ou a qualidade não bastar.
    """
    source, target_parts = Path(source), target.split("/")
    if target_parts[0] not in TOP_FOLDERS or ".." in target_parts:
        raise CatalogError(f"destino inválido: {target} (começa com {', '.join(TOP_FOLDERS)})")
    kind = image_quality.kind_of(target)
    measures = image_quality.measure_file(source, kind)
    problems = image_quality.find_problems(measures, kind)
    if problems and not exception:
        raise CatalogError(f"{source.name}: {'; '.join(problems)}")
    entry = {"path": target + source.suffix.lower(), **measures, **{key: value for key, value in metadata.items() if value is not None}}
    if problems:
        try:
            entry["exception"] = image_quality.make_exception(kind, year=metadata.get("year"), **exception)
        except ValueError as error:
            raise CatalogError(f"{source.name}: {'; '.join(problems)}. {error}") from error
    catalog = load_catalog(public_dir)
    destination = Path(public_dir) / entry["path"]
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    catalog["images"] = [image for image in catalog["images"] if identifier(image) != target] + [entry]
    if alias:
        catalog["aliases"][alias] = target
    save_catalog(catalog, public_dir)
    return destination


def build_parser():
    """Comandos e opções da linha de comando.

    Returns:
        argparse.ArgumentParser: O leitor de opções.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("find", help="lista variações").add_argument("words", nargs="+")
    pick = commands.add_parser("pick", help="mostra a variação escolhida para um uso")
    pick.add_argument("name")
    pick.add_argument("--use", default="bubble", choices=sorted(LAYOUTS_BY_USE))
    pick.add_argument("--year", type=int, help="época de que o vídeo fala")
    commands.add_parser("check", help="gate do catálogo").add_argument("--remeasure", action="store_true", help="mede de novo todas as imagens")
    commands.add_parser("exceptions", help="imagens aceitas abaixo do mínimo")
    add = commands.add_parser("add", help="inclui uma imagem")
    add.add_argument("source")
    add.add_argument("target")
    add.add_argument("--alias")
    add.add_argument("--license", default="marca registrada (uso editorial)")
    add.add_argument("--source-url")
    add.add_argument("--artist")
    add.add_argument("--year", type=int, help="ano da foto ou da versão da logo")
    add.add_argument("--description")
    add.add_argument("--preferred", action="store_true", default=None, help="a escolhida da pasta quando o vídeo não fala de uma época")
    add.add_argument("--reason", help="por que aceitar uma imagem abaixo do mínimo")
    add.add_argument("--approved-by", choices=image_quality.APPROVERS, default="ia")
    add.add_argument("--searched", default="", help="onde a versão melhor foi procurada")
    return parser


def run_add(options):
    """Executa o comando add.

    Args:
        options (argparse.Namespace): As opções.

    Returns:
        int: 1 se a imagem foi recusada.
    """
    exception = {"reason": options.reason, "approved_by": options.approved_by, "searched": options.searched} if options.reason else None
    details = {name: getattr(options, name) for name in ("license", "source_url", "artist", "year", "description", "preferred")}
    try:
        print(add_image(options.source, options.target, alias=options.alias, exception=exception, **details))
    except CatalogError as error:
        print(f"!! {error}")
        return 1
    return 0


def main(arguments=None):
    """Executa o comando pedido.

    Args:
        arguments (Optional[list]): Argumentos; None usa os do programa.

    Returns:
        int: 0 se deu certo, 1 se houve problema ou nada foi encontrado.
    """
    options = build_parser().parse_args(arguments)
    if options.command == "check":
        problems = check(remeasure=options.remeasure)
        print("\n".join(problems) or "CATÁLOGO: ok")
        return 1 if problems else 0
    if options.command == "add":
        return run_add(options)
    catalog = load_catalog()
    if options.command == "pick":
        image = resolve(catalog, options.name, options.use, options.year)
        print(image["path"] if image else f"nada encontrado para {options.name}")
        return 0 if image else 1
    if options.command == "exceptions":
        for image in catalog["images"]:
            if "exception" in image:
                print(f"{image['path']}  {image['width']}x{image['height']}  {image['exception']['approved_by']}: {image['exception']['reason']}")
        return 0
    images = find(catalog, options.words)
    print("\n".join(f"{image['path']}  {image['width']}x{image['height']}" for image in images) or "nada encontrado")
    return 0 if images else 1


if __name__ == "__main__":
    sys.exit(main())
