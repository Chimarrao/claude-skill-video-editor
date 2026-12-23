"""Assuntos de coleta (scripts/images/subjects.py): listar com contagem de imagens, adicionar, editar e remover linhas do arquivo."""

import re
import shutil
import time

from fastapi import APIRouter, Body, Depends, HTTPException

from . import audit, auth, catalog, config

router = APIRouter(prefix="/api/subjects", tags=["subjects"])
LINE = re.compile(r'^\s*\("([a-z0-9_]+)",\s*"((?:[^"\\]|\\.)*)",\s*"((?:[^"\\]|\\.)*)"\),?\s*(?:#.*)?$')


def _parse_source() -> list:
    """Lê o arquivo linha a linha (slug, título da Wikipédia, tags) e associa cada linha ao último comentário de grupo.

    Returns:
        list: Dados de cada assunto, com o grupo.
    """
    rows, group = [], "—"
    for i, line in enumerate(config.SUBJECTS_PY.read_text(encoding="utf8").splitlines()):
        s = line.strip()
        if s.startswith("# ---"):
            group = s.strip("# -").strip() or group
        elif re.match(r"^[A-Z_]+ = \[", s):
            group = s.split("=")[0].strip()
        m = LINE.match(line)
        if m:
            rows.append(dict(slug=m.group(1), wiki=m.group(2), tags=m.group(3), group=group, line=i))
    return rows


@router.get("")
def list_subjects(q: str = "", status: str = "", user=Depends(auth.current_user)):
    """Assuntos de coleta, com a quantidade de imagens de cada um.

    Args:
        q (str): Texto procurado.
        status (str): Filtro pela situação da colheita.
        user (dict): Usuário conectado.

    Returns:
        dict: Assuntos e totais.
    """
    cat = catalog.load()
    counts: dict = {}
    for e in cat["images"].values():
        counts[e.get("subject")] = counts.get(e.get("subject"), 0) + 1
    done = cat.get("subjects", {})
    out = []
    for r in _parse_source():
        n = counts.get(r["slug"], 0)
        st = "colhido" if r["slug"] in done else "pendente"
        if q and q.lower() not in f"{r['slug']} {r['wiki']} {r['tags']} {r['group']}".lower():
            continue
        if status and st != status:
            continue
        out.append(dict(r, images=n, status=st, done=done.get(r["slug"], {}).get("done")))
    out.sort(key=lambda r: (r["group"], r["slug"]))
    orphan = sorted(s for s in counts if s and s not in {r["slug"] for r in _parse_source()})
    return dict(items=out, total=len(out), pending=sum(1 for r in out if r["status"] == "pendente"), orphan_subjects=orphan)


def _backup():
    """Copia subjects.py antes de alterar."""
    shutil.copy2(config.SUBJECTS_PY, config.BACKUPS / f"subjects.{time.strftime('%Y%m%d-%H%M%S')}.py")


def _clean(s: str) -> str:
    """Texto seguro para entrar entre aspas no código.

    Args:
        s (Any): Texto recebido.

    Returns:
        str: O texto limpo.
    """
    return str(s).replace("\\", "").replace('"', "'").strip()


@router.post("")
def add(body: dict = Body(...), user=Depends(auth.editor)):
    """Inclui um assunto.

    Args:
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Identificador criado.
    """
    slug = re.sub(r"[^a-z0-9_]", "_", str(body.get("slug", "")).lower()).strip("_")
    wiki, tags = _clean(body.get("wiki", "")), _clean(body.get("tags", ""))
    if not slug or not wiki:
        raise HTTPException(400, "slug e título da Wikipédia são obrigatórios")
    if any(r["slug"] == slug for r in _parse_source()):
        raise HTTPException(409, "Já existe um assunto com esse slug")
    src = config.SUBJECTS_PY.read_text(encoding="utf8")
    marker = "]\nSUBJECTS = []"
    if marker not in src:
        raise HTTPException(500, "Marcador do arquivo subjects.py não encontrado")
    _backup()
    src = src.replace(marker, f'    ("{slug}", "{wiki}", "{tags}"),\n{marker}', 1)
    config.SUBJECTS_PY.write_text(src, encoding="utf8")
    audit.log(user["username"], "assunto.adicionar", slug, wiki)
    return dict(ok=True, slug=slug)


@router.put("/{slug}")
def edit(slug: str, body: dict = Body(...), user=Depends(auth.editor)):
    """Altera um assunto.

    Args:
        slug (str): Identificador do assunto.
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Confirmação.
    """
    rows = [r for r in _parse_source() if r["slug"] == slug]
    if not rows:
        raise HTTPException(404)
    wiki, tags = _clean(body.get("wiki", rows[0]["wiki"])), _clean(body.get("tags", rows[0]["tags"]))
    lines = config.SUBJECTS_PY.read_text(encoding="utf8").splitlines()
    _backup()
    lines[rows[0]["line"]] = f'    ("{slug}", "{wiki}", "{tags}"),'
    config.SUBJECTS_PY.write_text("\n".join(lines) + "\n", encoding="utf8")
    audit.log(user["username"], "assunto.editar", slug, f"{wiki} | {tags}")
    return dict(ok=True)


@router.delete("/{slug}")
def remove(slug: str, user=Depends(auth.editor)):
    """Exclui um assunto.

    Args:
        slug (str): Identificador do assunto.
        user (dict): Usuário conectado.

    Returns:
        dict: Confirmação e aviso.
    """
    rows = [r for r in _parse_source() if r["slug"] == slug]
    if not rows:
        raise HTTPException(404)
    lines = config.SUBJECTS_PY.read_text(encoding="utf8").splitlines()
    _backup()
    del lines[rows[0]["line"]]
    config.SUBJECTS_PY.write_text("\n".join(lines) + "\n", encoding="utf8")
    audit.log(user["username"], "assunto.remover", slug)
    return dict(ok=True, note="As imagens já colhidas continuam na biblioteca.")


@router.get("/steam-search")
def steam_search(term: str, user=Depends(auth.current_user)):
    """Busca jogos na loja da Steam (API pública) para achar o appid usado pelo steam_art.py.

    Args:
        term (str): Texto procurado.
        user (dict): Usuário conectado.

    Returns:
        list: Pares (código, nome).
    """
    import json
    import urllib.parse
    import urllib.request

    u = "https://store.steampowered.com/api/storesearch/?" + urllib.parse.urlencode(dict(term=term, cc="us", l="en"))
    try:
        d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "animacao-narracao-admin/1.0"}), timeout=20).read())
    except Exception as ex:
        raise HTTPException(502, f"Steam indisponível: {ex}")
    return [(i["id"], i["name"]) for i in d.get("items", [])[:8]]
