"""Banco SQLite da skill (assets.db privado e assets.publico.db): estatísticas, transcrições, vídeos referenciados, variações de lista e console SQL somente leitura."""

import sqlite3

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import FileResponse

from . import audit, auth, catalog, config

router = APIRouter(prefix="/api/db", tags=["db"])


def _conn(path, ro=True):
    """Abre um banco, só para leitura por padrão; 404 se não existir.

    Args:
        path (Path): Caminho do arquivo.
        ro (bool): Abre só para leitura.

    Returns:
        sqlite3.Connection: A conexão.
    """
    if not path.exists():
        raise HTTPException(404, f"{path.name} não existe")
    c = sqlite3.connect(f"file:{path}?mode={'ro' if ro else 'rw'}", uri=True, timeout=20)
    c.row_factory = sqlite3.Row
    return c


@router.get("/overview")
def overview(user=Depends(auth.current_user)):
    """Números dos dois bancos: tamanho, tabelas e linhas.

    Returns:
        dict: Números por banco, a consistência e as pastas.
    """
    out = {}
    for label, path in (("privado", config.ASSETS_DB), ("publico", config.PUBLIC_DB)):
        if not path.exists():
            out[label] = None
            continue
        c = _conn(path)
        tables = {}
        for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            tables[t] = c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        out[label] = dict(file=path.name, bytes=path.stat().st_size, tables=tables)
        c.close()
    # consistência catálogo × banco × disco
    imgs = catalog.images()
    c = _conn(config.ASSETS_DB) if config.ASSETS_DB.exists() else None
    if c:
        rows = {r[0]: r[1] for r in c.execute("SELECT name, file FROM assets")}
        c.close()
        out["consistencia"] = dict(
            catalogo=len(imgs),
            no_banco=len(rows),
            fora_do_banco=len([n for n in imgs if n not in rows]),
            banco_sem_catalogo=len([n for n in rows if n not in imgs]),
            arquivos_ausentes=len([n for n, f in rows.items() if f and not (config.SKILL_ROOT / f).exists()]),
        )
    out["pastas"] = dict(
        library=len([1 for _ in config.LIB.glob("*")]) if config.LIB.exists() else 0,
        images=len([1 for _ in config.IMG_DIR.glob("*/*/*")]) if config.IMG_DIR.exists() else 0,
        public_images=len([1 for _ in config.PUBLIC_IMG.glob("**/*.*")]) if config.PUBLIC_IMG.exists() else 0,
    )
    return out


@router.get("/transcripts")
def transcripts(user=Depends(auth.current_user)):
    """Transcrições guardadas, sem o texto.

    Returns:
        list: Uma linha por transcrição.
    """
    c = _conn(config.ASSETS_DB)
    try:
        rows = [dict(r) for r in c.execute("SELECT sha1, model, aligned, file, bytes, duration, language, created, note, LENGTH(json) AS json_bytes FROM transcripts ORDER BY created DESC")]
    except sqlite3.OperationalError:
        rows = []
    c.close()
    return rows


@router.get("/transcripts/{sha1}")
def transcript(sha1: str, aligned: int = 0, user=Depends(auth.current_user)):
    """Texto de uma transcrição.

    Args:
        sha1 (str): Hash do áudio.
        aligned (int): 1 para a transcrição com alinhamento fino.
        user (dict): Usuário conectado.

    Returns:
        dict: Duração, segmentos e texto.
    """
    c = _conn(config.ASSETS_DB)
    r = c.execute("SELECT json FROM transcripts WHERE sha1=? AND aligned=?", (sha1, aligned)).fetchone()
    c.close()
    if not r:
        raise HTTPException(404)
    import json

    d = json.loads(r[0])
    text = "\n".join(f"[{int(s['start']//60):02d}:{s['start']%60:05.2f}] {s['text']}" for s in d.get("segments", []))
    return dict(duration=d.get("duration"), segments=len(d.get("segments", [])), text=text)


@router.delete("/transcripts/{sha1}")
def delete_transcript(sha1: str, user=Depends(auth.admin_only)):
    """Apaga uma transcrição.

    Args:
        sha1 (str): Hash do áudio.
        user (dict): Usuário conectado.

    Returns:
        dict: Quantas linhas saíram.
    """
    c = _conn(config.ASSETS_DB, ro=False)
    n = c.execute("DELETE FROM transcripts WHERE sha1=?", (sha1,)).rowcount
    c.commit()
    c.close()
    audit.log(user["username"], "db.transcricao.excluir", sha1, f"{n} linhas")
    return dict(ok=True, deleted=n)


@router.get("/videos")
def videos(user=Depends(auth.current_user)):
    """Vídeos registrados.

    Returns:
        list: Uma linha por vídeo.
    """
    c = _conn(config.ASSETS_DB)
    try:
        rows = [dict(r) for r in c.execute("SELECT * FROM videos")]
    except sqlite3.OperationalError:
        rows = []
    c.close()
    return rows


@router.get("/variations")
def variations(user=Depends(auth.current_user)):
    """Variações de lista guardadas.

    Returns:
        list: Uma linha por variação.
    """
    c = _conn(config.ASSETS_DB)
    try:
        rows = [dict(r) for r in c.execute("SELECT id, name, usage, description, chosen, note, origin, created, thumb_file, LENGTH(code) AS code_bytes FROM list_variations ORDER BY id")]
    except sqlite3.OperationalError:
        rows = []
    c.close()
    return rows


@router.get("/variations/{vid}/thumb")
def variation_thumb(vid: str, user=Depends(auth.current_user)):
    """Miniatura de uma variação.

    Args:
        vid (str): Código da variação.
        user (dict): Usuário conectado.

    Returns:
        FileResponse: A imagem.
    """
    c = _conn(config.ASSETS_DB)
    r = c.execute("SELECT thumb_file FROM list_variations WHERE id=?", (vid,)).fetchone()
    c.close()
    p = config.SKILL_ROOT / r[0] if r and r[0] else None
    if not p or not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


@router.post("/query")
def query(body: dict = Body(...), user=Depends(auth.current_user)):
    """Console SQL SOMENTE LEITURA (conexão aberta com mode=ro: qualquer escrita falha).

    Args:
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Colunas, linhas e se o resultado foi cortado.
    """
    sql = str(body.get("sql", "")).strip().rstrip(";")
    which = config.PUBLIC_DB if body.get("db") == "publico" else config.ASSETS_DB
    if not sql.lower().startswith(("select", "pragma", "with", "explain")):
        raise HTTPException(400, "Somente SELECT/PRAGMA/WITH")
    c = _conn(which)
    try:
        cur = c.execute(sql)
        cols = [d[0] for d in cur.description or []]
        rows = [[(v if not isinstance(v, (bytes, bytearray)) else f"<{len(v)} bytes>") for v in r] for r in cur.fetchmany(500)]
        # base64 gigantes não devem estourar a tela
        rows = [[(v[:200] + "…") if isinstance(v, str) and len(v) > 300 else v for v in r] for r in rows]
    except sqlite3.Error as ex:
        raise HTTPException(400, str(ex))
    finally:
        c.close()
    return dict(columns=cols, rows=rows, truncated=len(rows) == 500)
