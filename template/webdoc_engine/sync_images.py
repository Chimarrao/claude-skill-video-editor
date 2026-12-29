#!/usr/bin/env python3
"""Copia para o projeto só as imagens que a cena usa e mede cada uma.

A cena cita a imagem por apelido (`debian`), por pasta (`microsoft/windows/10`, e a melhor variação para bolha é
escolhida) ou pelo caminho completo (`microsoft/windows/10/icon_wordmark_right_blue`). Pessoa tem fotos de várias épocas:
`people/linus_torvalds@1995` pega a mais próxima daquele ano.

Gera engine/logos_medidas.js, usado pela função ph() da cena e pelos gates LOGO CORTADA e LOGO EM BAIXA:
    {nome: [raio, área cheia, lado em px, é vetor, parte apagada]}
    raio = distância do centro ao pixel opaco mais afastado, em fração do meio lado; acima de 1, o círculo cortaria.
    parte apagada = fração do desenho sem contraste com o disco azul da bolha; a partir de 0,5 a bolha usa disco claro.
"""

import json
import re
import shutil
import sys

import numpy as np
from PIL import Image

import brand_names
import project

# Pasta das imagens dentro do projeto
IMAGES_DIR = project.ANIMATION_DIR / "engine" / "assets" / "logos"
# Arquivo com o código da cena
SCENE_FILE = project.ANIMATION_DIR / "engine" / "scene_body.js"
# Nomes que têm logo na base, para o check.mjs acusar o que foi escrito sem ela. Fora do logos_medidas.js: a base cresce, e isso não pode refazer o render
LOGO_NAMES_FILE = project.ANIMATION_DIR / "engine" / "logos_base.json"
# Lado da imagem reduzida usada na medição, em pixels
MEASURE_SIDE = 200
# Opacidade mínima para um pixel contar como desenho (0 a 255)
OPAQUE = 60
# Cor média do disco azul da bolha
DISC_COLOR = (35, 69, 117)
# Contraste (fórmula da WCAG) abaixo do qual um pixel se perde no disco
MIN_CONTRAST = 2.7


def quoted_names(scene_code):
    """Textos entre aspas que podem ser nomes de imagem (minúsculas, números, `_`, `-`, `.`, `/` e `@`).

    Args:
        scene_code (str): Código da cena.

    Returns:
        list: Os nomes.
    """
    return sorted(set(re.findall(r"""['"]([a-z0-9][a-z0-9_./@-]*)['"]""", scene_code)))


def luminance(pixels):
    """Luminância relativa (0 a 1) de cores RGB, pela fórmula da WCAG.

    Args:
        pixels (ndarray): Cores de 0 a 255, na última dimensão.

    Returns:
        ndarray: As luminâncias.
    """
    channels = np.asarray(pixels, dtype=np.float32) / 255
    linear = np.where(channels <= 0.04045, channels / 12.92, ((channels + 0.055) / 1.055) ** 2.4)
    return linear @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def faded_share(rgba):
    """Fração dos pixels opacos sem contraste com o disco azul da bolha.

    Args:
        rgba (Image): Imagem RGBA reduzida.

    Returns:
        float: De 0 a 1.
    """
    pixels = np.asarray(rgba)
    colors, disc = luminance(pixels[pixels[:, :, 3] > OPAQUE][:, :3]), luminance(DISC_COLOR)
    contrast = (np.maximum(colors, disc) + 0.05) / (np.minimum(colors, disc) + 0.05)
    return float((contrast < MIN_CONTRAST).mean())


def measure(image):
    """Mede uma imagem PIL: [raio, área cheia, maior lado, 0, parte apagada].

    Args:
        image (Image): A imagem.

    Returns:
        list: As medidas.
    """
    rgba = image.convert("RGBA")
    longest = max(rgba.size)
    scale = MEASURE_SIDE / longest
    small = rgba.resize((max(1, round(rgba.width * scale)), max(1, round(rgba.height * scale))), Image.LANCZOS)
    # Quadro quadrado transparente com a imagem centralizada, como ela aparece na bolha
    canvas = np.zeros((MEASURE_SIDE, MEASURE_SIDE))
    top, left = (MEASURE_SIDE - small.height) // 2, (MEASURE_SIDE - small.width) // 2
    canvas[top : top + small.height, left : left + small.width] = np.asarray(small)[:, :, 3]
    rows, columns = np.nonzero(canvas > OPAQUE)
    if not len(rows):
        return [0.0, 0.0, longest, 0, 0.0]
    half = MEASURE_SIDE / 2
    radius = float(np.hypot(columns + 0.5 - half, rows + 0.5 - half).max() / half)
    return [round(radius, 3), round(len(rows) / MEASURE_SIDE**2, 3), longest, 0, round(faded_share(small), 3)]


def find_image(name, catalog, catalog_module):
    """Encontra no catálogo a imagem citada na cena.

    Args:
        name (str): Apelido, pasta ou caminho; pode terminar com @ e o ano.
        catalog (dict): O índice da biblioteca.
        catalog_module (module): O módulo image_catalog.

    Returns:
        Optional[dict]: Entrada do índice, ou None se não houver.
    """
    base, _, year = name.partition("@")
    return catalog_module.resolve(catalog, base, year=int(year) if year.isdigit() else None)


def used_exceptions(scene_code, catalog_module):
    """Imagens da cena que só foram aceitas por exceção de qualidade.

    Args:
        scene_code (str): O código da cena.
        catalog_module (module): O módulo image_catalog.

    Returns:
        dict: Nome citado na cena e a exceção.
    """
    catalog = catalog_module.load_catalog()
    found = {name: find_image(name, catalog, catalog_module) for name in quoted_names(scene_code)}
    return {name: image["exception"] for name, image in found.items() if image and "exception" in image}


def copy_used_images(scene_code, catalog_module, images_dir=IMAGES_DIR):
    """Copia do catálogo as imagens citadas na cena que ainda não estão no projeto. Devolve os nomes copiados.

    Args:
        scene_code (str): Código da cena.
        catalog_module (module): Módulo image_catalog.
        images_dir (Path): Pasta de imagens do projeto.

    Returns:
        list: Os nomes copiados.
    """
    catalog = catalog_module.load_catalog()
    copied = []
    for name in quoted_names(scene_code):
        # Imagem própria do vídeo (posta à mão na pasta) tem prioridade
        if any((images_dir / f"{name}{extension}").exists() for extension in (".png", ".jpg", ".svg")):
            continue
        # Emoji mandado pelo usuário: fica na pasta particular, fora do catálogo público
        own = catalog_module.PUBLIC_DIR.parents[1] / "private" / f"{name}.png"
        if name.startswith("emoji/") and own.exists():
            (images_dir / "emoji").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(own, images_dir / f"{name}.png")
            copied.append(name)
            continue
        image = find_image(name, catalog, catalog_module)
        if image is None:
            continue
        # A cena sempre pede .png; foto JPG é convertida
        destination = images_dir / f"{name}.png"
        destination.parent.mkdir(parents=True, exist_ok=True)
        source = catalog_module.PUBLIC_DIR / image["path"]
        if source.suffix == ".png":
            shutil.copyfile(source, destination)
        else:
            Image.open(source).save(destination)
        copied.append(name)
    return copied


def measure_folder(images_dir=IMAGES_DIR):
    """Mede todas as imagens do projeto. Vetor (.svg) recebe medida fixa, porque não perde qualidade.

    Args:
        images_dir (Path): Pasta de imagens do projeto.

    Returns:
        dict: Medidas por imagem.
    """
    measures = {}
    for path in sorted(images_dir.rglob("*")):
        name = path.relative_to(images_dir).with_suffix("").as_posix()
        if path.suffix == ".svg":
            measures[name] = [1.42, 0.5, 9999, 1, 0.0]
        elif path.suffix in (".png", ".jpg", ".webp"):
            with Image.open(path) as image:
                measures[name] = measure(image)
    return measures


def write_logo_names():
    """Grava os nomes com logo na base, sem os que o vídeo liberou em `LOGO_OK = {"nome"}` no blocks.py."""
    import blocks

    released = {brand_names.compact(name) for name in getattr(blocks, "LOGO_OK", ())}
    names = {name: where for name, where in brand_names.load_names().items() if name not in released and name not in brand_names.GENERIC_NAMES}
    project.write_json(LOGO_NAMES_FILE, names)


def main():
    """Copia as imagens usadas e grava as medidas.

    Returns:
        int: 0.
    """
    sys.path.insert(0, str(project.skill_root() / "scripts" / "images"))
    import image_catalog

    scene_code = SCENE_FILE.read_text(encoding="utf8") if SCENE_FILE.exists() else ""
    copied = copy_used_images(scene_code, image_catalog)
    measures = measure_folder()
    output = project.ANIMATION_DIR / "engine" / "logos_medidas.js"
    exceptions = used_exceptions(scene_code, image_catalog)
    output.write_text(f"window.LOGOS_MEDIDAS={json.dumps(measures)};window.IMAGENS_EXCECAO={json.dumps(sorted(exceptions))};", encoding="utf8")
    write_logo_names()
    print(f"imagens: {len(copied)} copiadas do catálogo, {len(measures)} medidas")
    for name, exception in exceptions.items():
        print(f"  exceção de qualidade em uso: {name} ({exception['approved_by']}: {exception['reason']})")
    return 0


if __name__ == "__main__":
    project.run_cli(main)
