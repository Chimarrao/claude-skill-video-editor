"""Auditoria: toda ação que altera algo (login, editar, excluir, publicar…) vira uma linha em data/audit.jsonl."""

import json
import threading
import time

from . import config

# Registro das ações, uma por linha, em JSON
FILE = config.DATA / "audit.jsonl"
_lock = threading.Lock()


def log(user: str, action: str, target: str = "", detail: str = "") -> None:
    """Acrescenta uma linha ao registro de auditoria.

    Args:
        user (dict): Usuário conectado.
        action (str): Nome da ação.
        target (str): O que foi alterado.
        detail (str): Detalhe.
    """
    row = dict(ts=time.strftime("%Y-%m-%d %H:%M:%S"), user=user, action=action, target=target, detail=detail[:500])
    with _lock:
        with FILE.open("a", encoding="utf8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def tail(n: int = 200, q: str = "") -> list:
    """Últimas `n` linhas, da mais nova para a mais velha; `q` filtra pelo texto.

    Args:
        n (int): Quantidade.
        q (str): Texto procurado.

    Returns:
        list: Linhas do registro.
    """
    if not FILE.exists():
        return []
    rows = []
    with FILE.open(encoding="utf8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except Exception:
                continue
            if q and q.lower() not in json.dumps(r, ensure_ascii=False).lower():
                continue
            rows.append(r)
    return rows[-n:][::-1]
