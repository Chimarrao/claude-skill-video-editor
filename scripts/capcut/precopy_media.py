#!/usr/bin/env python3
"""Copia a mídia de uma receita para a pasta do rascunho, em etapas retomáveis (para disco lento ou chamadas com limite de tempo).

Uso: CAPCUT_DRAFTS_DIR=... precopy_media.py spec.json [segundos=140]
Depois: CAPCUT_RESUME=1 build_draft.py spec.json
"""

import json
import os
import shutil
import sys
import time
from pathlib import Path

# Segundos que uma chamada pode gastar copiando
DEFAULT_BUDGET = 140


def spec_files(spec):
    """Todos os arquivos que a receita usa, na ordem em que devem ser copiados.

    Args:
        spec (dict): Receita da montagem.

    Returns:
        list: Os arquivos.
    """
    files = [spec["voice"], spec.get("filler")]
    files += [clip["file"] for clip in spec.get("clips", [])]
    files += [part["file"] for part in spec.get("overlay_parts", [])]
    if spec.get("sfx"):
        files.append(spec["sfx"]["file"])
    return [Path(file) for file in files if file]


def copy_pending(files, media_dir, budget, clock=time.time):
    """Copia o que falta até estourar o tempo. Devolve quantos arquivos ficaram para a próxima chamada.

    Args:
        files (list): Arquivos.
        media_dir (Path): Pasta media/ do rascunho.
        budget (float): Tempo disponível, em segundos.
        clock (Callable): Relógio, em segundos.

    Returns:
        int: Quantidade que falta.
    """
    started, pending = clock(), 0
    for source in files:
        target = media_dir / source.name
        if target.exists() and target.stat().st_size == source.stat().st_size:
            continue
        if clock() - started > budget:
            pending += 1
            continue
        # Copia com nome provisório: um corte no meio não deixa arquivo pela metade com o nome certo
        partial = media_dir / f"{source.name}.part"
        shutil.copyfile(source, partial)
        os.replace(partial, target)
        print("ok", source.name)
    return pending


def main(arguments):
    """Lê a receita e copia a mídia; imprime "faltam N".

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    spec = json.loads(Path(arguments[0]).read_text(encoding="utf8"))
    budget = float(arguments[1]) if len(arguments) > 1 else DEFAULT_BUDGET
    media_dir = Path(os.environ["CAPCUT_DRAFTS_DIR"]) / spec["name"] / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    print("faltam", copy_pending(spec_files(spec), media_dir, budget))


if __name__ == "__main__":
    main(sys.argv[1:])
