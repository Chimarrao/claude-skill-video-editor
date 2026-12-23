"""Git da skill: status, histórico, diff, tamanho do repositório. Commit/push passam pelas TAREFAS (jobs) com confirmação no painel."""

import os
import subprocess

from fastapi import APIRouter, Depends, HTTPException

from . import auth, config

router = APIRouter(prefix="/api/git", tags=["git"])


def git(*args, timeout=40) -> str:
    """Roda um comando git na pasta da skill e devolve a saída.

    Args:
        *args (str): Argumentos do git.
        timeout (float): Limite de espera, em segundos.

    Returns:
        str: O que o comando mostrou.
    """
    r = subprocess.run(["git", *args], cwd=str(config.SKILL_ROOT), capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0 and not args[0] in ("rev-list", "diff"):
        raise HTTPException(500, (r.stderr or r.stdout).strip()[:400])
    return r.stdout


@router.get("/status")
def status(user=Depends(auth.current_user)):
    """Branch, arquivos alterados e tamanho do repositório.

    Returns:
        dict: Branch, arquivos e situação em relação ao servidor.
    """
    porcelain = git("status", "--porcelain=v1", "-b").splitlines()
    branch = porcelain[0][3:] if porcelain else ""
    files = [dict(code=l[:2], path=l[3:]) for l in porcelain[1:]]
    ahead = behind = 0
    try:
        a = git("rev-list", "--left-right", "--count", "HEAD...@{u}").split()
        ahead, behind = int(a[0]), int(a[1])
    except Exception:
        pass
    last = git("log", "-1", "--format=%h|%s|%an|%ad", "--date=format:%Y-%m-%d %H:%M").strip().split("|")
    remote = git("remote", "get-url", "origin").strip() if "origin" in git("remote") else ""
    return dict(branch=branch, files=files, clean=not files, ahead=ahead, behind=behind, last=dict(hash=last[0], subject=last[1], author=last[2], date=last[3]) if len(last) == 4 else None, remote=remote)


@router.get("/log")
def log(n: int = 60, user=Depends(auth.current_user)):
    """Últimos commits.

    Args:
        n (int): Quantidade.
        user (dict): Usuário conectado.

    Returns:
        list: Dados de cada commit.
    """
    out = []
    for line in git("log", f"-{min(n, 300)}", "--format=%h\x1f%s\x1f%an\x1f%ad\x1f%b\x1e", "--date=format:%Y-%m-%d %H:%M", "--shortstat").split("\x1e"):
        line = line.strip("\n")
        if not line.strip():
            continue
        head, _, rest = line.partition("\n")
        parts = head.split("\x1f")
        if len(parts) < 4:
            continue
        out.append(dict(hash=parts[0], subject=parts[1], author=parts[2], date=parts[3], stat=(rest.strip().splitlines() or [""])[-1].strip()))
    return out


@router.get("/commit/{h}")
def commit(h: str, user=Depends(auth.current_user)):
    """Resumo de um commit.

    Args:
        h (str): Código do commit.
        user (dict): Usuário conectado.

    Returns:
        dict: Resumo e alterações.
    """
    if not h.replace("~", "").isalnum():
        raise HTTPException(400)
    return dict(stat=git("show", "--stat", "--format=%h %s%n%an · %ad%n%n%b", "--date=format:%Y-%m-%d %H:%M", h)[:20000])


@router.get("/diff")
def diff(path: str = "", user=Depends(auth.current_user)):
    """Alterações ainda não gravadas, de um arquivo ou de todos.

    Args:
        path (str): Arquivo; vazio mostra todos.
        user (dict): Usuário conectado.

    Returns:
        dict: O texto das alterações.
    """
    args = ["diff", "--stat"] if not path else ["diff", "--", path]
    return dict(text=git(*args)[:60000])


@router.get("/size")
def size(user=Depends(auth.current_user)):
    """Tamanho do repositório (limite do GitHub: 100 MB por arquivo; ~1 GB recomendado no total) e os maiores arquivos versionados.

    Returns:
        dict: Tamanhos e maiores arquivos.
    """
    gitdir = config.SKILL_ROOT / ".git"
    total = 0
    for d, _, fs in os.walk(gitdir):
        for f in fs:
            try:
                total += os.path.getsize(os.path.join(d, f))
            except OSError:
                pass
    files = []
    for p in git("ls-files").splitlines():
        fp = config.SKILL_ROOT / p
        if fp.is_file():
            files.append((fp.stat().st_size, p))
    files.sort(reverse=True)
    return dict(git_bytes=total, tracked=len(files), tracked_bytes=sum(s for s, _ in files), biggest=[dict(bytes=s, path=p) for s, p in files[:25]], limit_file=100 * 1024 * 1024)
