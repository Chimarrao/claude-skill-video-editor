"""Alteração segura de um rascunho do CapCut que o usuário já editou.

Três garantias: uma cópia dos arquivos antes de gravar, a conferência de que só mudou o que foi pedido, e a volta ao que era se algo der errado.
"""

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from draft_format import compact_json

# Arquivos da linha do tempo que o CapCut mantém iguais, na raiz e em Timelines/<id>
TIMELINE_COPIES = ("draft_info.json", "draft_info.json.bak", "template-2.tmp")
# Guarda, junto da cópia, como o rascunho ficou depois da troca: é o que permite saber se o usuário editou de lá para cá
AFTER_FILE = "depois.sha1"
# Começo do nome de uma cópia já usada para desfazer
UNDONE = "desfeita_"
# Gravação mais recente que isso, em segundos, indica que o CapCut ainda pode estar com o projeto aberto
QUIET_SECONDS = 60


class EditError(Exception):
    """A alteração não pode ser feita com segurança; nada foi gravado."""


class DraftEditor:
    """Um rascunho aberto para uma alteração pontual."""

    def __init__(self, draft_dir, backup_dir):
        """Lê a linha do tempo atual.

        Args:
            draft_dir (Path): Pasta do rascunho.
            backup_dir (Path): Onde guardar as cópias de segurança.
        """
        self.draft_dir, self.backup_dir = Path(draft_dir), Path(backup_dir)
        self.main = self.draft_dir / "draft_info.json"
        if not self.main.exists():
            raise EditError(f"não é uma pasta de rascunho do CapCut: {self.draft_dir}")
        self.stamp = self.main.stat().st_mtime_ns
        self.original_text = self.main.read_text(encoding="utf8")
        self.draft = json.loads(self.original_text)
        self.files = [path for path in (*(self.draft_dir / name for name in TIMELINE_COPIES), *(self.draft_dir / "Timelines" / self.draft["id"] / name for name in TIMELINE_COPIES)) if path.exists()]

    def check_closed(self, now=None):
        """Recusa se o CapCut está aberto ou acabou de gravar: ele regravaria o arquivo por cima.

        Args:
            now (Optional[float]): Hora atual, em segundos; None usa a do sistema.
        """
        if subprocess.run(["pgrep", "-x", "CapCut"], capture_output=True).returncode == 0:
            raise EditError("o CapCut está aberto: feche antes de trocar")
        age = (now or time.time()) - self.stamp / 1e9
        if age < QUIET_SECONDS:
            raise EditError(f"o rascunho foi gravado há {age:.0f}s: feche o CapCut e tente em um minuto")

    def changes(self):
        """O que mudou em relação ao arquivo lido.

        Returns:
            dict: Segmentos alterados (id: campos), segmentos que entraram ou saíram, materiais novos, materiais alterados e outros campos.
        """
        before = json.loads(self.original_text)
        old = {segment["id"]: segment for track in before["tracks"] for segment in track["segments"]}
        new = {segment["id"]: segment for track in self.draft["tracks"] for segment in track["segments"]}
        fields = {identifier: sorted(key for key in {*old[identifier], *new[identifier]} if old[identifier].get(key) != new[identifier].get(key)) for identifier in old.keys() & new.keys()}
        materials_before = {item["id"]: item for items in before["materials"].values() if isinstance(items, list) for item in items if isinstance(item, dict) and "id" in item}
        materials_after = {item["id"]: item for items in self.draft["materials"].values() if isinstance(items, list) for item in items if isinstance(item, dict) and "id" in item}
        shell = [[{key: value for key, value in track.items() if key != "segments"} for track in draft["tracks"]] for draft in (before, self.draft)]
        order = [[[segment["id"] for segment in track["segments"]] for track in draft["tracks"]] for draft in (before, self.draft)]
        rest = [{key: value for key, value in draft.items() if key not in ("tracks", "materials")} for draft in (before, self.draft)]
        return {
            "segments": {identifier: names for identifier, names in fields.items() if names},
            "moved": sorted(old.keys() ^ new.keys()) or order[0] != order[1],
            "new_materials": sorted(materials_after.keys() - materials_before.keys()),
            "changed_materials": sorted(key for key in materials_before if materials_before[key] != materials_after.get(key)),
            "other": shell[0] != shell[1] or rest[0] != rest[1],
        }

    def verify(self, allowed, materials=()):
        """Confere que só o combinado mudou.

        Args:
            allowed (dict): Campos que podem mudar, por id de segmento.
            materials (tuple): Materiais que já existiam e podem mudar.
        """
        changes = self.changes()
        unexpected = [f"segmento {identifier}: {', '.join(extra)}" for identifier, names in changes["segments"].items() if (extra := sorted(set(names) - set(allowed.get(identifier, ()))))]
        unexpected += [f"material {identifier}" for identifier in changes["changed_materials"] if identifier not in materials]
        unexpected += ["segmentos incluídos, tirados ou fora de ordem"] if changes["moved"] else []
        unexpected += ["trilhas ou opções do projeto"] if changes["other"] else []
        if unexpected:
            raise EditError("mudaria mais do que foi pedido: " + "; ".join(unexpected[:4]))

    def save(self):
        """Guarda uma cópia e grava em todos os arquivos da linha do tempo.

        Returns:
            Path: A pasta da cópia de segurança.
        """
        if self.main.stat().st_mtime_ns != self.stamp:
            raise EditError("o rascunho mudou enquanto a troca era preparada; nada foi gravado")
        saved = self.backup_dir / time.strftime("%Y%m%d_%H%M%S")
        while saved.exists():
            saved = saved.with_name(saved.name + "b")
        for path in self.files:
            target = saved / path.relative_to(self.draft_dir)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
        text = compact_json(self.draft)
        try:
            for path in self.files:
                partial = path.with_name(path.name + ".part")
                partial.write_text(text, encoding="utf8")
                os.replace(partial, path)
        except OSError as error:
            restore(self.draft_dir, saved)
            raise EditError(f"não deu para gravar, o rascunho voltou ao que era: {error}") from error
        (saved / AFTER_FILE).write_text(hashlib.sha1(text.encode()).hexdigest(), encoding="utf8")
        return saved


def restore(draft_dir, saved):
    """Devolve ao rascunho os arquivos de uma cópia de segurança.

    Args:
        draft_dir (Path): Pasta do rascunho.
        saved (Path): Pasta da cópia.
    """
    for path in saved.rglob("*"):
        if path.is_file() and path.name != AFTER_FILE:
            shutil.copy2(path, Path(draft_dir) / path.relative_to(saved))


def undo(draft_dir, backup_dir):
    """Desfaz a última troca. Recusa se o rascunho foi editado depois dela, porque a volta apagaria essa edição.

    Args:
        draft_dir (Path): Pasta do rascunho.
        backup_dir (Path): Onde ficam as cópias.

    Returns:
        str: Data e hora da troca desfeita.
    """
    saved = last_backup(backup_dir)
    if saved is None:
        raise EditError("não há troca para desfazer")
    current = hashlib.sha1((Path(draft_dir) / TIMELINE_COPIES[0]).read_bytes()).hexdigest()
    if (saved / AFTER_FILE).read_text(encoding="utf8") != current:
        raise EditError(f"o rascunho foi editado depois da troca; desfazer apagaria essa edição. A cópia está em {saved}")
    restore(draft_dir, saved)
    saved.rename(saved.with_name(UNDONE + saved.name))
    return saved.name


def last_backup(backup_dir):
    """Cópia de segurança mais recente.

    Args:
        backup_dir (Path): Onde elas ficam.

    Returns:
        Optional[Path]: A pasta, ou None.
    """
    folders = sorted(path for path in Path(backup_dir).glob("*") if path.is_dir() and not path.name.startswith(UNDONE)) if Path(backup_dir).is_dir() else []
    return folders[-1] if folders else None
