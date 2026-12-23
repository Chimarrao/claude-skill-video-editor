"""Situação dos backups: imagens no Backblaze e vídeos no Telegram. As ações rodam como tarefas (jobs.py)."""

import json
import sys
from pathlib import Path

from fastapi import APIRouter, Depends

from . import auth, config
from asset_store import stock_videos
from common.settings import get_setting, read_env

router = APIRouter(prefix="/api/backups", tags=["backups"])
# Gravado por backup_assets.py no fim de cada execução
STATUS_FILE = config.DB_DIR / "backup_status.json"
# Criado por install_schedule.sh no macOS
SCHEDULE_FILE = Path.home() / "Library/LaunchAgents/com.skill.assets-backup.plist"


def last_backup():
    """Resultado da última execução do backup das imagens.

    Returns:
        Optional[dict]: Os dados, ou None se ele nunca rodou.
    """
    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return None


@router.get("")
def overview(user=Depends(auth.current_user)):
    """Situação dos dois serviços, sem perguntar nada a eles.

    Args:
        user (dict): Usuário conectado.

    Returns:
        dict: backblaze (última execução, agendamento, chave) e telegram (totais por situação, chave e pasta).
    """
    totals = {state: dict(count=0, bytes=0) for state in stock_videos.PLACES}
    for video in stock_videos.find_videos():
        totals[video["state"]]["count"] += 1
        totals[video["state"]]["bytes"] += video["bytes"]
    keys = read_env()
    return dict(
        backblaze=dict(last=last_backup(), scheduled=SCHEDULE_FILE.exists() if sys.platform == "darwin" else None, configured=bool(keys.get("B2_APPLICATION_KEY"))),
        telegram=dict(totals=totals, configured=bool(keys.get("TELEGRAM_DRIVE_KEY")), folder=get_setting("TELEGRAM_DRIVE_FOLDER", "claude-editor")),
    )
