"""Situação do git da skill: branch, último commit e o que ainda não foi enviado. O painel não commita."""

import subprocess
from pathlib import Path

from fastapi import APIRouter, Depends

from . import auth, config

router = APIRouter(prefix="/api/git", tags=["git"])


def _git(root, *args):
    """Roda um comando de git e devolve a saída, ou vazio se ele falhar.

    Args:
        root (Path): Repositório.
        *args (str): Argumentos, sem o próprio git.

    Returns:
        str: A saída padrão.
    """
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else ""


def _commits(text):
    """Lê linhas hash e assunto.

    Args:
        text (str): Saída de git log.

    Returns:
        list: Cada item tem hash e subject.
    """
    commits = []
    for line in text.splitlines():
        short, separator, subject = line.partition("\t")
        if separator and short:
            commits.append({"hash": short, "subject": subject})
    return commits


def repository_state(root):
    """Branch, último commit, commits ainda não enviados e se há algo sem commit.

    Args:
        root (Path): Raiz da skill.

    Returns:
        dict: O resumo. A URL do remoto não entra, para não expor usuário ou token.
    """
    root = Path(root)
    if not (root / ".git").exists():
        return {"repo": False, "branch": "", "last": None, "ahead": 0, "commits": [], "dirty": False}
    branch = _git(root, "branch", "--show-current").strip()
    last_line = _git(root, "log", "-1", "--format=%h%x09%s").strip()
    last = _commits(last_line)[:1]
    upstream = f"origin/{branch}" if branch else ""
    has_upstream = bool(branch) and subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet", upstream], capture_output=True).returncode == 0
    pending = _git(root, "log", "--format=%h%x09%s", f"{upstream}..HEAD" if has_upstream else "HEAD") if branch else ""
    commits = _commits(pending)
    return {
        "repo": True, "branch": branch, "last": last[0] if last else None, "ahead": len(commits), "commits": commits[:30],
        "dirty": bool(_git(root, "status", "--porcelain").strip()),
    }


@router.get("/status")
def status(user=Depends(auth.current_user)):
    """Situação do repositório da skill.

    Returns:
        dict: Branch, último commit e o que falta enviar.
    """
    return repository_state(config.SKILL_ROOT)
