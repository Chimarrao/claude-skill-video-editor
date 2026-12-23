#!/usr/bin/env python3
"""Backup das imagens da skill que não vão para o git, no Backblaze B2. Só envia e apaga; nunca baixa.

Uso:
    backup_assets.py                    envia o que mudou e apaga de lá o que foi apagado aqui
    backup_assets.py --dry-run          só mostra o que faria
    backup_assets.py --seconds 150      para depois desse tempo; rodar de novo continua
    backup_assets.py --allow-mass-delete    aceita apagar muitos arquivos de uma vez

Travas:
    - o total nunca passa de B2_LIMIT_GB: o que não couber fica de fora e aparece no resumo;
    - se uma pasta sumir, ou se faltarem arquivos demais, nada é apagado do backup.

Precisa de B2_KEY_ID e B2_APPLICATION_KEY no .env. Para rodar sozinho todo dia: install_schedule.sh.
"""

import argparse
import hashlib
import json
import sqlite3
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "common")]

from b2_client import B2Client, modified_millis  # noqa: E402
from settings import get_setting  # noqa: E402
from web import HttpError  # noqa: E402

# Raiz da skill
ROOT = Path(__file__).resolve().parents[2]
# O que vai para o backup, do mais ao menos importante: se faltar espaço, o fim da lista fica de fora
FOLDERS = ("private", "images/private/bank", "images/private/variations", "images/private/originals")
# Pasta dos vídeos de stock, que pode não existir. Os vídeos em si vão para o Telegram; aqui ficam só as miniaturas e as prévias
VIDEO_FOLDER = "videos/stock"
# Miniaturas, prévias e quadros, dentro dela
VIDEO_IMAGES = (".thumbs/*.jpg", ".previews/*.mp4", ".frames/*/*.webp")
# Catálogo das imagens, o primeiro a subir
CATALOG = "database/image_catalog.json"
# Banco privado
DATABASE = "database/assets.db"
# Resultado da última execução; não vai para o git nem para o backup
STATUS = "database/backup_status.json"
# Arquivos que o sistema cria sozinho
IGNORED_NAMES = (".DS_Store", "Thumbs.db")
# Pastas que não entram
IGNORED_FOLDERS = ("__pycache__",)
# Bytes de um gigabyte, como o Backblaze conta
GIGABYTE = 10**9
# Fração do limite usada de fato, para sobrar uma folga
USABLE = 0.98
# Acima destes dois números juntos, apagar em massa precisa de confirmação
MAX_DELETES, MAX_DELETE_RATIO = 50, 0.10
# Envios ao mesmo tempo
THREADS = 16


@dataclass
class Plan:
    """O que falta para o backup ficar igual às pastas daqui.

    Attributes:
        uploads (list): Pares (nome no bucket, arquivo local) a enviar.
        removed (list): Arquivos do bucket que não existem mais aqui.
        old_versions (list): Versões antigas de arquivos que continuam existindo.
        left_out (list): Nomes que não cabem no limite.
        total (int): Bytes no bucket quando terminar.
    """

    uploads: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    old_versions: list = field(default_factory=list)
    left_out: list = field(default_factory=list)
    total: int = 0


def local_files(root=ROOT):
    """Arquivos daqui que entram no backup, em ordem de importância.

    Args:
        root (Path): Raiz da skill.

    Returns:
        dict: Caminho relativo, que é o nome no bucket, e o arquivo.

    Raises:
        SystemExit: Se uma das pastas sumiu ou ficou vazia.
    """
    files = {CATALOG: root / CATALOG} if (root / CATALOG).exists() else {}
    for folder in FOLDERS:
        found = [
            path for path in sorted((root / folder).rglob("*"))
            if path.is_file() and path.name not in IGNORED_NAMES and not set(path.parts).intersection(IGNORED_FOLDERS)
        ]
        if not found:
            raise SystemExit(f"a pasta {folder} sumiu ou está vazia: o backup não foi alterado")
        files.update((path.relative_to(root).as_posix(), path) for path in found)
    for pattern in VIDEO_IMAGES:
        files.update((path.relative_to(root).as_posix(), path) for path in sorted((root / VIDEO_FOLDER).glob(pattern)))
    return files


def copy_database(source, folder):
    """Copia o banco de forma segura, mesmo com outro programa gravando nele.

    Args:
        source (Path): O banco.
        folder (Path): Onde pôr a cópia.

    Returns:
        Path: A cópia, com a mesma data do original.
    """
    import os

    target = Path(folder) / source.name
    original, copy = sqlite3.connect(f"file:{source}?mode=ro", uri=True), sqlite3.connect(target)
    original.backup(copy)
    original.close()
    copy.close()
    details = source.stat()
    os.utime(target, ns=(details.st_atime_ns, details.st_mtime_ns))
    return target


def is_same(path, remote):
    """Diz se o arquivo daqui é igual ao do bucket.

    Args:
        path (Path): Arquivo local.
        remote (RemoteFile): Versão guardada.

    Returns:
        bool: True se nada mudou. O hash só é calculado quando a data difere e o tamanho não.
    """
    if path.stat().st_size != remote.size:
        return False
    return modified_millis(path) == remote.modified or hashlib.sha1(path.read_bytes()).hexdigest() == remote.sha1


def make_plan(files, versions, limit):
    """Compara os dois lados.

    Args:
        files (dict): Arquivos locais por nome.
        versions (Iterable[RemoteFile]): Tudo que está no bucket, com a versão mais nova de cada arquivo primeiro.
        limit (int): Máximo de bytes no bucket.

    Returns:
        Plan: O que enviar e o que apagar.
    """
    plan, current = Plan(), {}
    for version in versions:
        if version.name not in files:
            plan.removed.append(version)
        elif version.name in current:
            plan.old_versions.append(version)
        else:
            current[version.name] = version
    changed = [name for name, path in files.items() if name not in current or not is_same(path, current[name])]
    plan.total = sum(version.size for name, version in current.items() if name not in set(changed))
    for name in changed:
        size = files[name].stat().st_size
        if plan.total + size > limit:
            plan.left_out.append(name)
            # sem espaço para a versão nova, a antiga continua valendo
            plan.total += current[name].size if name in current else 0
            continue
        plan.total += size
        plan.uploads.append((name, files[name]))
        if name in current:
            plan.old_versions.append(current[name])
    return plan


def is_mass_delete(plan, file_count):
    """Diz se o plano apaga tanto que parece acidente.

    Args:
        plan (Plan): O plano.
        file_count (int): Quantos arquivos existem aqui.

    Returns:
        bool: True se for preciso confirmar.
    """
    return len(plan.removed) > MAX_DELETES and len(plan.removed) > MAX_DELETE_RATIO * (file_count + len(plan.removed))


def run_plan(client, plan, deadline):
    """Executa o plano: primeiro libera espaço, depois envia e por fim apaga as versões trocadas.

    Args:
        client (B2Client): Acesso ao bucket.
        plan (Plan): O que fazer.
        deadline (Optional[float]): Instante, de time.time, em que os envios novos param.

    Returns:
        tuple: Quantos arquivos subiram e a lista de falhas.
    """
    sent, failures = [], []

    def upload(item):
        """Envia um arquivo, se ainda houver tempo.

        Args:
            item (tuple): Nome no bucket e arquivo local.
        """
        name, path = item
        if deadline and time.time() > deadline:
            return
        try:
            client.upload(path, name)
            sent.append(name)
        except (HttpError, OSError) as error:
            failures.append(f"{name}: {error}")

    with ThreadPoolExecutor(THREADS) as pool:
        list(pool.map(client.delete, plan.removed))
        list(pool.map(upload, plan.uploads))
        # a versão antiga só sai depois que a nova chegou
        waiting = {name for name, _ in plan.uploads} - set(sent)
        list(pool.map(client.delete, [version for version in plan.old_versions if version.name not in waiting]))
    return len(sent), failures


def describe(plan, limit):
    """Resumo do plano.

    Args:
        plan (Plan): O plano.
        limit (int): Limite em bytes.

    Returns:
        str: Texto para mostrar.
    """
    size = sum(path.stat().st_size for _, path in plan.uploads)
    lines = [f"enviar {len(plan.uploads)} ({size / GIGABYTE:.2f} GB) · apagar {len(plan.removed)} · versões antigas {len(plan.old_versions)} · total no fim {plan.total / GIGABYTE:.2f} de {limit / GIGABYTE:.2f} GB"]
    if plan.left_out:
        lines.append(f"!! SEM ESPAÇO para {len(plan.left_out)} arquivo(s), a começar por {plan.left_out[0]}")
    return "\n".join(lines)


def parse_options(arguments):
    """Lê a linha de comando.

    Args:
        arguments (Optional[list]): Argumentos; None usa os do programa.

    Returns:
        argparse.Namespace: As opções.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="só mostra o que faria")
    parser.add_argument("--seconds", type=float, help="para de enviar depois deste tempo")
    parser.add_argument("--allow-mass-delete", action="store_true", help="aceita apagar muitos arquivos de uma vez")
    return parser.parse_args(arguments)


def save_status(plan, limit, sent=0, failures=()):
    """Anota o resultado da última execução, para o painel mostrar.

    Args:
        plan (Plan): O plano.
        limit (int): Limite em bytes.
        sent (int): Quantos arquivos subiram.
        failures (Iterable[str]): O que falhou.
    """
    status = {
        "when": time.time(), "total": plan.total, "limit": limit, "pending": len(plan.uploads) - sent, "to_delete": len(plan.removed),
        "left_out": len(plan.left_out), "failures": list(failures)[:10],
    }
    (ROOT / STATUS).write_text(json.dumps(status, ensure_ascii=False), encoding="utf8")


def main(arguments=None):
    """Faz o backup.

    Args:
        arguments (Optional[list]): Argumentos; None usa os do programa.

    Returns:
        int: 0 se terminou, 2 se falta enviar algo, 1 se houve problema.
    """
    options = parse_options(arguments)
    deadline = time.time() + options.seconds if options.seconds else None
    key_id, key = get_setting("B2_KEY_ID"), get_setting("B2_APPLICATION_KEY")
    if not key_id or not key:
        raise SystemExit("faltam B2_KEY_ID e B2_APPLICATION_KEY no .env")
    limit = int(float(get_setting("B2_LIMIT_GB", "10")) * GIGABYTE * USABLE)
    with tempfile.TemporaryDirectory() as folder:
        files = local_files()
        if (ROOT / DATABASE).exists():
            files = {DATABASE: copy_database(ROOT / DATABASE, folder), **files}
        client = B2Client(key_id, key)
        plan = make_plan(files, client.list_versions(), limit)
        print(describe(plan, limit), flush=True)
        if is_mass_delete(plan, len(files)) and not options.allow_mass_delete:
            print(f"!! {len(plan.removed)} arquivos sumiram daqui: nada foi apagado do backup. Se foi de propósito, use --allow-mass-delete")
            plan.removed = []
        if options.dry_run:
            save_status(plan, limit)
            return 0
        sent, failures = run_plan(client, plan, deadline)
        plan.removed = []
        save_status(plan, limit, sent, failures)
    missing = len(plan.uploads) - sent
    print(f"enviados {sent}; faltam {missing}")
    for failure in failures[:10]:
        print("!!", failure)
    if failures or plan.left_out:
        return 1
    return 2 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
