"""Arquivos de um projeto do CapCut em disco: pasta, capa, linhas do tempo e a lista geral de projetos."""

import json
import os
import shutil
import subprocess
import tempfile
import time
from copy import deepcopy
from pathlib import Path

from draft_format import compact_json, new_id, now_us

# Rascunho vazio usado como modelo
TEMPLATE = Path(__file__).resolve().parent / "template_draft"
# Pasta dos rascunhos do CapCut
DRAFTS = Path(os.environ.get("CAPCUT_DRAFTS_DIR") or Path.home() / "Movies/CapCut/User Data/Projects/com.lveditor.draft")
# Caminho real no Mac, quando o script roda numa máquina virtual com a pasta montada
MAC_DRAFTS = os.environ.get("CAPCUT_DRAFT_ROOT_STR") or str(DRAFTS)
# O CapCut guarda cópias da linha do tempo; todas precisam ser iguais
TIMELINE_COPIES = ("draft_info.json", "draft_info.json.bak", "template-2.tmp")
# Nome da linha do tempo mostrado no CapCut
TIMELINE_NAME = "Linha do tempo 01"
# Filtro do ffmpeg que reduz e recorta a capa
COVER_FILTER = "scale=640:360:force_original_aspect_ratio=increase,crop=640:360"


def timestamp():
    """Data e hora para nome de arquivo.

    Returns:
        str: A data e a hora.
    """
    return time.strftime("%Y%m%d_%H%M%S")


def prepare_folder(name, backup=True):
    """Cria a pasta do projeto a partir do modelo. Um projeto anterior vira cópia de segurança, a não ser com CAPCUT_RESUME=1.

    Args:
        name (str): Nome do projeto.
        backup (bool): Guarda uma cópia antes.

    Returns:
        Path: A pasta.
    """
    project = DRAFTS / name
    if project.exists() and os.environ.get("CAPCUT_RESUME") != "1":
        if backup:
            saved = DRAFTS / f".backup_{name}_{timestamp()}"
            shutil.move(str(project), str(saved))
            print(f"[capcut] backup do draft anterior: {saved}")
        else:
            shutil.rmtree(project)
    if not (project / "draft_info.json").exists():
        shutil.copytree(TEMPLATE, project, dirs_exist_ok=True)
    (project / "media").mkdir(exist_ok=True)
    return project


def write_cover(spec, output):
    """Capa do projeto: a imagem pedida, um quadro do primeiro clipe, do overlay, ou preto.

    Args:
        spec (dict): Receita da montagem.
        output (Path): Onde gravar.
    """
    clips = spec.get("clips")
    with tempfile.TemporaryDirectory() as folder:
        picture = spec.get("cover_frame")
        if not picture:
            picture = str(Path(folder) / "cover.png")
            source, second = (clips[0]["file"], clips[0]["in"] + 1) if clips else (spec.get("overlay"), 1)
            if source:
                subprocess.run(["ffmpeg", "-y", "-ss", str(second), "-i", source, "-frames:v", "1", picture], capture_output=True)
        subprocess.run(["ffmpeg", "-y", "-i", picture, "-vf", COVER_FILTER, "-frames:v", "1", str(output)], capture_output=True)
    if not output.exists():
        subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=black:s=640x360:d=0.1", "-frames:v", "1", str(output)], capture_output=True)


def write_timelines(project, old_id, draft):
    """Grava a linha do tempo em Timelines/<id>, que é de onde o CapCut lê, e o índice dela.

    Args:
        project (Path): Pasta do rascunho.
        old_id (str): Identificador do modelo.
        draft (dict): JSON do rascunho.
    """
    root = project / "Timelines"
    target = root / draft["id"]
    folders = [folder for folder in root.iterdir() if folder.is_dir()]
    current = root / old_id if (root / old_id).exists() else next(iter(folders), None)
    if current:
        current.rename(target)
    else:
        target.mkdir(parents=True)
    for name in TIMELINE_COPIES:
        (target / name).write_text(compact_json(draft), encoding="utf8")
    shutil.copy2(project / "draft_cover.jpg", target / "draft_cover.jpg")

    index_file, moment = root / "project.json", draft["create_time"]
    index = json.loads(index_file.read_text(encoding="utf8")) if index_file.exists() else {}
    timeline = {"create_time": moment, "id": draft["id"], "is_marked_delete": False, "name": TIMELINE_NAME, "update_time": moment}
    index.update(create_time=moment, id=new_id(), main_timeline_id=draft["id"], timelines=[timeline], update_time=moment, version=index.get("version", 0))
    index.setdefault("config", {"color_space": -1, "mixed_track_mode_on": False, "render_index_track_mode_on": False, "use_float_render": False})
    index_file.write_text(compact_json(index), encoding="utf8")
    (root / "project.json.bak").write_text(compact_json(index), encoding="utf8")
    layout = {"dockItems": [{"dockIndex": 0, "ratio": 1, "timelineIds": [draft["id"]], "timelineNames": [TIMELINE_NAME]}]}
    (project / "timeline_layout.json").write_text(compact_json(layout), encoding="utf8")


def register(project, draft):
    """Inclui o projeto na lista que o CapCut mostra, no lugar de outro de mesmo nome. A lista anterior fica guardada.

    Args:
        project (Path): Pasta do rascunho.
        draft (dict): JSON do rascunho.
    """
    root_file = DRAFTS / "root_meta_info.json"
    # Numa pasta de saída que não é a do CapCut (para mover depois), a lista ainda não existe
    if not root_file.exists() and os.environ.get("CAPCUT_DRAFTS_DIR"):
        root_file.write_text(json.dumps({"all_draft_store": [], "draft_ids": []}))
    shutil.copy2(root_file, DRAFTS / f"root_meta_info.json.bak_{timestamp()}")
    root = json.loads(root_file.read_text(encoding="utf8"))
    name, folder = draft["name"], f"{MAC_DRAFTS}/{project.name}"
    others = [entry for entry in root.get("all_draft_store") or [] if entry.get("draft_name") != name and not str(entry.get("draft_fold_path", "")).rstrip("/").endswith(f"/{name}")]
    # A entrada nova copia os campos de uma existente
    entry = deepcopy(others[0]) if others else {}
    entry.update(
        draft_id=draft["id"], draft_name=name, draft_fold_path=folder, draft_root_path=MAC_DRAFTS, draft_json_file=f"{folder}/draft_info.json",
        draft_cover=f"{folder}/draft_cover.jpg", tm_draft_create=draft["create_time"], tm_draft_modified=draft["create_time"], tm_draft_removed=0,
        tm_duration=draft["duration"], draft_timeline_materials_size=sum(path.stat().st_size for path in (project / "media").rglob("*") if path.is_file()),
        draft_is_invisible=False, streaming_edit_draft_ready=True,
    )
    root["all_draft_store"] = [entry, *others]
    if isinstance(root.get("draft_ids"), list):
        root["draft_ids"] = [draft["id"]] + [identifier for identifier in root["draft_ids"] if identifier != draft["id"]]
    root_file.write_text(compact_json(root), encoding="utf8")


def save(project, model, name, duration, materials, tracks, meta, **fields):
    """Grava o rascunho completo e o registra no CapCut. A capa (draft_cover.jpg) já tem de existir. Devolve o JSON gravado.

    `fields` são campos do rascunho que mudam em relação ao modelo (ex.: fps).

    Args:
        project (Path): Pasta do rascunho.
        model (dict): JSON do rascunho-modelo.
        name (str): Nome.
        duration (int): Duração, em microssegundos.
        materials (dict): Materiais do rascunho, por tipo.
        tracks (list): Trilhas do rascunho.
        meta (dict): Lista de mídia do projeto.
        **fields (Any): Campos do rascunho que mudam.

    Returns:
        dict: O JSON gravado.
    """
    moment = now_us()
    draft = {**deepcopy(model), "id": new_id(), "name": name, "duration": duration, "create_time": moment, "update_time": moment, "materials": materials, "tracks": tracks, **fields}
    for file_name in (*TIMELINE_COPIES, "draft_content.json"):
        (project / file_name).write_text(compact_json(draft), encoding="utf8")
    write_timelines(project, model["id"], draft)
    meta.update(
        draft_id=draft["id"], draft_name=name, draft_fold_path=f"{MAC_DRAFTS}/{project.name}", draft_root_path=MAC_DRAFTS, draft_cover="draft_cover.jpg",
        tm_draft_create=moment, tm_draft_modified=moment, tm_draft_removed=0, tm_duration=duration,
    )
    (project / "draft_meta_info.json").write_text(compact_json(meta), encoding="utf8")
    register(project, draft)
    return draft
