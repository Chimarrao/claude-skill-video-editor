"""Configuração do painel: caminhos da skill, banco, biblioteca e pastas de projetos. Tudo derivado da posição desta pasta (admin/ dentro da skill)."""

import json
import os
import sys
import threading
from pathlib import Path

PORT = int(os.environ.get("ADMIN_PORT", "9123"))
HOST = os.environ.get("ADMIN_HOST", "127.0.0.1")

ADMIN_ROOT = Path(__file__).resolve().parents[2]  # .../animacao-narracao/admin
SKILL_ROOT = ADMIN_ROOT.parent  # .../animacao-narracao
DATA = ADMIN_ROOT / "data"  # estado do painel (usuários, auditoria, jobs, miniaturas, backups): fora do git
THUMBS = DATA / "thumbs"
BACKUPS = DATA / "backups"
JOBS_DIR = DATA / "jobs"
for d in (DATA, THUMBS, BACKUPS, JOBS_DIR):
    d.mkdir(parents=True, exist_ok=True)

LIB = SKILL_ROOT / "images" / "private" / "originals"
DB_DIR = SKILL_ROOT / "database"
CATALOG = DB_DIR / "image_catalog.json"
ASSETS_DB = DB_DIR / "assets.db"
PUBLIC_DB = DB_DIR / "assets.publico.db"
IMG_DIR = SKILL_ROOT / "images" / "private" / "bank"  # arquivos referenciados pelo banco privado
PUBLIC_IMG = SKILL_ROOT / "images" / "public"
SUBJECTS_PY = SKILL_ROOT / "scripts" / "images" / "subjects.py"
FRONT_DIST = ADMIN_ROOT / "frontend" / "dist"

# o painel usa os mesmos módulos dos comandos da skill
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
# aberto pelo ícone, o aplicativo não recebe o PATH do terminal, e o ffmpeg não seria encontrado
TOOL_FOLDERS = ("/opt/homebrew/bin", "/usr/local/bin")
os.environ["PATH"] = os.pathsep.join([os.environ.get("PATH", ""), *TOOL_FOLDERS])

SETTINGS_FILE = DATA / "settings.json"
_lock = threading.Lock()
DEFAULTS = {
    # onde procurar skills (cada pasta contém subpastas com SKILL.md)
    "skills_roots": [str(SKILL_ROOT.parent), str(Path.home() / ".claude" / "skills")],
    # onde procurar projetos de vídeo (pastas com animacao/plan.json); varre 2 níveis
    "projects_roots": [str(SKILL_ROOT.parents[2])],
    "page_size": 60,
    "token_hours": 12,
}


def settings() -> dict:
    """Configurações salvas, completadas com os valores padrão."""
    with _lock:
        s = dict(DEFAULTS)
        if SETTINGS_FILE.exists():
            try:
                s.update(json.loads(SETTINGS_FILE.read_text(encoding="utf8")))
            except Exception:
                pass
        return s


def save_settings(new: dict) -> dict:
    """Junta as novas configurações às atuais, grava e devolve o resultado."""
    with _lock:
        cur = dict(DEFAULTS)
        if SETTINGS_FILE.exists():
            try:
                cur.update(json.loads(SETTINGS_FILE.read_text(encoding="utf8")))
            except Exception:
                pass
        for k in DEFAULTS:
            if k in new:
                cur[k] = new[k]
        SETTINGS_FILE.write_text(json.dumps(cur, ensure_ascii=False, indent=1), encoding="utf8")
        return cur


def inside(path: Path, root: Path) -> bool:
    """True se `path` (resolvido) está dentro de `root` — barreira contra '../' e links simbólicos para fora."""
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False
