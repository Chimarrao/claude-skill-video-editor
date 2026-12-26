"""Nomes de marcas, programas e sistemas que têm logo na base da skill, para reconhecer quando um deles é dito ou aparece escrito."""

import json
import re
import sqlite3
import unicodedata

import project

# Pastas de produto com nome de coisa comum: sozinhas não dizem de que marca se trata ("photos" é de quem?)
COMMON_WORDS = {
    "action", "activity", "calculator", "calendar", "camera", "chat", "cloud", "contacts", "docs", "drive", "files", "forms", "framework", "home", "keep", "mail",
    "maps", "meet", "messages", "music", "news", "notes", "photos", "play", "server", "sheets", "slides", "store", "terminal", "translate", "video", "wallet", "watch",
}
# Assunto do canal inteiro: ouvir ou ler isto não distingue nada
GENERIC_NAMES = {"linux", "tux", "youtube", "gnulinux"}
# Nome mais curto que isso casa com qualquer sigla
MIN_LENGTH = 3
# Maior nome procurado num texto, em palavras (ex.: Red Hat Enterprise)
MAX_WORDS = 3


def compact(text):
    """Texto sem acento, espaço, pontuação nem maiúscula: `Linux Mint` e `linux_mint` ficam iguais.

    Args:
        text (str): O texto.

    Returns:
        str: Só letras e números.
    """
    plain = unicodedata.normalize("NFD", text.lower())
    return re.sub(r"[^a-z0-9]", "", plain)


def names_of_folder(folder):
    """Nomes que uma pasta de logo representa: `meta/whatsapp` vale por whatsapp e por metawhatsapp.

    Args:
        folder (str): Pasta dentro de logos/.

    Returns:
        set: Nomes compactos.
    """
    parts = folder.split("/")
    names = {compact("".join(parts[start:])) for start in range(len(parts) - 1)}
    last = compact(parts[-1])
    if len(parts) == 1 or last not in COMMON_WORDS:
        names.add(last)
    return {name for name in names if len(name) >= MIN_LENGTH and not name.isdigit()}


def private_subjects(root):
    """Assuntos com logo na base particular, que não vai para o git e pode não existir.

    Args:
        root (Path): Raiz da skill.

    Returns:
        list: Os assuntos.
    """
    database = root / "database" / "assets.db"
    if not database.exists():
        return []
    connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    try:
        query = "SELECT DISTINCT subject FROM assets WHERE kind='logo' AND file LIKE '%/private/%' AND COALESCE(quality, 'ok')='ok' AND subject IS NOT NULL"
        return [row[0] for row in connection.execute(query)]
    except sqlite3.DatabaseError:
        return []
    finally:
        connection.close()


def load_names(root=None):
    """Todos os nomes com logo na base.

    Args:
        root (Optional[Path]): Raiz da skill; None acha sozinho.

    Returns:
        dict: Nome compacto e onde a logo está.
    """
    root = root or project.skill_root()
    names = {}
    for subject in private_subjects(root):
        # `si_` marca o que veio do Simple Icons; o resto do nome é a marca
        name = compact(subject.removeprefix("si_"))
        if len(name) >= MIN_LENGTH and not name.isdigit():
            names[name] = f"base particular: {subject}"
    catalog = json.loads((root / "images" / "public" / "catalog.json").read_text(encoding="utf8"))
    for image in catalog["images"]:
        folder, _, _ = image["path"].rpartition("/")
        if folder.startswith("logos/"):
            names.update(dict.fromkeys(names_of_folder(folder.removeprefix("logos/")), folder))
    for alias, target in catalog["aliases"].items():
        if target.startswith("logos/") and len(compact(alias)) >= MIN_LENGTH:
            names[compact(alias)] = target
    return names


def find_names(words, names, capitalized=False):
    """Nomes conhecidos dentro de uma lista de palavras.

    Args:
        words (list): As palavras, em ordem.
        names (dict): O resultado de load_names.
        capitalized (bool): Só aceita nome que começa com maiúscula, para `meta` (objetivo) não virar a empresa.

    Returns:
        set: Os nomes compactos, sem os genéricos.
    """
    found = set()
    for start in range(len(words)):
        if capitalized and not words[start][:1].isupper():
            continue
        for size in range(1, MAX_WORDS + 1):
            name = compact("".join(words[start : start + size]))
            if name in names and name not in GENERIC_NAMES:
                found.add(name)
    return found


def find_versions(words, names):
    """Versões ditas logo depois de um nome: `Fedora 45` vira {fedora: {45}}.

    Args:
        words (list): As palavras, em ordem.
        names (dict): O resultado de load_names.

    Returns:
        dict: Conjunto de versões por nome compacto.
    """
    versions = {}
    for before, after in zip(words, words[1:]):
        number = re.fullmatch(r"\D?(\d{1,2})(?:\.\d+)*\D?", after)
        name = compact(before)
        if number and name in names and name not in GENERIC_NAMES:
            versions.setdefault(name, set()).add(number.group(1))
    return versions
