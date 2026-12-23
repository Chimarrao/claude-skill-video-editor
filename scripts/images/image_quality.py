#!/usr/bin/env python3
"""Qualidade das imagens: mede a resolução real e decide se a imagem entra na biblioteca, com exceções justificadas.

Uso:  image_quality.py <arquivo>... [--kind logo|foto|tela]

Resolução real é o tamanho em que a imagem ainda é nítida. Uma logo de 300 px esticada para 1500 continua valendo 300.

Exceção: imagem abaixo do mínimo só entra com motivo, data e quem aprovou.
    ia        só foto ou tela histórica (até HISTORICAL_YEAR), com o ano e onde a versão melhor foi procurada
    usuario   qualquer imagem
"""

import argparse
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

# Menor tamanho de arquivo aceito, em pixels do maior lado
MIN_SIDE = 500
# Menor resolução real. Em foto a medida é menos precisa, porque sombra e desfoque são naturais, então o limite é mais baixo
MIN_REAL_SIDE = {"logo": 500, "tela": 500, "foto": 300}
# Uma tela ocupa o quadro inteiro, então precisa ser Full HD na largura ou na altura
SCREEN_WIDTH, SCREEN_HEIGHT = 1920, 1080
# Nitidez de uma imagem no tamanho original dela. Medida em 330 imagens da biblioteca: as mesmas, esticadas, ficam abaixo
SHARP_ENOUGH = {"logo": 0.57, "tela": 0.40, "foto": 0.32}
# Fração da melhor nitidez a partir da qual reduzir a imagem não a melhora: o desenho dela é suave mesmo
SAME_SHARPNESS = 0.88
# Reduções testadas até a imagem ficar nítida
SHRINKS = (1, 1.25, 1.6, 2, 2.5, 3.2, 4, 5)
# Tamanho do recorte medido, da vizinhança de uma borda, e contraste mínimo para contar como borda
CROP, NEIGHBORHOOD, MIN_CONTRAST = 1200, 9, 40
# Bordas necessárias para medir; com menos que isso a imagem é lisa e vale o tamanho do arquivo
MIN_EDGES = 50
# Cinza de fundo: deixa ver logo branca e logo preta
NEUTRAL = (128, 128, 128, 255)
# Pasta da biblioteca -> tipo
KIND_BY_FOLDER = {"logos": "logo", "icons": "logo", "photos": "foto", "screens": "tela"}
# Até este ano a IA pode aprovar uma exceção sozinha
HISTORICAL_YEAR = 2000
# Quem pode aprovar uma exceção
APPROVERS = ("ia", "usuario")


def color_planes(image):
    """Parte central da imagem separada em vermelho, verde e azul.

    Em tons de cinza, uma logo verde sobre o fundo neutro quase desaparece; numa das cores ela sempre tem contraste.

    Args:
        image (PIL.Image.Image): A imagem, com ou sem transparência.

    Returns:
        list: Três matrizes de 0 a 255.
    """
    left, top = max(0, (image.width - CROP) // 2), max(0, (image.height - CROP) // 2)
    crop = image.crop((left, top, min(image.width, left + CROP), min(image.height, top + CROP))).convert("RGBA")
    background = Image.new("RGBA", crop.size, NEUTRAL)
    background.alpha_composite(crop)
    return list(np.moveaxis(np.asarray(background, dtype=np.float32)[:, :, :3], 2, 0))


def sharpness(planes):
    """Nitidez das bordas: quanto do contraste acontece entre dois pixels vizinhos.

    Args:
        planes (list): Matrizes de uma cor cada.

    Returns:
        Optional[float]: De 0 a 1, na cor e na direção mais nítidas, ou None quando não há bordas para medir.
    """
    values = []
    for rows in (direction for plane in planes for direction in (plane, plane.T)):
        steps = np.abs(np.diff(rows, axis=1))
        if steps.shape[1] < NEIGHBORHOOD:
            continue
        totals = np.cumsum(np.pad(steps, ((0, 0), (1, 0))), axis=1)
        contrast = totals[:, NEIGHBORHOOD:] - totals[:, :-NEIGHBORHOOD]
        edges = contrast > MIN_CONTRAST
        if edges.sum() > MIN_EDGES:
            windows = np.lib.stride_tricks.sliding_window_view(steps, NEIGHBORHOOD, axis=1)[edges]
            values.append(float(np.percentile(windows.max(-1) / contrast[edges], 75)))
    return max(values, default=None)


def real_side(image, kind):
    """Resolução real da imagem.

    Args:
        image (PIL.Image.Image): A imagem.
        kind (str): logo, foto ou tela.

    Returns:
        int: Maior lado, em pixels, em que ela ainda é nítida.
    """
    values = {}
    for shrink in SHRINKS:
        size = (max(1, round(image.width / shrink)), max(1, round(image.height / shrink)))
        value = sharpness(color_planes(image if shrink == 1 else image.convert("RGBA").resize(size, Image.LANCZOS)))
        if value is None or value >= SHARP_ENOUGH[kind]:
            break
        values[shrink] = value
    else:
        # nunca chegou à nitidez esperada: vale o primeiro tamanho em que reduzir mais já não ajuda
        shrink = next(shrink for shrink, value in values.items() if value >= SAME_SHARPNESS * max(values.values()))
    return round(max(image.size) / shrink)


def measure_file(path, kind):
    """Mede um arquivo.

    Args:
        path (Path): A imagem.
        kind (str): logo, foto ou tela.

    Returns:
        dict: width, height e real_side.
    """
    with Image.open(path) as image:
        image.load()
        return {"width": image.width, "height": image.height, "real_side": real_side(image, kind)}


def find_problems(measures, kind):
    """Compara as medidas com os mínimos.

    Args:
        measures (dict): width, height e real_side.
        kind (str): logo, foto ou tela.

    Returns:
        list: Problemas em texto; vazia se a imagem serve.
    """
    width, height, side = measures["width"], measures["height"], measures["real_side"]
    problems = []
    if max(width, height) < MIN_SIDE:
        problems.append(f"pequena: {max(width, height)} px (mínimo {MIN_SIDE})")
    elif side < MIN_REAL_SIDE[kind]:
        problems.append(f"esticada ou borrada: {max(width, height)} px no arquivo, mas nítida só até {side} (mínimo {MIN_REAL_SIDE[kind]})")
    if kind == "tela" and width < SCREEN_WIDTH and height < SCREEN_HEIGHT:
        problems.append(f"tela abaixo de Full HD: {width}x{height}")
    return problems


def make_exception(kind, reason, approved_by, year=None, searched=""):
    """Cria a autorização de uma imagem abaixo do mínimo.

    Args:
        kind (str): logo, foto ou tela.
        reason (str): Por que ela é aceita.
        approved_by (str): ia ou usuario.
        year (Optional[int]): Ano da imagem.
        searched (str): Onde a versão melhor foi procurada.

    Returns:
        dict: A exceção, para gravar no catálogo.

    Raises:
        ValueError: Se faltar o motivo, ou se a IA não puder aprovar este caso.
    """
    if approved_by not in APPROVERS or not reason.strip():
        raise ValueError("a exceção precisa de motivo e de quem aprovou (ia ou usuario)")
    if approved_by == "ia":
        if kind == "logo":
            raise ValueError("logo abaixo do mínimo só com aprovação do usuário: quase sempre existe versão melhor")
        if not year or year > HISTORICAL_YEAR:
            raise ValueError(f"a IA só aprova imagem histórica, com ano até {HISTORICAL_YEAR}; as outras são com o usuário")
        if not searched.strip():
            raise ValueError("diga onde a versão melhor foi procurada")
    return {"reason": reason.strip(), "approved_by": approved_by, "date": time.strftime("%Y-%m-%d"), **({"searched": searched.strip()} if searched else {})}


def kind_of(path):
    """Tipo de uma imagem da biblioteca, pela pasta.

    Args:
        path (str): Caminho dentro de images/public.

    Returns:
        str: logo, foto ou tela.
    """
    return KIND_BY_FOLDER.get(path.split("/")[0], "foto")


def main(arguments=None):
    """Mede os arquivos e mostra o resultado.

    Args:
        arguments (Optional[list]): Argumentos; None usa os do programa.

    Returns:
        int: 1 se alguma imagem não serve.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+")
    parser.add_argument("--kind", choices=sorted(SHARP_ENOUGH), default="logo")
    options = parser.parse_args(arguments)
    failed = False
    for file in map(Path, options.files):
        measures = measure_file(file, options.kind)
        problems = find_problems(measures, options.kind)
        failed = failed or bool(problems)
        print(f"{'REPROVA' if problems else 'ok     '} {file.name}  {measures['width']}x{measures['height']}  nítida até {measures['real_side']} px  {'; '.join(problems)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
