"""Tarefas em segundo plano (coleta de imagens, curadoria, sync do banco, backups, testes…) com log ao vivo. Só PRESETS conhecidos rodam: nada de comando livre."""

import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException

from . import audit, auth, config

router = APIRouter(prefix="/api/jobs", tags=["jobs"])
# Python que roda os outros scripts
PY = sys.executable
S = config.SKILL_ROOT
JOBS: dict = {}
PROCS: dict = {}
_lock = threading.Lock()
# Textos dos campos de vídeo
VIDEO_NAMES = "Nomes dos vídeos, separados por vírgula"
# O mesmo, para as tarefas que aceitam a biblioteca toda
ALL_VIDEOS = "Nomes dos vídeos, separados por vírgula; vazio = todos"


def _tests() -> list:
    """Nomes dos testes disponíveis.

    Returns:
        list: Nomes dos arquivos.
    """
    return sorted(p.name for p in (S / "scripts" / "tests").glob("test_*.py"))


def presets() -> dict:
    """Catálogo de tarefas: nome → título, descrição, parâmetros e o que é perigoso (exige confirmação no painel).

    Returns:
        dict: Dados de cada tarefa, por nome.
    """
    return {
        "harvest": dict(title="Colher imagens (Wikipédia/Commons)", desc="Baixa imagens dos assuntos de subjects.py que ainda não foram colhidos (ou só os informados).", params=[dict(name="only", label="Assuntos (slugs separados por vírgula; vazio = todos os pendentes)", required=False)]),
        "steam_art": dict(title="Arte oficial de jogos (Steam)", desc="Baixa capa, hero e banner pela CDN da Steam. Formato: slug:appid slug:appid", params=[dict(name="items", label="slug:appid …", required=True)]),
        "curate": dict(title="Curadoria automática (marca imagens ruins)", desc="Marca como low: lisas, transparentes, banners, pequenas e quase-duplicatas.", params=[]),
        "similar_images": dict(title="Procurar imagens similares", desc="Agrupa imagens parecidas (outro tamanho, compressão ou corte). Não apaga nada.", params=[]),
        "sync_library": dict(title="Sincronizar library → banco privado", desc="Importa para o assets.db as imagens novas da images/private/originals/ (arquivos em images/private/bank).", params=[]),
        "externalize": dict(title="Externalizar banco (base64 → arquivos)", desc="Converte um banco antigo (imagens em base64) para arquivos. Uso raro.", params=[]),
        "build_public": dict(title="Gerar banco público", desc="Regenera assets.publico.db e images/public (só logos livres, reduzidas).", params=[]),
        "backup_check": dict(title="Conferir o backup (Backblaze)", desc="Mostra o que falta enviar e apagar, e quanto espaço está em uso. Não altera nada.", params=[]),
        "backup_sync": dict(title="Sincronizar com o Backblaze", desc="Envia as imagens novas e apaga de lá as que foram apagadas aqui, sem passar do limite de espaço.", params=[]),
        "backup_schedule": dict(title="Ligar o backup diário", desc="Agenda a sincronização com o Backblaze para todo dia às 13h10 e já roda uma vez para testar.", params=[]),
        "backup_unschedule": dict(title="Desligar o backup diário", desc="A sincronização com o Backblaze passa a ser só pelo botão.", params=[]),
        "drive_test": dict(title="Testar o Telegram Drive", desc="Confere a chave e a pasta, só com leituras. Não envia nada.", params=[]),
        "videos_upload": dict(title="Enviar vídeos ao Telegram", desc="Envia em lote os vídeos de stock que faltam. O que falhar é tentado de novo.", params=[dict(name="names", label=ALL_VIDEOS, required=False)]),
        "videos_import": dict(title="Converter e incluir vídeos pendentes", desc="Converte para H.264 a lista de vídeos pesados já catalogados e inclui na biblioteca. Os originais ficam como estão.", params=[]),
        "videos_check": dict(title="Conferir vídeos no Telegram", desc="Pergunta ao Telegram quais vídeos estão mesmo lá.", params=[dict(name="names", label=ALL_VIDEOS, required=False)]),
        "videos_download": dict(title="Baixar vídeos do Telegram", desc="Traz de volta para o Mac.", params=[dict(name="names", label=VIDEO_NAMES, required=True)]),
        "videos_free": dict(title="Apagar vídeos do Mac", desc="Libera espaço. Só apaga os que têm a cópia do Telegram confirmada na hora.", params=[dict(name="names", label=VIDEO_NAMES, required=True)], danger=True),
        "git_push": dict(title="Enviar o código ao GitHub", desc="Faz git push do branch atual. Não commita, não baixa e não troca de branch.", params=[], danger=True),
        "test_all": dict(title="Rodar todos os testes", desc="Roda a suíte completa neste computador. A primeira vez demora mais, porque prepara o ambiente.", params=[]),
        "test": dict(title="Rodar um teste da skill", desc="Executa scripts/tests/<arquivo>. Alguns testes precisam rodar dentro de um projeto (animacao/).", params=[dict(name="file", label="Arquivo", required=True, options=_tests()), dict(name="cwd", label="Pasta de execução (opcional: caminho do projeto animacao/)", required=False)]),
    }


def _video_names(p: dict, required: bool) -> list:
    """Nomes de vídeos de uma tarefa.

    Args:
        p (dict): Parâmetros preenchidos; names é uma lista ou um texto separado por vírgulas.
        required (bool): Recusa a tarefa sem nenhum nome.

    Returns:
        list: Os nomes, só com letras, números e _.

    Raises:
        HTTPException: 400 se faltar nome ou se algum for inválido.
    """
    given = p.get("names") or []
    names = [name.strip() for name in (given.split(",") if isinstance(given, str) else map(str, given)) if name.strip()]
    if (required and not names) or not all(re.fullmatch(r"[a-z0-9_]+", name) for name in names):
        raise HTTPException(400, "Nomes de vídeo inválidos")
    return names


def _cmd(preset: str, p: dict):
    """Comando e pasta de uma tarefa predefinida.

    Args:
        preset (str): Nome da tarefa.
        p (dict): Parâmetros preenchidos.

    Returns:
        tuple: O comando e a pasta onde ele roda.
    """
    if preset == "harvest":
        a = [PY, str(S / "scripts/images/harvest_images.py")]
        if p.get("only"):
            a += ["--only", str(p["only"]).replace(" ", "")]
        return a, S
    if preset == "steam_art":
        items = [x for x in str(p.get("items", "")).split() if ":" in x]
        if not items:
            raise HTTPException(400, "Informe slug:appid")
        return [PY, str(S / "scripts/images/steam_art.py")] + items, S
    if preset == "curate":
        return [PY, str(S / "scripts/images/curate_images.py")], S
    if preset == "similar_images":
        return [PY, str(S / "scripts/images/similar_images.py")], S
    if preset == "sync_library":
        return [PY, str(S / "scripts/assets_db.py"), "sync", str(config.LIB)], S
    if preset == "externalize":
        return [PY, str(S / "scripts/assets_db.py"), "externalize"], S
    if preset == "build_public":
        return [PY, str(S / "scripts/build_public_db.py")], S
    if preset in ("backup_check", "backup_sync"):
        return [PY, str(S / "scripts/backup/backup_assets.py")] + (["--dry-run"] if preset == "backup_check" else []), S
    if preset in ("backup_schedule", "backup_unschedule"):
        return ["bash", str(S / "scripts/backup/install_schedule.sh")] + (["--remove"] if preset == "backup_unschedule" else []), S
    if preset == "test_all":
        return ["bash", str(S / "scripts/run_tests.sh")], S
    if preset == "drive_test":
        return [PY, str(S / "scripts/backup/sync_videos.py"), "test"], S
    if preset == "git_push":
        return ["bash", str(S / "scripts/git_push.sh")], S
    if preset.startswith("videos_"):
        if preset == "videos_import":
            return [PY, str(S / "scripts/assets_db.py"), "stock-import"], S
        return [PY, str(S / "scripts/backup/sync_videos.py"), preset.removeprefix("videos_"), *_video_names(p, preset in ("videos_download", "videos_free"))], S
    if preset == "test":
        f = str(p.get("file", ""))
        if f not in _tests():
            raise HTTPException(400, "Teste desconhecido")
        cwd = Path(p["cwd"]) if p.get("cwd") else S
        if not cwd.exists():
            raise HTTPException(400, "Pasta de execução não existe")
        return [PY, str(S / "scripts/tests" / f)], cwd
    raise HTTPException(404, "Preset desconhecido")


def _run(job: dict, cmd: list, cwd: Path):
    """Executa a tarefa e grava o log e o resultado.

    Args:
        job (dict): Dados da tarefa.
        cmd (list): Comando e argumentos.
        cwd (Path): Pasta onde o comando roda.
    """
    log = Path(job["log"])
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    with log.open("wb") as lf:
        try:
            proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=lf, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        except Exception as ex:
            lf.write(f"falha ao iniciar: {ex}\n".encode())
            job.update(status="error", ended=time.time(), code=-1)
            return
        PROCS[job["id"]] = proc
        job["pid"] = proc.pid
        code = proc.wait()
    job.update(status="done" if code == 0 else ("cancelled" if job.get("cancel") else "error"), ended=time.time(), code=code)
    PROCS.pop(job["id"], None)
    _persist(job)


def _persist(job: dict):
    """Grava o estado da tarefa em disco.

    Args:
        job (dict): Dados da tarefa.
    """
    (config.JOBS_DIR / f"{job['id']}.json").write_text(json.dumps({k: v for k, v in job.items() if k != "pid"}, ensure_ascii=False), encoding="utf8")


def start(preset: str, params: dict, user: str) -> dict:
    """Cria a tarefa e a põe para rodar em segundo plano.

    Args:
        preset (str): Nome da tarefa.
        params (dict): Parâmetros preenchidos.
        user (str): Quem pediu.

    Returns:
        dict: Dados da tarefa.
    """
    cmd, cwd = _cmd(preset, params)
    jid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    job = dict(id=jid, preset=preset, title=presets()[preset]["title"], params=params, user=user, status="running", started=time.time(), ended=None, code=None, log=str(config.JOBS_DIR / f"{jid}.log"), cmd=" ".join(map(str, cmd))[:300])
    with _lock:
        JOBS[jid] = job
    _persist(job)
    threading.Thread(target=_run, args=(job, cmd, cwd), daemon=True).start()
    audit.log(user, f"tarefa.{preset}", jid, json.dumps(params, ensure_ascii=False)[:300])
    return job


def _load_old():
    """Recarrega as tarefas antigas; as que rodavam ficam como interrompidas."""
    for f in sorted(config.JOBS_DIR.glob("*.json")):
        try:
            j = json.loads(f.read_text(encoding="utf8"))
        except Exception:
            continue
        if j["id"] not in JOBS:
            if j.get("status") == "running":
                j["status"] = "interrupted"
            JOBS[j["id"]] = j


_load_old()


@router.get("/presets")
def get_presets(user=Depends(auth.current_user)):
    """Tarefas disponíveis.

    Returns:
        dict: Dados de cada tarefa, por nome.
    """
    return presets()


@router.get("")
def list_jobs(user=Depends(auth.current_user)):
    """Últimas 100 tarefas.

    Returns:
        list: Tarefas, da mais nova para a mais antiga.
    """
    return sorted(JOBS.values(), key=lambda j: j["started"], reverse=True)[:100]


@router.post("/run")
def run(body: dict = Body(...), user=Depends(auth.editor)):
    """Inicia uma tarefa; as que apagam exigem administrador.

    Args:
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Dados da tarefa criada.
    """
    preset = body.get("preset")
    if preset in ("externalize", "videos_free", "git_push") and user["role"] != "admin":
        raise HTTPException(403, "Somente admin")
    if any(j["status"] == "running" and j["preset"] == preset for j in JOBS.values()):
        raise HTTPException(409, "Já existe uma tarefa deste tipo rodando")
    return start(preset, body.get("params") or {}, user["username"])


@router.get("/{jid}")
def get_job(jid: str, offset: int = 0, user=Depends(auth.current_user)):
    """Estado e log da tarefa, a partir de `offset`.

    Args:
        jid (str): Número da tarefa.
        offset (int): Bytes do log já lidos.
        user (dict): Usuário conectado.

    Returns:
        dict: Tarefa, texto novo e posição atual.
    """
    j = JOBS.get(jid)
    if not j:
        raise HTTPException(404)
    log = Path(j["log"])
    text, size = "", 0
    if log.exists():
        size = log.stat().st_size
        with log.open("rb") as f:
            f.seek(offset)
            text = f.read(200_000).decode("utf8", errors="replace")
    return dict(job=j, text=text, offset=offset + len(text.encode()), size=size)


@router.post("/{jid}/cancel")
def cancel(jid: str, user=Depends(auth.editor)):
    """Interrompe uma tarefa.

    Args:
        jid (str): Número da tarefa.
        user (dict): Usuário conectado.

    Returns:
        dict: Confirmação.
    """
    j, p = JOBS.get(jid), PROCS.get(jid)
    if not j or not p:
        raise HTTPException(404, "Tarefa não está rodando")
    j["cancel"] = True
    try:
        os.killpg(os.getpgid(p.pid), signal.SIGTERM)
    except Exception:
        p.terminate()
    audit.log(user["username"], "tarefa.cancelar", jid)
    return dict(ok=True)


@router.delete("/{jid}")
def delete_job(jid: str, user=Depends(auth.editor)):
    """Apaga uma tarefa terminada.

    Args:
        jid (str): Número da tarefa.
        user (dict): Usuário conectado.

    Returns:
        dict: Confirmação.
    """
    j = JOBS.get(jid)
    if not j or j["status"] == "running":
        raise HTTPException(400, "Não existe ou está rodando")
    JOBS.pop(jid)
    for ext in ("json", "log"):
        (config.JOBS_DIR / f"{jid}.{ext}").unlink(missing_ok=True)
    return dict(ok=True)
