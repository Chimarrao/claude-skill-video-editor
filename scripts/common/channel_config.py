#!/usr/bin/env python3
"""Preferências do canal: lê e confere o config.json.

A cópia do vídeo (animacao/config.json) vale sozinha; sem ela, vale o da raiz da skill. O que faltar no arquivo usa o padrão daqui.
Nome de opção errado, valor fora do limite ou tipo trocado é erro, com o caminho da opção: um engano de digitação nunca passa calado.

Uso: channel_config.py [arquivo ou pasta do projeto]      confere e mostra os problemas
Variável: CHANNEL_CONFIG=arquivo   usa este no lugar do da raiz da skill
"""

import difflib
import json
import os
import re
import sys
from copy import deepcopy
from pathlib import Path

# Raiz da skill
SKILL_ROOT = Path(__file__).resolve().parents[2]
# Nome do arquivo, na raiz da skill e na pasta do projeto
FILE_NAME = "config.json"
# Pasta das imagens e fontes que vêm com o motor
_ENGINE_ASSETS = "template/webdoc_engine/engine/assets"
# Valor de cada opção quando o arquivo não a traz; também define o tipo esperado
DEFAULTS = {
    "visual": {
        "cores": {"destaque": "#ffb000", "grade": "#39ff88", "positivo": "#6cf08e"},
        "fundo": {
            "tipo": "grade", "cor_base": "#04080a", "imagem": None, "logo": f"{_ENGINE_ASSETS}/img/logo_tux.png",
            "logo_opacidade": 0.12, "logo_x": 740, "logo_y": 100, "logo_largura": 440,
        },
        "avatar": {
            "mostrar": True, "imagem": f"{_ENGINE_ASSETS}/img/avatar.png", "nome": "Lucas", "canto": "inferior_direito", "tamanho": 112,
            "margem_horizontal": 26, "margem_vertical": 24, "forma": "circulo", "anel": "tracejado", "anel_cor": None, "anel_gira": True, "flutua": True,
        },
        "fontes": {
            "titulos": {"familia": "Anton", "arquivo": f"{_ENGINE_ASSETS}/fonts/anton-latin-400-normal.woff2", "arquivo_negrito": None},
            "textos": {
                "familia": "Inter", "arquivo": f"{_ENGINE_ASSETS}/fonts/inter-latin-500-normal.woff2",
                "arquivo_negrito": f"{_ENGINE_ASSETS}/fonts/inter-latin-800-normal.woff2",
            },
            "terminal": {
                "familia": "JetBrains Mono", "arquivo": f"{_ENGINE_ASSETS}/fonts/jetbrains-mono-latin-400-normal.woff2",
                "arquivo_negrito": f"{_ENGINE_ASSETS}/fonts/jetbrains-mono-latin-700-normal.woff2",
            },
        },
    },
    "broll": {"velocidade": 2.0, "velocidade_com_pessoas": 1.5, "velocidade_de_banco": 1.5, "clipe_minimo": 2.5, "clipe_maximo": 12.0},
    "montagem": {
        "pacote_de_marca": {"pasta": "private/brand_pack"},
        "musica": {"usar": True, "arquivo": None, "volume": 0.47},
        "vinheta_final": {"usar": True, "antecedencia": 6.9},
        "propaganda": {
            "pasta": "_patrocinio HostGator", "silencio_antes": 0.7, "silencio_depois": 0.28, "maximo_antes": 0.8, "maximo_depois": 0.35, "avatar_visivel": True,
        },
        "creditos": {"arquivo": "links_broll.txt", "titulo": "Vídeos de apoio (B-roll) — créditos:", "linha": "{canal} — {link}"},
        "legendas": {"usar": False},
        "transicoes": {
            "usar": True, "maximo": 12, "intervalo_minimo": 15,
            "bloco": {"tipo": "diagonal", "duracao": 0.5}, "comparacao": {"tipo": "diagonal", "duracao": 0.5}, "terminal": {"tipo": "terminal", "duracao": 0.6},
            "item": {"tipo": "empurrar", "duracao": 0.45}, "print": {"tipo": "empurrar", "duracao": 0.45},
        },
        "zoom_suave": {"usar": True, "intensidade": 0.05},
        "kdenlive": {"exportar": False, "trocar_caminho": None},
    },
}
# Situações em que uma transição pode entrar, e os desenhos aprovados pelo usuário
TRANSITION_USES, TRANSITION_KINDS = ("bloco", "comparacao", "terminal", "item", "print"), ("empurrar", "diagonal", "terminal", "nenhuma")
# Opções com lista fechada de valores
CHOICES = {
    "visual.fundo.tipo": ("grade", "cor", "imagem"),
    "visual.avatar.canto": ("inferior_direito", "inferior_esquerdo", "superior_direito", "superior_esquerdo"),
    "visual.avatar.forma": ("circulo", "quadrado"),
    "visual.avatar.anel": ("tracejado", "continuo", "nenhum"),
    **{f"montagem.transicoes.{use}.tipo": TRANSITION_KINDS for use in TRANSITION_USES},
}
# Menor e maior valor aceitos
LIMITS = {
    "visual.fundo.logo_opacidade": (0, 1),
    "visual.fundo.logo_x": (-1280, 1280),
    "visual.fundo.logo_y": (-720, 720),
    "visual.fundo.logo_largura": (10, 2560),
    "visual.avatar.tamanho": (40, 400),
    "visual.avatar.margem_horizontal": (0, 600),
    "visual.avatar.margem_vertical": (0, 400),
    "broll.velocidade": (0.25, 8),
    "broll.velocidade_com_pessoas": (0.25, 8),
    "broll.velocidade_de_banco": (0.25, 8),
    "broll.clipe_minimo": (0.5, 30),
    "broll.clipe_maximo": (1, 120),
    "montagem.musica.volume": (0, 1),
    "montagem.vinheta_final.antecedencia": (0, 60),
    "montagem.transicoes.maximo": (0, 60),
    "montagem.transicoes.intervalo_minimo": (2, 300),
    **{f"montagem.transicoes.{use}.duracao": (0.2, 1.2) for use in TRANSITION_USES},
    "montagem.zoom_suave.intensidade": (0.01, 0.3),
    "montagem.propaganda.silencio_antes": (0, 5),
    "montagem.propaganda.silencio_depois": (0, 5),
    "montagem.propaganda.maximo_antes": (0, 5),
    "montagem.propaganda.maximo_depois": (0, 5),
}
# Opções de cor, no formato #rrggbb
COLORS = {"visual.cores.destaque", "visual.cores.grade", "visual.cores.positivo", "visual.fundo.cor_base", "visual.avatar.anel_cor"}
# Opções que aceitam null; as demais precisam de valor
OPTIONAL = {
    "visual.fundo.imagem", "visual.fundo.logo", "visual.avatar.anel_cor", "montagem.musica.arquivo", "montagem.kdenlive.trocar_caminho",
    *(f"visual.fontes.{role}.{field}" for role in ("titulos", "textos", "terminal") for field in ("arquivo", "arquivo_negrito")),
}


class ConfigError(Exception):
    """Configuração com problema; a mensagem lista todos."""


def value_problem(name, value, default):
    """Confere um valor.

    Args:
        name (str): Caminho da opção, como broll.velocidade.
        value (Any): O valor lido.
        default (Any): O valor padrão, que dá o tipo.

    Returns:
        Optional[str]: O problema, ou None.
    """
    if value is None:
        return None if name in OPTIONAL else f"{name}: precisa de um valor"
    if isinstance(default, bool):
        return None if isinstance(value, bool) else f"{name}: use true ou false"
    if isinstance(default, (int, float)):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return f"{name}: precisa ser um número"
        low, high = LIMITS.get(name, (float("-inf"), float("inf")))
        return None if low <= value <= high else f"{name}: {value} está fora do limite ({low} a {high})"
    if not isinstance(value, str):
        return f"{name}: precisa ser um texto entre aspas"
    if name in COLORS and not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return f"{name}: '{value}' não é uma cor no formato #rrggbb"
    if name in CHOICES and value not in CHOICES[name]:
        return f"{name}: '{value}' não existe (opções: {', '.join(CHOICES[name])})"
    return None


def merge(values, defaults, prefix=""):
    """Junta o arquivo com os padrões.

    Args:
        values (dict): O que veio do arquivo.
        defaults (dict): Os padrões do mesmo nível.
        prefix (str): Caminho até aqui, com ponto no fim.

    Returns:
        tuple: Configuração completa e lista de problemas.
    """
    merged, problems = deepcopy(defaults), []
    for key, value in values.items():
        if key.startswith("_"):
            continue
        name = prefix + key
        if key not in defaults:
            similar = difflib.get_close_matches(key, defaults, 1)
            problems.append(f"{name}: essa opção não existe" + (f"; seria '{similar[0]}'?" if similar else ""))
        elif isinstance(defaults[key], dict):
            if isinstance(value, dict):
                merged[key], inner = merge(value, defaults[key], name + ".")
                problems += inner
            else:
                problems.append(f"{name}: precisa ser um grupo entre chaves")
        else:
            problem = value_problem(name, value, defaults[key])
            merged[key] = value
            problems += [problem] if problem else []
    return merged, problems


def settle_fonts(values, config):
    """Não deixa a fonte trocada andar com pedaço da antiga. Altera `config`.

    Args:
        values (dict): O que veio do arquivo.
        config (dict): Configuração já completa.

    Returns:
        list: Problemas em texto.
    """
    problems = []
    given = values.get("visual", {}).get("fontes", {})
    for role, font in config["visual"]["fontes"].items():
        default = DEFAULTS["visual"]["fontes"][role]
        written = given.get(role, {})
        # Só o nome da família: a pessoa quer a fonte do sistema
        if "arquivo" not in written and font["familia"] != default["familia"]:
            font["arquivo"] = None
        if font["arquivo"] is None or ("arquivo_negrito" not in written and font["arquivo"] != default["arquivo"]):
            font["arquivo_negrito"] = None
        if font["arquivo_negrito"] and font["arquivo_negrito"] == default["arquivo_negrito"] and font["arquivo"] != default["arquivo"]:
            problems.append(f"visual.fontes.{role}.arquivo_negrito: ainda é o da {default['familia']}; aponte o negrito da fonte nova ou use null")
    return problems


def cross_problems(config):
    """Combinações de opções que não funcionam juntas. Só roda quando cada valor já está certo.

    Args:
        config (dict): Configuração completa.

    Returns:
        list: Problemas em texto.
    """
    background, footage, promo, credits = config["visual"]["fundo"], config["broll"], config["montagem"]["propaganda"], config["montagem"]["creditos"]
    checks = [
        (background["tipo"] == "imagem" and not background["imagem"], "visual.fundo.imagem: o tipo 'imagem' precisa do caminho de uma imagem"),
        (footage["clipe_maximo"] < 2 * footage["clipe_minimo"], "broll.clipe_maximo: precisa ser pelo menos o dobro de clipe_minimo, para o clipe poder ser dividido"),
        (promo["silencio_antes"] > promo["maximo_antes"], "montagem.propaganda.silencio_antes: é maior que maximo_antes"),
        (promo["silencio_depois"] > promo["maximo_depois"], "montagem.propaganda.silencio_depois: é maior que maximo_depois"),
        (any(credits["linha"].count(part) != 1 for part in ("{canal}", "{link}")), "montagem.creditos.linha: precisa ter {canal} e {link}, uma vez cada"),
        ("=" not in (config["montagem"]["kdenlive"]["trocar_caminho"] or "="), "montagem.kdenlive.trocar_caminho: use 'pasta daqui=pasta de lá'"),
    ]
    return [message for failed, message in checks if failed]


def config_file(project_dir=None):
    """Arquivo que vale para um projeto.

    Args:
        project_dir (Optional[Path]): Pasta animacao/ do vídeo.

    Returns:
        Path: O do vídeo, se houver; senão o da skill.
    """
    own = Path(project_dir) / FILE_NAME if project_dir else None
    if own and own.exists():
        return own
    return Path(os.environ.get("CHANNEL_CONFIG") or SKILL_ROOT / FILE_NAME)


def load(project_dir=None):
    """Configuração completa e conferida.

    Args:
        project_dir (Optional[Path]): Pasta animacao/ do vídeo.

    Returns:
        dict: As opções, com os padrões no que faltar.
    """
    path = config_file(project_dir)
    if not path.exists():
        return deepcopy(DEFAULTS)
    try:
        values = json.loads(path.read_text(encoding="utf8"))
    except json.JSONDecodeError as error:
        raise ConfigError(f"{path}: erro de escrita na linha {error.lineno}, coluna {error.colno} (falta vírgula ou aspas?)") from error
    if not isinstance(values, dict):
        raise ConfigError(f"{path}: precisa começar com {{")
    config, problems = merge(values, DEFAULTS)
    problems = problems or settle_fonts(values, config) + cross_problems(config)
    if problems:
        raise ConfigError(f"{path}:\n" + "\n".join(f"  - {problem}" for problem in problems))
    return config


def resolve_path(text, project_dir=None):
    """Caminho de um arquivo ou pasta citado na configuração.

    Args:
        text (str): O caminho escrito.
        project_dir (Optional[Path]): Pasta animacao/ do vídeo.

    Returns:
        Path: O primeiro que existe, procurando na pasta do vídeo e na skill; se nenhum existe, o da skill.
    """
    path = Path(text).expanduser()
    if path.is_absolute():
        return path
    candidates = [Path(base) / path for base in (project_dir, SKILL_ROOT) if base]
    return next((candidate for candidate in candidates if candidate.exists()), candidates[-1])


def has_brand_pack(config, project_dir=None):
    """True se o pacote de marca existe. Sem ele não há vinheta, música do pacote nem propaganda.

    Args:
        config (dict): Configuração completa.
        project_dir (Optional[Path]): Pasta animacao/ do vídeo.

    Returns:
        bool: True se existe.
    """
    return (resolve_path(config["montagem"]["pacote_de_marca"]["pasta"], project_dir) / "pack.json").is_file()


def brand_options(config, project_dir=None):
    """Opções de montagem no formato que o build_draft.py usa na receita.

    Args:
        config (dict): Configuração completa.
        project_dir (Optional[Path]): Pasta animacao/ do vídeo.

    Returns:
        dict: Pacote de marca, música, vinheta e avatar.
    """
    assembly = config["montagem"]
    music = assembly["musica"]
    return {
        "pack": str(resolve_path(assembly["pacote_de_marca"]["pasta"], project_dir)),
        "music": music["usar"],
        "music_file": str(resolve_path(music["arquivo"], project_dir)) if music["arquivo"] else None,
        "music_volume": music["volume"],
        "ending": assembly["vinheta_final"]["usar"],
        "avatar": config["visual"]["avatar"]["mostrar"],
    }


def missing_files(config, project_dir=None):
    """Arquivos citados que não existem.

    Args:
        config (dict): Configuração completa.
        project_dir (Optional[Path]): Pasta animacao/ do vídeo.

    Returns:
        list: Problemas em texto.
    """
    visual = config["visual"]
    cited = {"visual.fundo.logo": visual["fundo"]["logo"], "visual.avatar.imagem": visual["avatar"]["imagem"], "montagem.musica.arquivo": config["montagem"]["musica"]["arquivo"]}
    if visual["fundo"]["tipo"] == "imagem":
        cited["visual.fundo.imagem"] = visual["fundo"]["imagem"]
    for role, font in visual["fontes"].items():
        cited.update({f"visual.fontes.{role}.{field}": font[field] for field in ("arquivo", "arquivo_negrito")})
    return [f"{name}: arquivo não encontrado ({text})" for name, text in cited.items() if text and not resolve_path(text, project_dir).is_file()]


def main(arguments=None):
    """Confere um arquivo de configuração.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 1 se houver problema.
    """
    given = Path((arguments or sys.argv[1:] or [SKILL_ROOT])[0])
    folder = given.parent if given.is_file() else given
    try:
        config = load(folder)
    except ConfigError as error:
        print(f"!! {error}")
        return 1
    problems = missing_files(config, folder)
    print("\n".join(f"!! {problem}" for problem in problems) or f"config ok: {config_file(folder)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
