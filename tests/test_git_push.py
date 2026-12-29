"""O push do painel só envia o branch, e só num repositório criado para o teste."""

import re
import shutil
import subprocess

from helpers import ROOT

SCRIPT = ROOT / "scripts" / "git_push.sh"


def git(repo, *args):
    """Roda git num repositório de teste, com autor fixo.

    Args:
        repo (Path): O repositório.
        *args (str): Argumentos.

    Returns:
        subprocess.CompletedProcess: O resultado.
    """
    return subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@test", "-c", "user.name=t", *args], capture_output=True, text=True)


def commit(repo, name, text):
    """Cria um commit com um arquivo.

    Args:
        repo (Path): O repositório.
        name (str): Nome do arquivo.
        text (str): Conteúdo.
    """
    (repo / name).write_text(text, encoding="utf8")
    assert git(repo, "add", name).returncode == 0
    assert git(repo, "commit", "-q", "-m", name).returncode == 0


def place(repo):
    """Copia o script para o repositório de teste, onde ele sobe um nível.

    Args:
        repo (Path): O repositório.
    """
    (repo / "scripts").mkdir()
    shutil.copy(SCRIPT, repo / "scripts" / "git_push.sh")


def test_script_only_pushes():
    """O texto do script não adiciona, não commita, não baixa e não força."""
    code = "\n".join(line for line in SCRIPT.read_text(encoding="utf8").splitlines() if not line.strip().startswith("#"))
    assert "GIT_TERMINAL_PROMPT=0" in code
    assert not re.search(r"^\s*git (add|commit|pull|merge|rebase|checkout)\b", code, re.M)
    assert "--force" not in code


def test_push_to_a_bare_repository(tmp_path):
    """O envio chega num repositório vazio criado aqui, e a mensagem sai em português."""
    repo, bare = tmp_path / "repo", tmp_path / "bare.git"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    commit(repo, "a.txt", "a\n")
    assert git(repo, "remote", "add", "origin", str(bare)).returncode == 0
    place(repo)
    result = subprocess.run(["bash", str(repo / "scripts" / "git_push.sh")], capture_output=True, text=True)
    assert result.returncode == 0 and "Enviado" in result.stdout
    assert subprocess.run(["git", "--git-dir", str(bare), "rev-parse", "--verify", "HEAD"], capture_output=True).returncode == 0


def test_rejected_push_explains_in_portuguese(tmp_path):
    """Quando o remoto tem commits novos, o script diz para fazer pull e não completa o envio."""
    origin, first, second = tmp_path / "bare.git", tmp_path / "first", tmp_path / "second"
    subprocess.run(["git", "init", "--bare", "-q", str(origin)], check=True)
    subprocess.run(["git", "init", "-q", str(first)], check=True)
    commit(first, "a.txt", "a\n")
    assert git(first, "remote", "add", "origin", str(origin)).returncode == 0
    place(first)
    assert subprocess.run(["bash", str(first / "scripts" / "git_push.sh")], capture_output=True, text=True).returncode == 0
    subprocess.run(["git", "clone", "-q", str(origin), str(second)], check=True)
    commit(second, "b.txt", "b\n")
    assert git(second, "push").returncode == 0
    commit(first, "c.txt", "c\n")
    result = subprocess.run(["bash", str(first / "scripts" / "git_push.sh")], capture_output=True, text=True)
    assert result.returncode != 0 and "git pull" in result.stdout
