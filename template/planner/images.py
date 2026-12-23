"""Imagens do projeto (src/images): ícones, busca na biblioteca da skill, proporção e contraste."""

import json
import re
import shutil
import sys
import urllib.request
from pathlib import Path

from PIL import Image

from planner.state import settings

# Imagens do projeto
IMAGES = Path("src/images")
# Ícones já baixados
ICON_CACHE = Path("icons_base")
# Endereço dos ícones Tabler
ICON_URL = "https://raw.githubusercontent.com/tabler/tabler-icons/main/icons/outline/{name}.svg"
# Pasta da skill, a partir da raiz do canal
SKILL = Path(".claude") / "skills" / "animacao-narracao"
# Pastas onde o usuário põe os arquivos do vídeo
USER_FOLDERS = ("../Assets", "../assets", "Assets", "assets")
# Cores dos ícones, por nome
COLORS = {
    None: "#ffffff", "red": "#ff5a5f", "amber": "#ffb020", "green": "#3ddc97", "dark": "#222222", "gray": "#75715e", "blue": "#66d9ef", "yellow": "#e6db74",
}
# Imagem da biblioteca acima destes limites é reduzida ao entrar no projeto
MAX_BYTES, MAX_LIBRARY_SIDE = 600_000, 1600
# Maior lado das imagens copiadas do usuário, em pixels
MAX_USER_SIDE = 1800
# Luminância média e fração de pixels escuros a partir das quais uma logo some no fundo escuro
MIN_LUMINANCE, DARK_LEVEL, MAX_DARK_RATIO = 90, 60, 0.10


# ---------- ícones ----------
def ensure_icon(name, color):
    """Ícone de linha Tabler (licença MIT) na cor pedida, baixado uma vez. Devolve o nome em src/images.

    Args:
        name (str): Nome do ícone no Tabler.
        color (str): Cor.

    Returns:
        str: O nome da imagem.
    """
    source = ICON_CACHE / f"{name}.svg"
    if not source.exists():
        ICON_CACHE.mkdir(exist_ok=True)
        try:
            source.write_bytes(urllib.request.urlopen(ICON_URL.format(name=name)).read())
        except OSError as error:
            raise SystemExit(f"icone tabler '{name}' nao existe ({error})") from error
    svg = re.sub(r"<!--.*?-->", "", source.read_text(encoding="utf8"), flags=re.S)
    svg = svg.replace("currentColor", COLORS[color]).replace('stroke-width="2"', 'stroke-width="1.6"')
    output = f"ic-{name}-{color}" if color else f"ic-{name}"
    (IMAGES / f"{output}.svg").write_text(svg, encoding="utf8")
    return output


def resolve_icon(reference, default_color=None):
    """Troca "ic:nome[:cor]" pelo nome do arquivo; outros nomes passam direto.

    Args:
        reference (str): Nome ou referência da imagem.
        default_color (str): Cor usada quando a referência não traz uma.

    Returns:
        str: O nome da imagem.
    """
    if not reference.startswith("ic:"):
        return reference
    name, *color = reference[3:].split(":")
    return ensure_icon(name, color[0] if color else default_color)


def ensure_mono(name):
    """Versão de uma logo SVG em cinza-escuro, para grupos de logos com cores que não combinam.

    Args:
        name (str): Nome.

    Returns:
        str: O nome da imagem.
    """
    source = IMAGES / f"{name}.svg"
    if not source.exists():
        raise SystemExit(f"mono: {name}.svg nao existe (use logo SVG do Simple Icons)")
    svg = re.sub(r'fill="#[0-9A-Fa-f]{3,8}"', 'fill="#222222"', source.read_text(encoding="utf8"), count=1)
    (IMAGES / f"{name}-mono.svg").write_text(svg, encoding="utf8")
    return f"{name}-mono"


# ---------- biblioteca ----------
def skill_root():
    """Pasta da skill, procurada da pasta atual para cima; None se não existir.

    Returns:
        Optional[Path]: A pasta, ou None.
    """
    here = Path.cwd()
    return next((folder / SKILL for folder in (here, *here.parents) if (folder / SKILL).is_dir()), None)


def public_image(root, name):
    """Imagem do catálogo público (por apelido, pasta ou caminho completo), ou None.

    Args:
        root (Path): Pasta da skill.
        name (str): Nome.

    Returns:
        Optional[Path]: O arquivo, ou None.
    """
    folder = str(root / "scripts" / "images")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import image_catalog

    if not (image_catalog.PUBLIC_DIR / image_catalog.CATALOG_NAME).exists():
        return None
    image = image_catalog.resolve(image_catalog.load_catalog(), name.removeprefix("logo_"))
    return image_catalog.PUBLIC_DIR / image["path"] if image else None


def pull_asset(name):
    """Copia uma imagem da biblioteca da skill para o projeto: primeiro as aprovadas, depois as colhidas. Diz se achou.

    Args:
        name (str): Nome.

    Returns:
        bool: True se achou.
    """
    root = skill_root()
    if root is None:
        return False
    approved = public_image(root, name)
    if approved:
        shutil.copy(approved, IMAGES / f"{name}{approved.suffix}")
        return True
    source = next((path for path in (root / "images/private/originals" / f"{name}.{extension}" for extension in ("png", "jpg", "webp", "svg")) if path.exists()), None)
    if source is None:
        return False
    target = IMAGES / source.name
    if source.suffix != ".svg" and source.stat().st_size > MAX_BYTES:
        image = Image.open(source)
        if max(image.size) > MAX_LIBRARY_SIDE:
            image.thumbnail((MAX_LIBRARY_SIDE, MAX_LIBRARY_SIDE))
            image.save(target)
            return True
    shutil.copy(source, target)
    return True


def project_image(name, extensions=("png", "jpg", "webp", "svg")):
    """Arquivo da imagem no projeto, com a primeira extensão que existir; None se não há.

    Args:
        name (str): Nome.
        extensions (tuple): Extensões aceitas, em ordem de preferência.

    Returns:
        Optional[Path]: O arquivo, ou None.
    """
    return next((path for path in (IMAGES / f"{name}.{extension}" for extension in extensions) if path.exists()), None)


def require_image(name):
    """Garante a imagem no projeto, buscando na biblioteca se faltar.

    Args:
        name (str): Nome.
    """
    if project_image(name) is None:
        pull_asset(name)


def user_file(name, folders=USER_FOLDERS):
    """Arquivo da pasta Assets do usuário, ou None.

    Args:
        name (str): Nome.
        folders (list): Pastas onde procurar.

    Returns:
        Optional[Path]: O arquivo, ou None.
    """
    return next((path for path in (Path(folder) / name for folder in folders) if path.exists()), None)


def slug_of(name):
    """Nome de arquivo em forma de identificador.

    Args:
        name (str): Nome.

    Returns:
        str: O identificador.
    """
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40]


def bring_asset(reference):
    """Copia "asset:arquivo" da pasta Assets para o projeto, reduzido, e devolve o nome. Outros nomes passam direto.

    Args:
        reference (str): Nome ou referência da imagem.

    Returns:
        str: O nome da imagem.
    """
    if not (isinstance(reference, str) and reference.startswith("asset:")):
        return reference
    file_name = reference[6:]
    source = user_file(file_name)
    if source is None:
        raise SystemExit(f"asset '{file_name}' nao esta em ../Assets/")
    extension = {"jpg": "jpg", "jpeg": "jpg", "webp": "webp"}.get(source.suffix.lower().lstrip("."), "png")
    name = f"tela_asset_{slug_of(Path(file_name).with_suffix('').as_posix())}"
    target = IMAGES / f"{name}.{extension}"
    if not target.exists():
        image = Image.open(source)
        image.thumbnail((MAX_USER_SIDE, MAX_USER_SIDE))
        (image.convert("RGB") if extension == "jpg" else image).save(target)
    return name


def bring_page(reference):
    """Copia uma captura de página inteira, sem reduzir (estragaria o texto). Devolve (nome, largura, altura, dados da captura).

    Args:
        reference (str): Nome ou referência da imagem.

    Returns:
        tuple: Nome, largura, altura e dados da captura.
    """
    file_name = reference[6:]
    source = user_file(file_name, (*USER_FOLDERS, "../Assets/paginas"))
    if source is None:
        raise SystemExit(f"página '{file_name}' nao esta em ../Assets/ (rode scripts/web/capture_page.mjs)")
    details = source.with_suffix(".json")
    if not details.exists():
        raise SystemExit(f"falta {details}: a captura precisa do .json (largura CSS, url, marcas)")
    extension = "jpg" if source.suffix.lower() in (".jpg", ".jpeg") else "png"
    name = f"pagina_{slug_of(source.stem)}"
    target = IMAGES / f"{name}.{extension}"
    if not target.exists():
        shutil.copy(source, target)
    return name, *Image.open(source).size, json.loads(details.read_text(encoding="utf8"))


# ---------- medidas ----------
def aspect(name):
    """Proporção largura/altura da imagem.

    Args:
        name (str): Nome.

    Returns:
        float: A proporção.
    """
    require_image(name)
    raster = project_image(name, ("png", "jpg", "webp"))
    if raster:
        width, height = Image.open(raster).size
        return width / height
    vector = project_image(name, ("svg",))
    if vector is None:
        raise SystemExit(f"imagem nao encontrada: {name}")
    box = re.search(r'viewBox="[\d.\-]+ [\d.\-]+ ([\d.]+) ([\d.]+)"', vector.read_text(encoding="utf8"))
    return float(box.group(1)) / float(box.group(2)) if box else 1.0


def rounded_aspect(name):
    """Proporção com 3 casas; 1 quando não há imagem.

    Args:
        name (Optional[str]): Nome da imagem.

    Returns:
        float: A proporção.
    """
    return round(aspect(name), 3) if name else 1


def has_alpha(name):
    """A imagem tem transparência de verdade? SVG conta como transparente.

    Args:
        name (str): Nome.

    Returns:
        bool: True se há transparência.
    """
    require_image(name)
    if project_image(name, ("svg",)):
        return True
    path = project_image(name, ("png", "webp"))
    if path is None:
        return False
    image = Image.open(path)
    if image.mode not in ("RGBA", "LA") and "transparency" not in image.info:
        return False
    return image.convert("RGBA").getchannel("A").getextrema()[0] < 250


def needs_plate(name):
    """A logo precisa de cartão branco? Sim quando é opaca ou escura demais para o fundo.

    Args:
        name (str): Nome.

    Returns:
        bool: True se precisa do cartão.
    """
    if not has_alpha(name) or name in settings.logos_with_plate:
        return True
    path = project_image(name, ("png", "webp"))
    if path is None:
        return False
    pixels = [pixel for pixel in Image.open(path).convert("RGBA").resize((64, 64)).getdata() if pixel[3] > 128]
    if not pixels:
        return True
    luminance = [0.2126 * red + 0.7152 * green + 0.0722 * blue for red, green, blue, _ in pixels]
    dark_ratio = sum(value < DARK_LEVEL for value in luminance) / len(luminance)
    return sum(luminance) / len(luminance) < MIN_LUMINANCE or dark_ratio > MAX_DARK_RATIO


def pull_mentioned(source_code):
    """Busca na biblioteca as imagens que o plan_data.py cita entre aspas e o projeto ainda não tem.

    Args:
        source_code (str): Código do plan_data.py.
    """
    for name in set(re.findall(r'"((?:logo|foto|tela|ic)_[a-z0-9_]+|microsoft|windows11|logo_exemplo|ram_modulo)"', source_code)):
        if project_image(name) is None:
            pull_asset(name)

