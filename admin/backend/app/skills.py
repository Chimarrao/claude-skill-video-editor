"""Skills: descobrir (pastas com SKILL.md), navegar na árvore, ler/editar/criar/excluir arquivos de texto com backup automático, buscar conteúdo."""

import re
import shutil
import time
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException, Query

from . import audit, auth, config

router = APIRouter(prefix="/api/skills", tags=["skills"])
# Extensões que o editor abre como texto
TEXT_EXT = {".md", ".py", ".sh", ".ts", ".tsx", ".js", ".mjs", ".json", ".txt", ".yml", ".yaml", ".css", ".html", ".toml", ".cfg", ".ini", ".csv", ".meta", ".gitignore", ""}
# Pastas que ficam fora da busca e das contagens
SKIP_DIRS = {".git", "node_modules", "venv", "venv_align", "__pycache__", "images", "dist", ".vite"}
# Maior arquivo aberto no editor, em bytes
MAX_TEXT = 1_500_000


def _roots() -> list:
    """Pastas de skills configuradas que existem.

    Returns:
        list: As pastas.
    """
    out = []
    for r in config.settings().get("skills_roots", []):
        p = Path(r).expanduser()
        if p.exists() and p not in out:
            out.append(p)
    return out


def _frontmatter(md: Path) -> dict:
    """Cabeçalho (nome e descrição) de um SKILL.md.

    Args:
        md (str): Texto do SKILL.md.

    Returns:
        dict: Campos do cabeçalho.
    """
    try:
        text = md.read_text(encoding="utf8", errors="ignore")[:6000]
    except Exception:
        return {}
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    fm = {}
    if m:
        for line in m.group(1).splitlines():
            if ":" in line and not line.startswith(" "):
                k, v = line.split(":", 1)
                fm[k.strip()] = v.strip().strip('"')
    return fm


def _dir_stats(p: Path) -> dict:
    """Quantidade e tamanho dos arquivos de uma pasta.

    Args:
        p (Path): A pasta.

    Returns:
        dict: files e bytes.
    """
    n = size = 0
    for f in p.rglob("*"):
        if any(part in SKIP_DIRS for part in f.relative_to(p).parts[:-1]):
            continue
        if f.is_file():
            n += 1
            try:
                size += f.stat().st_size
            except OSError:
                pass
    return dict(files=n, bytes=size)


def find_skill(sid: str) -> Path:
    """Pasta de uma skill; 404 se não existir.

    Args:
        sid (str): Identificador da skill.

    Returns:
        Path: A pasta.
    """
    for root in _roots():
        p = root / sid
        if (p / "SKILL.md").exists():
            return p
    raise HTTPException(404, "Skill não encontrada")


def _safe(skill: Path, rel: str) -> Path:
    """Caminho dentro da skill; recusa os que saem dela.

    Args:
        skill (Path): Pasta da skill.
        rel (str): Caminho relativo pedido.

    Returns:
        Path: O caminho completo.
    """
    p = (skill / rel).resolve()
    if not config.inside(p, skill):
        raise HTTPException(400, "Caminho fora da skill")
    return p


@router.get("")
def list_skills(user=Depends(auth.current_user)):
    """Todas as skills.

    Returns:
        list: Dados de cada skill.
    """
    out = []
    for root in _roots():
        for d in sorted(root.iterdir()):
            if d.is_dir() and (d / "SKILL.md").exists():
                fm = _frontmatter(d / "SKILL.md")
                st = _dir_stats(d)
                out.append(dict(id=d.name, root=str(root), name=fm.get("name", d.name), description=fm.get("description", ""), path=str(d), skill_md_bytes=(d / "SKILL.md").stat().st_size, modified=time.strftime("%Y-%m-%d %H:%M", time.localtime((d / "SKILL.md").stat().st_mtime)), **st))
    return out


@router.get("/{sid}/tree")
def tree(sid: str, path: str = "", user=Depends(auth.current_user)):
    """Conteúdo de uma pasta da skill.

    Args:
        sid (str): Identificador da skill.
        path (str): Pasta, a partir da raiz da skill.
        user (dict): Usuário conectado.

    Returns:
        dict: Itens da pasta.
    """
    sk = find_skill(sid)
    base = _safe(sk, path)
    if not base.is_dir():
        raise HTTPException(400, "Não é pasta")
    items = []
    for p in sorted(base.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
        if p.name in (".DS_Store",):
            continue
        d = p.is_dir()
        hidden = d and p.name in SKIP_DIRS
        items.append(dict(name=p.name, dir=d, size=None if d else p.stat().st_size, editable=(not d) and p.suffix.lower() in TEXT_EXT and p.stat().st_size <= MAX_TEXT, skipped=hidden, children=(len(list(p.iterdir())) if d and not hidden else None)))
    return dict(path=path, items=items)


@router.get("/{sid}/file")
def read_file(sid: str, path: str, user=Depends(auth.current_user)):
    """Texto de um arquivo da skill.

    Args:
        sid (str): Identificador da skill.
        path (str): Arquivo, a partir da raiz da skill.
        user (dict): Usuário conectado.

    Returns:
        dict: Texto e data da alteração.
    """
    sk = find_skill(sid)
    p = _safe(sk, path)
    if not p.is_file():
        raise HTTPException(404)
    if p.suffix.lower() not in TEXT_EXT or p.stat().st_size > MAX_TEXT:
        raise HTTPException(415, "Arquivo binário ou grande demais para o editor")
    return dict(path=path, content=p.read_text(encoding="utf8", errors="replace"), bytes=p.stat().st_size, modified=p.stat().st_mtime)


@router.put("/{sid}/file")
def write_file(sid: str, body: dict = Body(...), user=Depends(auth.editor)):
    """Grava um arquivo, com cópia de segurança do anterior.

    Args:
        sid (str): Identificador da skill.
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Data da alteração.
    """
    sk = find_skill(sid)
    path = body.get("path", "")
    p = _safe(sk, path)
    if p.suffix.lower() not in TEXT_EXT:
        raise HTTPException(415, "Extensão não permitida")
    if any(part in SKIP_DIRS for part in p.relative_to(sk.resolve()).parts[:-1]):
        raise HTTPException(400, "Pasta protegida")
    content = body.get("content", "")
    if len(content.encode()) > MAX_TEXT:
        raise HTTPException(413, "Conteúdo grande demais")
    if p.exists():
        if body.get("expected_modified") and abs(p.stat().st_mtime - float(body["expected_modified"])) > 0.01:
            raise HTTPException(409, "O arquivo mudou no disco desde que você abriu. Recarregue antes de salvar.")
        bdir = config.BACKUPS / sid / Path(path).parent
        bdir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, bdir / f"{Path(path).name}.{time.strftime('%Y%m%d-%H%M%S')}.bak")
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf8")
    audit.log(user["username"], "skill.arquivo.salvar", f"{sid}/{path}", f"{len(content)} caracteres")
    return dict(ok=True, modified=p.stat().st_mtime)


@router.get("/{sid}/backups")
def backups(sid: str, path: str, user=Depends(auth.current_user)):
    """Cópias de segurança de um arquivo.

    Args:
        sid (str): Identificador da skill.
        path (str): Arquivo, a partir da raiz da skill.
        user (dict): Usuário conectado.

    Returns:
        list: Nome, tamanho e data de cada cópia.
    """
    bdir = config.BACKUPS / sid / Path(path).parent
    name = Path(path).name
    files = sorted(bdir.glob(f"{name}.*.bak"), reverse=True) if bdir.exists() else []
    return [dict(file=f.name, bytes=f.stat().st_size, when=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(f.stat().st_mtime))) for f in files[:50]]


@router.get("/{sid}/backups/read")
def read_backup(sid: str, path: str, file: str, user=Depends(auth.current_user)):
    """Conteúdo de uma cópia de segurança.

    Args:
        sid (str): Identificador da skill.
        path (str): Arquivo, a partir da raiz da skill.
        file (str): Nome da cópia.
        user (dict): Usuário conectado.

    Returns:
        dict: O texto.
    """
    f = config.BACKUPS / sid / Path(path).parent / file
    if not config.inside(f, config.BACKUPS) or not f.exists():
        raise HTTPException(404)
    return dict(content=f.read_text(encoding="utf8", errors="replace"))


@router.post("/{sid}/mkdir")
def mkdir(sid: str, body: dict = Body(...), user=Depends(auth.editor)):
    """Cria uma pasta na skill.

    Args:
        sid (str): Identificador da skill.
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Confirmação.
    """
    p = _safe(find_skill(sid), body.get("path", ""))
    p.mkdir(parents=True, exist_ok=True)
    audit.log(user["username"], "skill.pasta.criar", f"{sid}/{body.get('path')}")
    return dict(ok=True)


@router.delete("/{sid}/file")
def delete_file(sid: str, path: str, user=Depends(auth.admin_only)):
    """Exclui um arquivo da skill; o SKILL.md principal não pode ser excluído.

    Args:
        sid (str): Identificador da skill.
        path (str): Arquivo, a partir da raiz da skill.
        user (dict): Usuário conectado.

    Returns:
        dict: Confirmação.
    """
    sk = find_skill(sid)
    p = _safe(sk, path)
    if not p.is_file() or p.name == "SKILL.md" and p.parent == sk:
        raise HTTPException(400, "Não pode excluir")
    bdir = config.BACKUPS / sid / "_excluidos"
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(p), bdir / f"{p.name}.{time.strftime('%Y%m%d-%H%M%S')}.bak")  # vai para backups (recuperável)
    audit.log(user["username"], "skill.arquivo.excluir", f"{sid}/{path}")
    return dict(ok=True)


@router.get("/{sid}/search")
def search(sid: str, q: str = Query(..., min_length=2), user=Depends(auth.current_user)):
    """Procura um texto nos arquivos da skill.

    Args:
        sid (str): Identificador da skill.
        q (str): Texto procurado.
        user (dict): Usuário conectado.

    Returns:
        list: Arquivo, linha e trecho de cada resultado.
    """
    sk = find_skill(sid)
    ql = q.lower()
    hits = []
    for f in sk.rglob("*"):
        if len(hits) >= 150:
            break
        if not f.is_file() or f.suffix.lower() not in TEXT_EXT or f.stat().st_size > MAX_TEXT:
            continue
        rel = f.relative_to(sk)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]):
            continue
        try:
            for i, line in enumerate(f.read_text(encoding="utf8", errors="ignore").splitlines(), 1):
                if ql in line.lower():
                    hits.append(dict(path=str(rel), line=i, text=line.strip()[:220]))
                    if len(hits) >= 150:
                        break
        except Exception:
            continue
    return hits


@router.get("/{sid}/outline")
def outline(sid: str, user=Depends(auth.current_user)):
    """Seções (## …) do SKILL.md com tamanho: ajuda a achar regras e a ver onde o arquivo cresceu.

    Args:
        sid (str): Identificador da skill.
        user (dict): Usuário conectado.

    Returns:
        dict: Total de linhas e tamanho de cada seção.
    """
    text = (find_skill(sid) / "SKILL.md").read_text(encoding="utf8", errors="ignore")
    lines = text.splitlines()
    out, cur = [], None
    for i, line in enumerate(lines, 1):
        if line.startswith("## "):
            if cur:
                cur["end"] = i - 1
                out.append(cur)
            cur = dict(title=line[3:].strip(), start=i, end=len(lines))
    if cur:
        out.append(cur)
    for s in out:
        s["lines"] = s["end"] - s["start"] + 1
    return dict(total_lines=len(lines), sections=out)
