#!/usr/bin/env python3
"""Aplica o visual do config.json ao motor: cores, fundo, avatar e fontes.

Copia as imagens e fontes escolhidas para engine/assets e grava:
    engine/estilo.css          cores, fontes, fundo e avatar, lidos pelo stage.html
    engine/estilo.js           o que o código da cena precisa saber (window.ESTILO)
    engine/estilo_cena.txt     resumo do que muda a animação: se mudar, as janelas são refeitas
    engine/estilo_kit.txt      resumo do que muda só o fundo e o avatar: se mudar, só eles são refeitos

Uso: style.py      roda sozinho ao criar o projeto e a cada montagem
"""

import hashlib
import json
import re
import shutil

from PIL import Image, ImageOps

import project

# Pasta do motor HTML
ENGINE_DIR = project.ANIMATION_DIR / "engine"
# Nome usado no código para cada papel; a fonte escolhida entra por baixo dele, e nenhuma cena precisa mudar
ALIASES = {"titulos": "Anton", "textos": "Inter", "terminal": "JBM"}
# Pesos declarados por papel: normal e negrito. Título tem um peso só
WEIGHTS = {"titulos": (None,), "textos": (500, 800), "terminal": (400, 700)}
# Estilos procurados na fonte do sistema, do preferido ao aceitável
SYSTEM_STYLES = {"normal": ("Medium", "Regular", ""), "bold": ("ExtraBold", "Black", "Bold", "SemiBold", "Medium", "Regular", "")}
# Formatos de fonte que o Chrome abre
FONT_FORMATS = {".woff2": "woff2", ".woff": "woff", ".ttf": "truetype", ".otf": "opentype"}
# Tamanho da saída: imagem de fundo menor que isso teria que ser esticada
FULL_HD = (1920, 1080)
# Tela em que a cena é desenhada, e quanto a saída é maior que ela
STAGE_WIDTH, STAGE_HEIGHT, OUTPUT_SCALE = 1280, 720, 1.5
# Quanto o anel e a etiqueta passam da imagem do avatar, em pixels da cena
RING_GAP, TAG_GAP = 8, 14
# Luminosidade (0 a 255) acima da qual a letra da etiqueta é preta
LIGHT_COLOR = 128


def rgb(color):
    """Cor #rrggbb em números.

    Args:
        color (str): A cor.

    Returns:
        tuple: Vermelho, verde e azul, de 0 a 255.
    """
    return tuple(int(color[start : start + 2], 16) for start in (1, 3, 5))


def text_on(color):
    """Cor de letra legível em cima de uma cor.

    Args:
        color (str): Cor do fundo da letra.

    Returns:
        str: Preto ou branco.
    """
    red, green, blue = rgb(color)
    return "#000" if 0.299 * red + 0.587 * green + 0.114 * blue > LIGHT_COLOR else "#fff"


def cited_file(name, text):
    """Arquivo citado na configuração; erro claro se não existir.

    Args:
        name (str): Caminho da opção, para a mensagem.
        text (str): Caminho escrito.

    Returns:
        Path: O arquivo.
    """
    path = project.config_path(text)
    if not path.is_file():
        raise project.ProjectError(f"config.json, {name}: arquivo não encontrado ({text})")
    return path


def place_image(name, text, target):
    """Copia uma imagem para o motor, em PNG.

    Args:
        name (str): Caminho da opção.
        text (str): Caminho escrito.
        target (Path): Onde gravar.

    Returns:
        tuple: Largura e altura da original.
    """
    source = cited_file(name, text)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with Image.open(source) as image:
            # Foto de celular vem deitada, com a rotação anotada à parte
            upright = ImageOps.exif_transpose(image)
            size = upright.size
            if source.suffix.lower() != ".png":
                upright.convert("RGBA").save(target)
            elif source.resolve() != target.resolve():
                shutil.copyfile(source, target)
    except OSError as error:
        raise project.ProjectError(f"config.json, {name}: não consegui abrir a imagem ({text})") from error
    return size


def font_source(name, family, file, bold):
    """De onde o CSS tira a fonte: arquivo copiado para o motor ou fonte instalada no computador.

    Args:
        name (str): Papel e peso, usado no nome do arquivo copiado.
        family (str): Nome da fonte.
        file (Optional[str]): Caminho do arquivo; None usa a fonte do sistema.
        bold (bool): True para a versão pesada.

    Returns:
        str: Valor do `src` do @font-face.
    """
    if not file:
        styles = SYSTEM_STYLES["bold" if bold else "normal"]
        compact = family.replace(" ", "")
        names = [option for style in styles for option in ((f"{family} {style}", f"{compact}-{style}") if style else (family,))]
        return ",".join(f'local("{option}")' for option in names)
    source = cited_file(f"visual.fontes ({name})", file)
    suffix = source.suffix.lower()
    if suffix not in FONT_FORMATS:
        raise project.ProjectError(f"config.json, visual.fontes ({name}): use {', '.join(FONT_FORMATS)} ({file})")
    target = ENGINE_DIR / "assets" / "fonts" / f"config_{name}{suffix}"
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.resolve() != target.resolve():
        shutil.copyfile(source, target)
    return f'url(assets/fonts/{target.name}) format("{FONT_FORMATS[suffix]}")'


def font_rules(fonts):
    """Regras @font-face das três fontes.

    Args:
        fonts (dict): Grupo visual.fontes.

    Returns:
        str: O CSS.
    """
    rules = []
    for role, font in fonts.items():
        if '"' in font["familia"] or "\\" in font["familia"]:
            raise project.ProjectError(f"config.json, visual.fontes.{role}.familia: nome inválido")
        for bold, weight in enumerate(WEIGHTS[role]):
            file = (font["arquivo_negrito"] or font["arquivo"]) if bold else font["arquivo"]
            # Título é sempre pesado: na fonte do sistema, procura primeiro o negrito
            source = font_source(f"{role}{'_negrito' if bold else ''}", font["familia"], file, bool(bold) or role == "titulos")
            rules.append(f"@font-face{{font-family:{ALIASES[role]};{f'font-weight:{weight};' if weight else ''}src:{source}}}")
    return "\n".join(rules)


def background_rules(background):
    """CSS do fundo.

    Args:
        background (dict): Grupo visual.fundo.

    Returns:
        str: O CSS.
    """
    images = ENGINE_DIR / "assets" / "img"
    rules = [f"#stage{{background:{background['cor_base']}}}", f":root{{--base:{background['cor_base']}}}"]
    if background["tipo"] != "grade":
        # Cor lisa e foto ficam como são: sem quadriculado, sem o escurecido das bordas nem as linhas de tela
        rules.append("#solid{background:var(--base)}#grid56,#vig,#scan{display:none}")
    if background["tipo"] == "imagem":
        width, height = place_image("visual.fundo.imagem", background["imagem"], images / "fundo.png")
        if width < FULL_HD[0] or height < FULL_HD[1]:
            raise project.ProjectError(f"config.json, visual.fundo.imagem: tem {width}x{height}, precisa de pelo menos {FULL_HD[0]}x{FULL_HD[1]}")
        rules.append("#solid{inset:0;background:url(assets/img/fundo.png) center/cover}")
    if background["logo"]:
        place_image("visual.fundo.logo", background["logo"], images / "fundo_logo.png")
        rules.append(f"#tux{{left:{background['logo_x']}px;top:{background['logo_y']}px;width:{background['logo_largura']}px}}#tux img{{opacity:{background['logo_opacidade']}}}")
    else:
        rules.append("#tux{display:none}")
    return "\n".join(rules)


def avatar_rules(avatar, highlight):
    """CSS do avatar.

    Args:
        avatar (dict): Grupo visual.avatar.
        highlight (str): Cor de destaque.

    Returns:
        str: O CSS.
    """
    if not avatar["mostrar"]:
        return "#av{display:none}"
    size = avatar["tamanho"]
    width, height = place_image("visual.avatar.imagem", avatar["imagem"], ENGINE_DIR / "assets" / "img" / "avatar.png")
    if min(width, height) < size * OUTPUT_SCALE:
        raise project.ProjectError(f"config.json, visual.avatar.imagem: tem {width}x{height}, precisa de {round(size * OUTPUT_SCALE)} px no menor lado para esse tamanho")
    vertical, horizontal = avatar["canto"].split("_")
    sides = {"inferior": "top:auto;bottom", "superior": "bottom:auto;top", "direito": "left:auto;right", "esquerdo": "right:auto;left"}
    color, radius = avatar["anel_cor"] or highlight, "50%" if avatar["forma"] == "circulo" else "14%"
    ring = {"tracejado": f"border:3px dashed {color}", "continuo": f"border:3px solid {color}", "nenhum": "display:none"}[avatar["anel"]]
    return "\n".join([
        f"#av{{{sides[vertical]}:{avatar['margem_vertical']}px;{sides[horizontal]}:{avatar['margem_horizontal']}px;width:{size}px;height:{size}px}}",
        f"#av img{{object-fit:cover;border-radius:{radius}}}",
        f"#av .ring{{border-radius:{radius};{ring}}}",
        f"#av .tag{{background:{color};color:{text_on(color)}{'' if avatar['nome'] else ';display:none'}}}",
    ])


def avatar_box(avatar):
    """Área ocupada pelo avatar na cena, com anel e etiqueta.

    Args:
        avatar (dict): Grupo visual.avatar.

    Returns:
        Optional[list]: Esquerda, topo, direita e base em pixels da cena, ou None se ele não aparece.
    """
    if not avatar["mostrar"]:
        return None
    size, across, down = avatar["tamanho"], avatar["margem_horizontal"], avatar["margem_vertical"]
    left = across if avatar["canto"].endswith("esquerdo") else STAGE_WIDTH - across - size
    top = down if avatar["canto"].startswith("superior") else STAGE_HEIGHT - down - size
    return [left - RING_GAP, top - RING_GAP, left + size + RING_GAP, top + size + (TAG_GAP if avatar["nome"] else RING_GAP)]


def digest(text, images=()):
    """Resumo de um texto e do conteúdo das fontes e imagens que ele usa.

    Args:
        text (str): CSS e opções.
        images (tuple): Nomes de imagens de assets/img que o stage.html usa sem o CSS citar.

    Returns:
        str: O resumo.
    """
    cited = re.findall(r"assets/((?:fonts|img)/[\w.]+)", text) + [f"img/{name}" for name in images]
    total = hashlib.sha1(text.encode("utf8"))
    for name in cited:
        total.update((ENGINE_DIR / "assets" / name).read_bytes())
    return total.hexdigest()


def write_if_changed(path, text):
    """Grava só se o conteúdo mudou, para a data do arquivo não invalidar etapas prontas.

    Args:
        path (Path): Arquivo.
        text (str): Conteúdo.
    """
    if not path.exists() or path.read_text(encoding="utf8") != text:
        path.write_text(text, encoding="utf8")


def main():
    """Gera o estilo do projeto.

    Returns:
        int: 0.
    """
    visual = project.channel_config()["visual"]
    colors, avatar = visual["cores"], visual["avatar"]
    rgb_of = lambda color: ",".join(map(str, rgb(color)))
    palette = f":root{{--c1:{colors['destaque']};--c1rgb:{rgb_of(colors['destaque'])}}}"
    grid = f":root{{--g:{colors['grade']};--grgb:{rgb_of(colors['grade'])}}}"
    fonts, kit = font_rules(visual["fontes"]), "\n".join([grid, background_rules(visual["fundo"]), avatar_rules(avatar, colors["destaque"])])
    scene = {"destaque": colors["destaque"], "positivo": colors["positivo"]}
    kit_data = {"nome": avatar["nome"], "gira": avatar["anel_gira"], "flutua": avatar["flutua"]}
    write_if_changed(ENGINE_DIR / "estilo.css", f"/* gerado por style.py a partir do config.json */\n{fonts}\n{palette}\n{kit}\n")
    # Nome que o check.mjs mostra quando uma fonte não abre
    labels = {ALIASES[role]: f"{role} ({font['familia']})" for role, font in visual["fontes"].items()}
    style = {**scene, "fontes": labels, "avatar": {**kit_data, "caixa": avatar_box(avatar)}}
    write_if_changed(ENGINE_DIR / "estilo.js", f"window.ESTILO={json.dumps(style, ensure_ascii=False)};\n")
    write_if_changed(ENGINE_DIR / "estilo_cena.txt", digest("\n".join([fonts, palette, json.dumps(scene)])))
    # A etiqueta do avatar usa a fonte do terminal e a cor de destaque: mudar uma delas também refaz o kit
    images = [name for name, used in (("avatar.png", avatar["mostrar"]), ("fundo_logo.png", visual["fundo"]["logo"])) if used]
    write_if_changed(ENGINE_DIR / "estilo_kit.txt", digest("\n".join([kit, palette, fonts, json.dumps(kit_data)]), images))
    print(f"estilo: fundo {visual['fundo']['tipo']}, avatar {avatar['canto'] if avatar['mostrar'] else 'desligado'}, fontes {', '.join(font['familia'] for font in visual['fontes'].values())}")
    return 0


if __name__ == "__main__":
    project.run_cli(main)
