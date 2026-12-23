"""Projetos de vídeo (pastas com animacao/plan.json): resumo do plano, gates, render e CapCut; abrir no Finder."""

import json
import subprocess
import sys
import time
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException

from . import audit, auth, config

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _roots() -> list:
    """Pastas de projetos configuradas que existem.

    Returns:
        list: As pastas.
    """
    return [Path(r).expanduser() for r in config.settings().get("projects_roots", []) if Path(r).expanduser().exists()]


def _find() -> list:
    """Todas as pastas animacao/ dos projetos.

    Returns:
        list: As pastas encontradas.
    """
    found = []
    for r in _roots():
        for pat in ("*/animacao", "*/*/animacao"):
            for a in r.glob(pat):
                if a.is_dir() and (a / "plan_data.py").exists() and ".claude" not in a.parts:
                    found.append(a)
    return sorted(set(found))


def _gate_status(a: Path) -> dict:
    """Resultado dos gates, lido dos logs.

    Args:
        a (Path): Pasta animacao/.

    Returns:
        dict: Situação de cada gate.
    """
    out = {}
    for name in ("gates_frames.log", "gates.log"):
        f = a / name
        if f.exists():
            t = f.read_text(encoding="utf8", errors="ignore")
            out[name] = dict(ok="TODOS OS GATES VERDES" in t, red="GATES VERMELHOS" in t, when=time.strftime("%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime)))
    return out


def summary(a: Path) -> dict:
    """Resumo de um projeto.

    Args:
        a (Path): Pasta animacao/.

    Returns:
        dict: Nome, duração, cobertura e situação.
    """
    proj = a.parent
    plan = {}
    if (a / "plan.json").exists():
        try:
            plan = json.loads((a / "plan.json").read_text(encoding="utf8"))
        except Exception:
            pass
    wins = plan.get("windows", {})
    broll_s = sum(w[1] - w[0] for w in wins.values() if w[2] == "broll")
    audio = [p for p in proj.glob("*.wav")]
    out_mov = a / "output" / "project.mov"
    spec = {}
    if (a / "capcut_spec.json").exists():
        try:
            spec = json.loads((a / "capcut_spec.json").read_text(encoding="utf8"))
        except Exception:
            pass
    return dict(
        name=proj.name,
        path=str(proj),
        animacao=str(a),
        kind=plan.get("video_kind") or "—",
        duration=plan.get("duration"),
        scenes=len(wins),
        broll_pct=round(100 * broll_s / plan["duration"], 1) if plan.get("duration") else None,
        events=len(plan.get("events", [])) if isinstance(plan.get("events"), list) else None,
        audio=[dict(name=p.name, mb=round(p.stat().st_size / 1e6, 1)) for p in audio],
        assets=len(list((proj / "Assets").glob("*"))) + len(list((proj / "assets").glob("*"))) if (proj / "Assets").exists() or (proj / "assets").exists() else 0,
        render_mb=round(out_mov.stat().st_size / 1e6) if out_mov.exists() else None,
        render_when=time.strftime("%Y-%m-%d %H:%M", time.localtime(out_mov.stat().st_mtime)) if out_mov.exists() else None,
        capcut=spec.get("name"),
        gates=_gate_status(a),
        has_transcription=(a / "transcription.json").exists(),
        modified=time.strftime("%Y-%m-%d %H:%M", time.localtime(max((p.stat().st_mtime for p in (a / "plan_data.py", a / "plan.json") if p.exists()), default=0))),
    )


@router.get("")
def list_projects(user=Depends(auth.current_user)):
    """Todos os projetos, do mais recente ao mais antigo.

    Returns:
        list: Resumo de cada projeto.
    """
    out = []
    for a in _find():
        try:
            out.append(summary(a))
        except Exception as ex:
            out.append(dict(name=a.parent.name, path=str(a.parent), error=str(ex)))
    return sorted(out, key=lambda p: p.get("modified") or "", reverse=True)


def _project(path: str) -> Path:
    """Pasta animacao/ de um projeto conhecido; 404 para qualquer outro caminho.

    Args:
        path (str): Caminho pedido.

    Returns:
        Path: A pasta animacao/.
    """
    a = Path(path)
    if a not in _find() and (a / "animacao") not in _find():
        raise HTTPException(404, "Projeto não encontrado nas pastas configuradas")
    return a if a.name == "animacao" else a / "animacao"


@router.get("/detail")
def detail(path: str, user=Depends(auth.current_user)):
    """Plano, logs e arquivos de um projeto.

    Args:
        path (str): Caminho do projeto.
        user (dict): Usuário conectado.

    Returns:
        dict: Resumo, plano, logs e janelas.
    """
    a = _project(path)
    plan_md = (a / "PLAN.md").read_text(encoding="utf8", errors="ignore")[:60000] if (a / "PLAN.md").exists() else ""
    logs = {}
    for n in ("gates.log", "gates_frames.log", "render.log"):
        if (a / n).exists():
            logs[n] = (a / n).read_text(encoding="utf8", errors="ignore")[-6000:]
    plan = json.loads((a / "plan.json").read_text(encoding="utf8")) if (a / "plan.json").exists() else {}
    wins = [dict(id=k, start=v[0], end=v[1], kind=v[2]) for k, v in sorted(plan.get("windows", {}).items(), key=lambda kv: kv[1][0])]
    return dict(summary=summary(a), plan_md=plan_md, logs=logs, windows=wins)


@router.get("/file")
def read(path: str, file: str, user=Depends(auth.current_user)):
    """Conteúdo de um arquivo do projeto.

    Args:
        path (str): Caminho do projeto.
        file (str): Arquivo, a partir da pasta dele.
        user (dict): Usuário conectado.

    Returns:
        dict: O texto.
    """
    a = _project(path)
    p = (a / file).resolve()
    if not config.inside(p, a) or not p.is_file() or p.stat().st_size > 1_500_000:
        raise HTTPException(404)
    return dict(content=p.read_text(encoding="utf8", errors="replace"))


@router.post("/open")
def open_in_finder(body: dict = Body(...), user=Depends(auth.editor)):
    """Abre a pasta do projeto no gerenciador de arquivos.

    Args:
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Confirmação.
    """
    a = _project(body.get("path", ""))
    target = a.parent if body.get("which") != "animacao" else a
    subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(target)])
    audit.log(user["username"], "projeto.abrir", str(target))
    return dict(ok=True)
