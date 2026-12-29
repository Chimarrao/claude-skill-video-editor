"""API da biblioteca de imagens: listar/filtrar, detalhar, editar metadados, enviar, baixar por URL, excluir, ações em lote, duplicatas, similares e miniaturas."""

import contextlib
import contextvars
import importlib.util
import io
import json
import mimetypes
import os
import re
import shutil
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from PIL import Image

from . import audit, auth, catalog, config

router = APIRouter(prefix="/api/images", tags=["images"])
# Tipos de imagem
KINDS = ("logo", "tela", "foto", "obj")
# Qualidades possíveis: boa, a conferir e descartada
QUALITIES = ("ok", "check", "low")

_adb = None
_similar = None
# A exclusão em curso, para várias imagens virarem um único Desfazer
_batch = contextvars.ContextVar("image_deletion_batch", default=None)


def assets_db():
    """Carrega scripts/assets_db.py (compactação e gravação do banco privado) sem rodar o CLI.

    Returns:
        module: O módulo carregado.
    """
    global _adb
    if _adb is None:
        spec = importlib.util.spec_from_file_location("assets_db_skill", config.SKILL_ROOT / "scripts" / "assets_db.py")
        _adb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_adb)
    return _adb


def view(name: str, e: dict) -> dict:
    """Dados de uma imagem no formato da listagem.

    Args:
        name (str): Nome.
        e (dict): Registro da imagem.

    Returns:
        dict: Dados para a tela.
    """
    return dict(
        name=name,
        kind=e.get("kind"),
        subject=e.get("subject"),
        quality=e.get("quality", "ok"),
        license=e.get("license"),
        nonfree=bool(e.get("nonfree")),
        width=e.get("width"),
        height=e.get("height"),
        bytes=e.get("bytes"),
        aspect=e.get("aspect"),
        tags=e.get("tags", []),
        description=e.get("description", ""),
        description_by=e.get("description_by", ""),
        file=e.get("file"),
        public=catalog.is_public(e),
    )


@router.get("")
def list_images(
    q: str = "",
    kind: str = "",
    quality: str = "",
    nonfree: str = "",
    license: str = "",
    subject: str = "",
    public: str = "",
    missing: str = "",
    desc: str = "",
    sort: str = "name",
    order: str = "asc",
    page: int = 1,
    size: int = 60,
    user=Depends(auth.current_user),
):
    """Lista paginada, com filtros e ordenação.

    Args:
        q (str): Texto procurado.
        kind (str): Tipo.
        quality (str): Qualidade.
        nonfree (str): 1 só as restritas; 0 só as livres.
        license (str): Licença.
        subject (str): Assunto.
        public (str): 1 só as que vão ao GitHub; 0 só as outras.
        missing (str): 1 só as sem arquivo.
        desc (str): Situação da descrição.
        sort (str): Campo da ordenação.
        order (str): asc ou desc.
        page (int): Página.
        size (int): Itens por página.
        user (dict): Usuário conectado.

    Returns:
        dict: Itens da página e totais.
    """
    imgs = catalog.images()
    words = [w for w in q.lower().split() if w]
    out = []
    for n, e in imgs.items():
        if kind and e.get("kind") != kind:
            continue
        if quality and (e.get("quality") or "ok").split(":")[0] != quality:
            continue
        if nonfree in ("1", "0") and bool(e.get("nonfree")) != (nonfree == "1"):
            continue
        if license and license.lower() not in (e.get("license") or "").lower():
            continue
        if subject and e.get("subject") != subject:
            continue
        if public in ("1", "0") and catalog.is_public(e) != (public == "1"):
            continue
        if missing == "1" and catalog.file_of(e).exists():
            continue
        if desc == "none" and e.get("description"):
            continue
        if desc in ("auto", "visual", "manual") and e.get("description_by") != desc:
            continue
        if words:
            hay = f"{n} {e.get('description','')} {e.get('subject','')} {' '.join(e.get('tags', []))} {e.get('license','')} {e.get('artist','')} {e.get('source_url','')}".lower()
            if not all(w in hay for w in words):
                continue
        out.append((n, e))
    keyf = dict(
        name=lambda t: t[0],
        bytes=lambda t: t[1].get("bytes") or 0,
        width=lambda t: t[1].get("width") or 0,
        subject=lambda t: (t[1].get("subject") or "", t[0]),
        kind=lambda t: (t[1].get("kind") or "", t[0]),
        quality=lambda t: (t[1].get("quality") or "", t[0]),
    ).get(sort, lambda t: t[0])
    out.sort(key=keyf, reverse=(order == "desc"))
    total = len(out)
    size = max(1, min(size, 300))
    page = max(1, page)
    items = [view(n, e) for n, e in out[(page - 1) * size : page * size]]
    return dict(total=total, page=page, size=size, pages=(total + size - 1) // size, items=items)


@router.get("/facets")
def facets(user=Depends(auth.current_user)):
    """Contagens por tipo, qualidade, licença e assunto, para os filtros.

    Returns:
        dict: Contagens por filtro.
    """
    imgs = catalog.images()
    kinds, quals, lic, subs = {}, {}, {}, {}
    nonfree = pub = 0
    for e in imgs.values():
        kinds[e.get("kind")] = kinds.get(e.get("kind"), 0) + 1
        qk = (e.get("quality") or "ok").split(":")[0]
        quals[qk] = quals.get(qk, 0) + 1
        l = (e.get("license") or "?").split(" ")[0] or "?"
        lic[l] = lic.get(l, 0) + 1
        subs[e.get("subject")] = subs.get(e.get("subject"), 0) + 1
        nonfree += bool(e.get("nonfree"))
        pub += catalog.is_public(e)
    top = lambda d, n: sorted(d.items(), key=lambda kv: -kv[1])[:n]
    return dict(total=len(imgs), kinds=kinds, qualities=quals, licenses=top(lic, 12), subjects=top(subs, 40), nonfree=nonfree, public=pub)


@router.get("/subjects")
def subject_names(user=Depends(auth.current_user)):
    """Todos os assuntos, em ordem alfabética.

    Returns:
        list: Os assuntos.
    """
    return sorted({e.get("subject") for e in catalog.images().values() if e.get("subject")})


def similar_lib():
    """Carrega o script que compara as imagens parecidas.

    Returns:
        module: O módulo.
    """
    global _similar
    if _similar is None:
        path = config.SKILL_ROOT / "scripts" / "images" / "similar_images.py"
        spec = importlib.util.spec_from_file_location("similar_images_panel", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _similar = module
    return _similar


def _read_json(path: Path) -> dict:
    """Lê um JSON do painel, ou um vazio se ele não existir ou estiver quebrado.

    Args:
        path (Path): O arquivo.

    Returns:
        dict: O conteúdo.
    """
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _write_json(path: Path, data: dict) -> None:
    """Grava JSON trocando o arquivo só no final.

    Args:
        path (Path): Destino.
        data (dict): Conteúdo.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    os.replace(temporary, path)


def _project_sources(root: Path) -> list:
    """Arquivos em que um projeto de vídeo cita imagens: plan_data.py (motor antigo) e scene_body.js (motor webdoc).

    Args:
        root (Path): Pasta com os projetos.

    Returns:
        list: Os arquivos.
    """
    patterns = ("*/animacao/plan_data.py", "*/*/animacao/plan_data.py", "*/animacao/engine/scene_body.js", "*/*/animacao/engine/scene_body.js")
    return [path for pattern in patterns for path in root.glob(pattern)]


def _project_folder(source: Path) -> Path:
    """Pasta do vídeo a que um arquivo do projeto pertence.

    Args:
        source (Path): Arquivo devolvido por _project_sources.

    Returns:
        Path: A pasta que contém animacao/.
    """
    return next(parent.parent for parent in source.parents if parent.name == "animacao")


def _usages_for(names: set) -> dict:
    """Projetos que citam cada nome, lendo cada arquivo uma vez só.

    Args:
        names (set): Nomes procurados.

    Returns:
        dict: Lista de projetos por nome.
    """
    hits = {name: [] for name in names}
    if not names:
        return hits
    texts = []
    for root in config.settings().get("projects_roots", []):
        folder = Path(root)
        if not folder.exists():
            continue
        for plan in _project_sources(folder):
            try:
                texts.append((str(_project_folder(plan).relative_to(folder)), plan.read_text(encoding="utf8", errors="ignore")))
            except OSError:
                continue
    for name in names:
        quoted = (f'"{name}"', f"'{name}'")
        for label, text in texts:
            if quoted[0] in text or quoted[1] in text:
                hits[name].append(label)
    return hits


def _cards(names: list) -> list:
    """Fichas das imagens, com formato e projetos que as usam.

    Args:
        names (list): Nomes.

    Returns:
        list: Uma ficha por imagem que ainda existe.
    """
    images = catalog.images()
    usages = _usages_for({name for name in names if name in images})
    cards = []
    for name in names:
        entry = images.get(name)
        if not entry:
            continue
        item = view(name, entry)
        item["format"] = Path(entry.get("file") or "").suffix.lower().lstrip(".")
        item["usages"] = usages.get(name, [])
        cards.append(item)
    return cards


@router.get("/duplicates")
def duplicates(user=Depends(auth.current_user)):
    """Grupos de imagens com o mesmo conteúdo, com a ficha de cada uma.

    Returns:
        dict: Grupos e total deles.
    """
    by = {}
    for name, entry in catalog.images().items():
        if entry.get("sha1"):
            by.setdefault(entry["sha1"], []).append(name)
    raw = [sorted(names) for names in by.values() if len(names) > 1]
    raw.sort(key=len, reverse=True)
    shown = raw[:300]
    cards = {item["name"]: item for item in _cards([name for group in shown for name in group])}
    groups = []
    for names in shown:
        images = [cards[name] for name in names if name in cards]
        if len(images) > 1:
            groups.append({"images": images, "keep": similar_lib().suggest_keep(images), "pairs": []})
    return {"groups": groups, "total_groups": len(raw)}


def _find_usages(name: str, limit: int = 30) -> list:
    """Procura o nome da imagem nos projetos (para avisar antes de excluir/renomear).

    Args:
        name (str): Nome.
        limit (int): Máximo de resultados.

    Returns:
        list: Projetos que citam a imagem.
    """
    hits = []
    pat = re.compile(r"[\"']" + re.escape(name) + r"[\"']")
    for root in config.settings().get("projects_roots", []):
        r = Path(root)
        if not r.exists():
            continue
        for pd in _project_sources(r):
            try:
                if pat.search(pd.read_text(encoding="utf8", errors="ignore")):
                    hits.append(str(_project_folder(pd).relative_to(r)))
            except Exception:
                pass
            if len(hits) >= limit:
                return hits
    return hits


def _live_pairs(pairs: list) -> list:
    """Tira pares de imagem que saiu do catálogo ou cujo arquivo mudou.

    Args:
        pairs (list): Pares gravados pela busca.

    Returns:
        list: Os pares que ainda valem.
    """
    images = catalog.images()
    live = []
    for pair in pairs:
        left, right = images.get(pair.get("a")), images.get(pair.get("b"))
        if not left or not right:
            continue
        sha = pair.get("sha") or []
        if left.get("sha1") and left.get("sha1") == right.get("sha1"):
            continue
        if len(sha) == 2 and {left.get("sha1"), right.get("sha1")} != set(sha):
            continue
        live.append(pair)
    return live


@router.get("/similar")
def similar(rigor: str = "rigoroso", subject: str = "", kind: str = "", user=Depends(auth.current_user)):
    """Grupos de imagens parecidas, no rigor pedido.

    Args:
        rigor (str): rigoroso, normal ou solto.
        subject (str): Só grupos que tenham esse assunto.
        kind (str): Só grupos que tenham esse tipo.

    Returns:
        dict: Grupos, quando a busca rodou e os filtros.
    """
    if rigor not in ("rigoroso", "normal", "solto"):
        raise HTTPException(400, "Rigor inválido")
    report = _read_json(config.DATA / "similar.json")
    dismissed = _read_json(config.DATA / "similar-dismissed.json").get("pairs") or []
    lib = similar_lib()
    built = lib.groups_from(_live_pairs(report.get("pairs") or []), rigor, dismissed)
    images = catalog.images()
    subjects, kinds, selected = set(), {}, []
    for group in built:
        entries = [images[name] for name in group["names"] if name in images]
        if len(entries) < 2:
            continue
        for entry in entries:
            if entry.get("subject"):
                subjects.add(entry["subject"])
            kinds[entry.get("kind")] = kinds.get(entry.get("kind"), 0) + 1
        if subject and all(entry.get("subject") != subject for entry in entries):
            continue
        if kind and all(entry.get("kind") != kind for entry in entries):
            continue
        selected.append(group)
    shown = selected[:300]
    cards = {item["name"]: item for item in _cards([name for group in shown for name in group["names"]])}
    groups = []
    for group in shown:
        items = [cards[name] for name in group["names"] if name in cards]
        if len(items) > 1:
            groups.append({"images": items, "keep": lib.suggest_keep(items), "pairs": group["pairs"]})
    return {
        "rigor": rigor,
        "built": report.get("built"),
        "scanned": report.get("scanned"),
        "total_groups": len(selected),
        "groups": groups,
        "subjects": sorted(subjects),
        "kinds": kinds,
    }


@router.post("/similar/dismiss")
def dismiss_similar(body: dict = Body(...), user=Depends(auth.editor)):
    """Tira um par da lista de parecidas para sempre.

    Args:
        body (dict): Os dois nomes, a e b.

    Returns:
        dict: Confirmação.
    """
    images = catalog.images()
    left, right = images.get(str(body.get("a") or "")), images.get(str(body.get("b") or ""))
    if not left or not right or not left.get("sha1") or not right.get("sha1") or left["sha1"] == right["sha1"]:
        raise HTTPException(400, "Escolha duas imagens diferentes")
    key = similar_lib().pair_key(left["sha1"], right["sha1"])
    path = config.DATA / "similar-dismissed.json"
    data = _read_json(path)
    pairs = list(data.get("pairs") or [])
    if key not in pairs:
        pairs.append(key)
    _write_json(path, {"pairs": pairs})
    audit.log(user["username"], "imagem.similares.dispensar", f"{body.get('a')} {body.get('b')}")
    return {"ok": True}


@router.get("/trash")
def trash_status(user=Depends(auth.current_user)):
    """Diz se a última exclusão ainda pode ser desfeita.

    Returns:
        dict: Quantas imagens e os nomes.
    """
    last = _last_deletion()
    return {"available": bool(last), "count": len(last.get("names") or []), "names": last.get("names") or [], "when": last.get("when")}


@router.post("/trash/undo")
def trash_undo(user=Depends(auth.editor)):
    """Desfaz a última exclusão.

    Returns:
        dict: O que voltou.
    """
    return undo_last(user)


@router.get("/{name}")
def detail(name: str, user=Depends(auth.current_user)):
    """Tudo sobre uma imagem.

    Args:
        name (str): Nome.
        user (dict): Usuário conectado.

    Returns:
        dict: Registro, arquivo, uso e situação de publicação.
    """
    e = catalog.images().get(name)
    if not e:
        raise HTTPException(404, "Imagem não está no catálogo")
    f = catalog.file_of(e)
    return dict(
        name=name,
        entry=e,
        file_exists=f.exists(),
        file_bytes=f.stat().st_size if f.exists() else None,
        public=catalog.is_public(e),
        public_reason=catalog.public_reason(e),
        db=catalog.db_row(name),
        usages=_find_usages(name),
        public_copy=False,
    )


@router.get("/{name}/file")
def raw_file(name: str, user=Depends(auth.current_user)):
    """Arquivo original da imagem.

    Args:
        name (str): Nome.
        user (dict): Usuário conectado.

    Returns:
        FileResponse: O arquivo.
    """
    e = catalog.images().get(name)
    if not e or not catalog.file_of(e).exists():
        raise HTTPException(404, "Arquivo não encontrado")
    f = catalog.file_of(e)
    return FileResponse(f, media_type=mimetypes.guess_type(f.name)[0] or "application/octet-stream", headers={"Cache-Control": "private, max-age=300"})


@router.get("/{name}/thumb")
def thumb(name: str, w: int = 320, user=Depends(auth.current_user)):
    """Miniatura, guardada em cache.

    Args:
        name (str): Nome.
        w (int): Largura desejada.
        user (dict): Usuário conectado.

    Returns:
        FileResponse: A miniatura.
    """
    e = catalog.images().get(name)
    if not e:
        raise HTTPException(404)
    f = catalog.file_of(e)
    if not f.exists():
        raise HTTPException(404, "Arquivo ausente")
    w = max(48, min(w, 1600))
    if f.suffix.lower() == ".svg":
        return FileResponse(f, media_type="image/svg+xml")
    out = config.THUMBS / f"{name}_{w}_{int(f.stat().st_mtime)}.png"
    if not out.exists():
        try:
            im = Image.open(f)
            im.load()
            im.thumbnail((w, w * 2), Image.LANCZOS)
            im = im.convert("RGBA") if im.mode in ("P", "LA", "RGBA") else im.convert("RGB")
            im.save(out, "PNG", optimize=False)
        except Exception:
            return FileResponse(f)
    return FileResponse(out, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


def _apply_fields(e: dict, body: dict) -> dict:
    """Aplica os campos editáveis e devolve o que mudou.

    Args:
        e (dict): Registro, alterado no lugar.
        body (dict): Dados enviados pelo navegador.

    Returns:
        dict: Campos que mudaram.
    """
    changed = {}
    for k in ("subject", "license", "source_url", "artist"):
        if k in body and body[k] != e.get(k):
            e[k] = body[k]
            changed[k] = body[k]
    if "description" in body and str(body["description"]).strip() != e.get("description", ""):
        e["description"] = str(body["description"]).strip()
        e["description_by"] = "manual" if e["description"] else ""
        changed["description"] = e["description"]
    if "quality" in body and body["quality"] != e.get("quality"):
        e["quality"] = body["quality"]
        changed["quality"] = body["quality"]
    if "nonfree" in body and bool(body["nonfree"]) != bool(e.get("nonfree")):
        e["nonfree"] = bool(body["nonfree"])
        changed["nonfree"] = e["nonfree"]
    if "kind" in body and body["kind"] in KINDS and body["kind"] != e.get("kind"):
        e["kind"] = body["kind"]
        changed["kind"] = e["kind"]
    if "tags" in body:
        tags = body["tags"] if isinstance(body["tags"], list) else [t.strip() for t in str(body["tags"]).split(",") if t.strip()]
        if tags != e.get("tags", []):
            e["tags"] = tags
            changed["tags"] = tags
    return changed


@router.patch("/{name}")
def edit(name: str, body: dict = Body(...), user=Depends(auth.editor)):
    """Edita os metadados de uma imagem.

    Args:
        name (str): Nome.
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Campos que mudaram e o registro.
    """
    data = catalog.load()
    e = data["images"].get(name)
    if not e:
        raise HTTPException(404)
    old_subject = e.get("subject")
    changed = _apply_fields(e, body)
    if changed:
        catalog.recount_subjects(data, {old_subject, e.get("subject")})
        catalog.save(data)
        catalog.db_update_meta(name, {k: (int(v) if k == "nonfree" else v) for k, v in changed.items() if k in ("quality", "license", "nonfree", "subject", "kind", "source_url", "description")})
        if "description" in changed:
            catalog.db_update_meta(name, dict(description_by=e.get("description_by")))
        audit.log(user["username"], "imagem.editar", name, str(changed))
    return dict(ok=True, changed=changed, entry=e)


def _remove_files(name: str, e: dict) -> list:
    """Apaga os arquivos da imagem; devolve a lista do que apagou.

    Args:
        name (str): Nome.
        e (dict): Registro da imagem.

    Returns:
        list: Caminhos apagados.
    """
    removed = []
    cand = [catalog.file_of(e)]
    cand += [p for x in catalog.EXTS for p in config.IMG_DIR.glob(f"*/*/{name}.{x}")]
    for p in cand:
        if p.exists() and (config.inside(p, config.LIB) or config.inside(p, config.IMG_DIR)):
            p.unlink()
            removed.append(str(p.relative_to(config.SKILL_ROOT)))
    for t in config.THUMBS.glob(f"{name}_*.png"):
        t.unlink()
    return removed


def _trash_root() -> Path:
    """Pasta das cópias do que foi excluído.

    Returns:
        Path: A pasta, criada se precisar.
    """
    folder = config.BACKUPS / "_excluidos"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@contextlib.contextmanager
def deletion_batch():
    """Reúne as exclusões deste pedido numa cópia só, a que o Desfazer restaura.

    Yields:
        Path: A pasta da cópia.
    """
    folder = _trash_root() / (time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4])
    state = {"folder": folder, "names": []}
    token = _batch.set(state)
    try:
        yield folder
    finally:
        _batch.reset(token)
        if state["names"]:
            _write_json(folder / "batch.json", {"names": state["names"], "when": time.time()})
            _write_json(_trash_root() / "last.json", {"dir": folder.name, "names": state["names"], "when": time.time(), "undone": False})


def _db_snapshot(name: str):
    """A linha do banco, sem o base64 antigo, para poder restaurar.

    Args:
        name (str): Nome.

    Returns:
        dict: A linha, ou None.
    """
    connection = catalog.db()
    if not connection:
        return None
    try:
        row = connection.execute("SELECT * FROM assets WHERE name=?", (name,)).fetchone()
        if not row:
            return None
        data = dict(row)
        data.pop("base64", None)
        return data
    finally:
        connection.close()


def _db_restore(row: dict) -> None:
    """Devolve a linha da imagem ao banco.

    Args:
        row (dict): A linha guardada.
    """
    if not row:
        return
    connection = catalog.db()
    if not connection:
        return
    try:
        columns = {item[1] for item in connection.execute("PRAGMA table_info(assets)")}
        keys = [key for key in row if key in columns and key != "base64"]
        if not keys:
            return
        marks = ", ".join("?" for _ in keys)
        connection.execute(f"INSERT OR REPLACE INTO assets ({', '.join(keys)}) VALUES ({marks})", [row[key] for key in keys])
        connection.commit()
    finally:
        connection.close()


def _kept_files(name: str, entry: dict) -> list:
    """Arquivos que a exclusão apaga e que a cópia precisa guardar.

    Args:
        name (str): Nome.
        entry (dict): Registro.

    Returns:
        list: Caminhos existentes, dentro da biblioteca ou do banco.
    """
    found, seen = [], set()
    candidates = [catalog.file_of(entry)]
    candidates += [path for ext in catalog.EXTS for path in config.IMG_DIR.glob(f"*/*/{name}.{ext}")]
    for path in candidates:
        if path in seen or not path.exists():
            continue
        if config.inside(path, config.LIB) or config.inside(path, config.IMG_DIR):
            seen.add(path)
            found.append(path)
    return found


def _archive(name: str, entry: dict) -> None:
    """Copia a imagem e os dados do catálogo antes de apagar.

    Args:
        name (str): Nome.
        entry (dict): Registro.
    """
    state = _batch.get()
    if state is None:
        return
    folder = state["folder"] / name
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    for index, path in enumerate(_kept_files(name, entry)):
        saved = f"{index}_{path.name}"
        shutil.copy2(path, folder / saved)
        files.append({"saved": saved, "rel": path.relative_to(config.SKILL_ROOT).as_posix()})
    meta = {"name": name, "entry": entry, "files": files, "db": _db_snapshot(name)}
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf8")
    state["names"].append(name)


def _delete_now(name: str, user: dict, data: dict, entry: dict) -> dict:
    """Tira a imagem do catálogo, do disco e do banco, depois de guardar a cópia.

    Args:
        name (str): Nome.
        user (dict): Usuário conectado.
        data (dict): Catálogo, alterado no lugar.
        entry (dict): Registro.

    Returns:
        dict: Se deu certo e o que saiu.
    """
    _archive(name, entry)
    data["images"].pop(name, None)
    removed = _remove_files(name, entry)
    catalog.db_delete(name)
    audit.log(user["username"], "imagem.excluir", name, ", ".join(removed))
    return dict(name=name, ok=True, removed=removed)


def delete_one(name: str, user: dict, data: dict) -> dict:
    """Remove a imagem do catálogo, do disco e do banco, guardando uma cópia antes.

    Args:
        name (str): Nome.
        user (dict): Usuário conectado.
        data (dict): Catálogo, alterado no lugar.

    Returns:
        dict: Se deu certo e o que saiu.
    """
    entry = data["images"].get(name)
    if entry is None:
        return dict(name=name, ok=False)
    if _batch.get() is None:
        with deletion_batch():
            return _delete_now(name, user, data, entry)
    return _delete_now(name, user, data, entry)


def _last_deletion() -> dict:
    """A última exclusão, se ainda der para desfazer.

    Returns:
        dict: A pasta e os nomes, ou vazio.
    """
    last = _read_json(_trash_root() / "last.json")
    if not last or last.get("undone"):
        return {}
    folder = _trash_root() / str(last.get("dir") or "")
    if not config.inside(folder, _trash_root()):
        return {}
    return {"dir": folder, "names": last.get("names") or [], "when": last.get("when")}


def undo_last(user: dict) -> dict:
    """Restaura a última exclusão: arquivos, catálogo e banco.

    Args:
        user (dict): Usuário conectado.

    Returns:
        dict: O que voltou e o que já existia de novo.
    """
    last = _last_deletion()
    if not last:
        raise HTTPException(404, "Não há exclusão para desfazer")
    data = catalog.load()
    restored, skipped, subjects = [], [], set()
    for name in last["names"]:
        meta_path = last["dir"] / name / "meta.json"
        if not meta_path.is_file():
            skipped.append(name)
            continue
        meta = json.loads(meta_path.read_text(encoding="utf8"))
        missing = name not in data["images"]
        if missing:
            data["images"][name] = meta["entry"]
            subjects.add((meta.get("entry") or {}).get("subject"))
            _db_restore(meta.get("db"))
            restored.append(name)
        else:
            skipped.append(name)
        for item in meta.get("files") or []:
            dest = config.SKILL_ROOT / item["rel"]
            if not config.inside(dest, config.SKILL_ROOT):
                continue
            if missing or not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(last["dir"] / name / item["saved"], dest)
    catalog.recount_subjects(data, subjects)
    catalog.save(data)
    current = _read_json(_trash_root() / "last.json")
    current["undone"] = True
    _write_json(_trash_root() / "last.json", current)
    audit.log(user["username"], "imagem.desfazer", f"{len(restored)} imagens", ", ".join(restored))
    return {"ok": True, "restored": restored, "skipped": skipped}


@router.delete("/{name}")
def delete(name: str, user=Depends(auth.editor)):
    """Exclui uma imagem.

    Args:
        name (str): Nome.
        user (dict): Usuário conectado.

    Returns:
        dict: Se deu certo e o que saiu.
    """
    data = catalog.load()
    if name not in data["images"]:
        raise HTTPException(404)
    subj = data["images"][name].get("subject")
    with deletion_batch():
        r = delete_one(name, user, data)
    catalog.recount_subjects(data, {subj})
    catalog.save(data)
    return r


@router.post("/{name}/rename")
def rename(name: str, body: dict = Body(...), user=Depends(auth.editor)):
    """Muda o nome da imagem, do arquivo e do registro no banco.

    Args:
        name (str): Nome.
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Nome novo e projetos que usavam o antigo.
    """
    new = re.sub(r"[^a-z0-9_]", "_", str(body.get("new", "")).lower()).strip("_")
    data = catalog.load()
    e = data["images"].get(name)
    if not e:
        raise HTTPException(404)
    if not new or new in data["images"]:
        raise HTTPException(400, "Nome vazio ou já existe")
    usages = _find_usages(name)
    f = catalog.file_of(e)
    ext = f.suffix
    if f.exists():
        f.rename(config.LIB / f"{new}{ext}")
    ref = None
    for p in list(config.IMG_DIR.glob(f"*/*/{name}{ext}")):
        target = p.with_name(f"{new}{ext}")
        p.rename(target)
        ref = target.relative_to(config.SKILL_ROOT).as_posix()
    data["images"].pop(name)
    e["name"], e["file"] = new, f"{new}{ext}"
    data["images"][new] = e
    c = catalog.db()
    if c:
        try:
            c.execute("UPDATE assets SET name=?, file=COALESCE(?, file) WHERE name=?", (new, ref, name))
            c.commit()
        finally:
            c.close()
    catalog.save(data)
    audit.log(user["username"], "imagem.renomear", name, f"-> {new}")
    return dict(ok=True, new=new, warn_usages=usages)


def _new_name(kind: str, subject: str, data: dict) -> str:
    """Próximo nome livre para um tipo e assunto.

    Args:
        kind (str): Tipo.
        subject (str): Assunto.
        data (dict): Catálogo completo.

    Returns:
        str: O nome.
    """
    base = f"{kind}_{re.sub(r'[^a-z0-9]+', '_', subject.lower()).strip('_') or 'sem_assunto'}"
    n, k = base, 1
    while n in data["images"]:
        k += 1
        n = f"{base}_{k}"
    return n


def _register(raw: bytes, kind: str, subject: str, license: str, nonfree: bool, tags: list, source_url: str, name: Optional[str], artist: str, user: dict) -> dict:
    """Valida, grava e registra uma imagem nova.

    Args:
        raw (bytes): Conteúdo do arquivo.
        kind (str): Tipo.
        subject (str): Assunto.
        license (str): Licença.
        nonfree (bool): Imagem de uso restrito.
        tags (list): Palavras-chave.
        source_url (str): Página de origem.
        name (Optional[str]): Nome; sem ele, é criado um.
        artist (str): Autor.
        user (dict): Usuário conectado.

    Returns:
        dict: Nome, registro e imagem igual, se houver.
    """
    data = catalog.load()
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
        fmt = (im.format or "PNG").lower()
    except Exception:
        if raw.lstrip()[:5] in (b"<?xml", b"<svg ") or b"<svg" in raw[:400]:
            fmt, im = "svg", None
        else:
            raise HTTPException(400, "Arquivo não é uma imagem válida")
    ext = {"jpeg": "jpg"}.get(fmt, fmt)
    if ext not in catalog.EXTS:
        raise HTTPException(400, f"Formato não suportado: {ext}")
    if name:
        name = re.sub(r"[^a-z0-9_]", "_", name.lower()).strip("_")
        if name in data["images"]:
            raise HTTPException(409, f"Já existe uma imagem chamada {name}")
    else:
        name = _new_name(kind, subject, data)
    config.LIB.mkdir(parents=True, exist_ok=True)
    path = config.LIB / f"{name}.{ext}"
    path.write_bytes(raw)
    w, h = im.size if im else (None, None)
    sha = catalog.sha1_of(path)
    dup = next((n for n, e in data["images"].items() if e.get("sha1") == sha), None)
    entry = dict(
        name=name, file=path.name, kind=kind, subject=subject, tags=tags, license=license or "?", nonfree=nonfree, quality="ok", width=w, height=h,
        aspect=round(w / h, 3) if w and h else None, aspect_class=None, bytes=len(raw), sha1=sha, source_url=source_url, source_key=source_url or "upload manual (painel)",
        artist=artist,
    )
    if entry["aspect"]:
        a = entry["aspect"]
        entry["aspect_class"] = "tall" if a < 0.8 else "square" if a < 1.25 else "wide" if a < 2.2 else "ultrawide"
    data["images"][name] = entry
    catalog.recount_subjects(data, {subject})
    catalog.save(data)
    # banco privado: arquivo compactado em images/private/bank + linha em assets
    try:
        adb = assets_db()
        reference = adb.bank_reference(name, ext, catalog.KIND_CATEGORY.get(kind, "object"), subject)
        packed = adb.compact_for_db(str(path), ext)
        adb.write_bank_file(reference, packed)
        c = adb.connect()
        c.execute(
            "INSERT OR REPLACE INTO assets(name, ext, mime, bytes, width, height, category, origin, added, file, subject, kind, tags, license, source_url, aspect, nonfree, quality) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (name, ext, mimetypes.guess_type(path.name)[0] or "image/" + ext, len(packed), w, h, catalog.KIND_CATEGORY.get(kind, "object"), "painel", time.strftime("%Y-%m-%d"), reference, subject, kind, " ".join(tags), license, source_url, entry["aspect"], int(nonfree), "ok"),
        )
        c.commit()
        c.close()
    except Exception as ex:  # o catálogo/arquivo já estão gravados; o `sync` na aba Banco corrige depois
        audit.log(user["username"], "imagem.db_falhou", name, str(ex))
    audit.log(user["username"], "imagem.adicionar", name, f"{kind}/{subject} {len(raw)//1024} KB")
    return dict(ok=True, name=name, duplicate_of=dup, entry=entry)


@router.post("")
async def upload(
    files: List[UploadFile] = File(...),
    kind: str = Form("tela"),
    subject: str = Form(""),
    license: str = Form(""),
    nonfree: bool = Form(False),
    tags: str = Form(""),
    source_url: str = Form(""),
    artist: str = Form(""),
    name: str = Form(""),
    user=Depends(auth.editor),
):
    """Recebe imagens enviadas pelo navegador.

    Args:
        files (list): Arquivos recebidos.
        kind (str): Tipo.
        subject (str): Assunto.
        license (str): Licença.
        nonfree (bool): Imagem de uso restrito.
        tags (str): Palavras-chave.
        source_url (str): Página de origem.
        artist (str): Autor.
        name (str): Nome, quando é um arquivo só.
        user (dict): Usuário conectado.

    Returns:
        dict: Resultado de cada arquivo.
    """
    if kind not in KINDS:
        raise HTTPException(400, "kind inválido")
    out = []
    for i, up in enumerate(files):
        raw = await up.read()
        if len(raw) > 40 * 1024 * 1024:
            out.append(dict(file=up.filename, error="maior que 40 MB"))
            continue
        try:
            out.append(_register(raw, kind, subject, license, nonfree, [t.strip() for t in tags.split(",") if t.strip()], source_url, name if len(files) == 1 and name else None, artist, user))
        except HTTPException as ex:
            out.append(dict(file=up.filename, error=ex.detail))
    return dict(results=out)


@router.post("/from-url")
def from_url(body: dict = Body(...), user=Depends(auth.editor)):
    """Baixa e registra uma imagem da internet.

    Args:
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Nome e registro.
    """
    url = str(body.get("url", "")).strip()
    if not url.lower().startswith(("http://", "https://")):
        raise HTTPException(400, "URL inválida")
    req = urllib.request.Request(url, headers={"User-Agent": "animacao-narracao-admin/1.0 (ilustracao editorial)"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            raw = r.read(40 * 1024 * 1024 + 1)
    except Exception as ex:
        raise HTTPException(400, f"Falha ao baixar: {ex}")
    if len(raw) > 40 * 1024 * 1024:
        raise HTTPException(400, "Arquivo maior que 40 MB")
    kind = body.get("kind", "tela")
    if kind not in KINDS:
        raise HTTPException(400, "kind inválido")
    return _register(raw, kind, body.get("subject", ""), body.get("license", ""), bool(body.get("nonfree")), body.get("tags", []) or [], url, body.get("name") or None, body.get("artist", ""), user)


@router.post("/bulk")
def bulk(body: dict = Body(...), user=Depends(auth.editor)):
    """Aplica uma ação a várias imagens.

    Args:
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Quantas mudaram e quais não existem.
    """
    names = body.get("names") or []
    action = body.get("action")
    value = body.get("value")
    data = catalog.load()
    done, missing, touched = [], [], set()
    context = deletion_batch() if action == "delete" else contextlib.nullcontext()
    with context:
        for n in names:
            e = data["images"].get(n)
            if not e:
                missing.append(n)
                continue
            touched.add(e.get("subject"))
            if action == "delete":
                delete_one(n, user, data)
            elif action == "set_quality" and value in QUALITIES:
                e["quality"] = value
                catalog.db_update_meta(n, dict(quality=value))
            elif action == "set_subject":
                e["subject"] = value
                touched.add(value)
                catalog.db_update_meta(n, dict(subject=value))
            elif action == "set_license":
                e["license"] = value
                catalog.db_update_meta(n, dict(license=value))
            elif action == "set_nonfree":
                e["nonfree"] = bool(value)
                catalog.db_update_meta(n, dict(nonfree=int(bool(value))))
            elif action == "add_tag" and value:
                e["tags"] = sorted(set(e.get("tags", [])) | {str(value)})
            elif action == "remove_tag" and value:
                e["tags"] = [t for t in e.get("tags", []) if t != value]
            else:
                raise HTTPException(400, "Ação inválida")
            done.append(n)
    catalog.recount_subjects(data, touched)
    catalog.save(data)
    if action != "delete":
        audit.log(user["username"], f"imagem.lote.{action}", f"{len(done)} imagens", str(value))
    return dict(ok=True, done=len(done), missing=missing)


@router.post("/export")
def export_zip(body: dict = Body(...), user=Depends(auth.current_user)):
    """Baixa várias imagens num .zip.

    Args:
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        Response: O arquivo compactado.
    """
    names = body.get("names") or []
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for n in names[:500]:
            e = catalog.images().get(n)
            if e and catalog.file_of(e).exists():
                z.write(catalog.file_of(e), catalog.file_of(e).name)
    return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": 'attachment; filename="imagens.zip"'})


@router.post("/check-files")
def check_files(user=Depends(auth.current_user)):
    """Confere catálogo × disco: entradas sem arquivo e arquivos soltos na images/private/originals/ sem entrada no catálogo.

    Returns:
        dict: Entradas sem arquivo e arquivos soltos.
    """
    imgs = catalog.images()
    missing = [n for n, e in imgs.items() if not catalog.file_of(e).exists()]
    known = {e.get("file") for e in imgs.values()}
    orphans = sorted(p.name for p in config.LIB.glob("*") if p.is_file() and p.name not in known and not p.name.startswith("."))
    return dict(missing=missing[:500], missing_total=len(missing), orphans=orphans[:500], orphans_total=len(orphans))
