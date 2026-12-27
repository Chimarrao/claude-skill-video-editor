"""Pacote de marca para os projetos do CapCut: música, avatar, propaganda e vinheta final.

São predefinições copiadas de um projeto de referência já editado à mão:

    1) extract (uma vez): python extract_brand_pack.py --ref <draft_com_marca> --ref-ending <draft_com_final>
       -> grava `private/brand_pack/` (pack.json + subdraft/ + Resources/combination/). Pasta privada, fora do git.
    2) apply (automático em build_draft.py quando o spec traz "brand"): insere a propaganda no tempo T,
       desloca o resto da timeline, estende música e preenchimento até o fim e coloca avatar/vinheta final.

Layout (de baixo para cima): filler · clips · overlay · avatar · final · narration (+ áudio da propaganda) · music.
Regras: avatar some só na vinheta final; música cobre tudo; B-roll vai até o fim, com a vinheta por cima;
SEM normalização de volume (loudnesses) na música nem na propaganda: o usuário removeu, "não funciona".

Chaves do pack.json: roles (avatar_start, avatar_continues, promo_video, promo_audio, music, final), cada uma com
segment / main / extras, e meta18. Trilhas e pastas do CapCut são mantidas como estão.
"""

import json
import re
import shutil
import subprocess
from copy import deepcopy
from pathlib import Path

from draft_format import PLACEHOLDER, index_materials, new_id, span, span_end

# Pasta do pacote de marca
DEFAULT_PACK = Path(__file__).resolve().parents[2] / "private" / "brand_pack"
# Pedaço do nome que o CapCut deu a cada predefinição; troca-se por argumento
DEFAULT_NAMES = {"avatar": "predefinições6", "promo": "predefinições4", "music": "predefinições2", "final": "predefinições3"}
# Onde achar cada papel do pacote: papel -> (nome em DEFAULT_NAMES, tipo de trilha, ocorrência)
ROLES = {
    "avatar_start": ("avatar", "video", 0), "avatar_continues": ("avatar", "video", -1), "promo_video": ("promo", "video", 0),
    "promo_audio": ("promo", "audio", 0), "music": ("music", "audio", 0), "final": ("final", "video", 0),
}
# Grupo de draft_meta_info.json que lista as composições
COMPOUND_GROUP = 18
# Pastas do projeto com o conteúdo das composições
COMPOUND_AUDIO = Path("Resources") / "combination"
# Pedaço menor que isto, em microssegundos, não vira segmento
MIN_PIECE = 1_000
# Sobra de overlay menor que isto, ao abrir espaço para a propaganda, apareceria como um pisca
MIN_OVERLAY_PIECE = 1_500_000
# Vão no fim do B-roll que se fecha sozinho; maior que isso é decisão de edição
MAX_CLOSED_GAP = 6_000_000
# Camada em que cada peça da marca é desenhada
AVATAR_LAYERS, ENDING_LAYER = (3, 4), 4


# ---------- extração do pacote ----------
def segments_by_name(draft, fragment, kind):
    """Segmentos cujo material tem `fragment` no nome, em ordem de tempo: (segmento, grupo, material).

    Args:
        draft (dict): JSON do rascunho.
        fragment (str): Parte do nome.
        kind (str): Tipo da trilha.

    Returns:
        list: Os segmentos encontrados.
    """
    index = index_materials(draft["materials"])
    found = []
    for track in draft["tracks"]:
        if track["type"] != kind:
            continue
        for segment in track["segments"]:
            group, material = index.get(segment["material_id"], ("?", {}))
            if fragment in (material.get("material_name") or material.get("name") or ""):
                found.append((segment, group, material))
    return sorted(found, key=lambda item: item[0]["target_timerange"]["start"])


def find_role(sources, fragment, kind, occurrence):
    """(pasta, item do pacote) da predefinição, no primeiro rascunho que a tiver. O item leva o segmento e todos os materiais dele.

    Args:
        sources (list): Pares (pasta, rascunho).
        fragment (str): Parte do nome.
        kind (str): Tipo da trilha.
        occurrence (int): Qual das ocorrências usar.

    Returns:
        tuple: Pasta e item.
    """
    for folder, draft in sources:
        found = segments_by_name(draft, fragment, kind)
        if found:
            segment, group, material = found[occurrence]
            index = index_materials(draft["materials"])
            extras = [index[reference] for reference in segment.get("extra_material_refs", []) if reference in index]
            return folder, {"segment": segment, "main": (group, material), "extras": extras}
    raise SystemExit(f"predefinição '{fragment}' ({kind}) não encontrada nos drafts de referência")


def copy_compound_files(folder, item, output):
    """Copia as composições e os áudios que um item usa. Devolve os ids das composições.

    Args:
        folder (Path): Pasta.
        item (dict): Item do pacote.
        output (Path): Onde gravar.

    Returns:
        list: Identificadores das composições.
    """
    text = json.dumps(item, ensure_ascii=False)
    compounds = {name for name in re.findall(r"/subdraft/([0-9A-F-]{36})", text) if (folder / "subdraft" / name).exists()}
    for name in compounds:
        shutil.copytree(folder / "subdraft" / name, output / "subdraft" / name, dirs_exist_ok=True)
    for name in set(re.findall(r"Resources/combination/([^\"/]+)", text)):
        if (folder / COMPOUND_AUDIO / name).exists():
            shutil.copy2(folder / COMPOUND_AUDIO / name, output / COMPOUND_AUDIO / name)
    return compounds


def compound_entries(folder, compounds):
    """Entradas da lista de mídia do projeto que falam das composições copiadas.

    Args:
        folder (Path): Pasta.
        compounds (list): Identificadores das composições.

    Returns:
        list: As entradas.
    """
    meta = json.loads((folder / "draft_meta_info.json").read_text(encoding="utf8"))
    entries = [entry for group in meta.get("draft_materials", []) if group.get("type") == COMPOUND_GROUP for entry in group["value"]]
    return [entry for entry in entries if any(name in entry.get("file_Path", "") for name in compounds)]


def extract(ref, ref_ending=None, names=None, output=DEFAULT_PACK):
    """Lê os rascunhos de referência, sem alterá-los, e grava o pacote de marca em `output`.

    Args:
        ref (Path): Rascunho de referência.
        ref_ending (Path): Rascunho com a vinheta final.
        names (dict): Nome de cada peça da marca.
        output (Path): Onde gravar.

    Returns:
        Path: A pasta do pacote.
    """
    names, output = {**DEFAULT_NAMES, **(names or {})}, Path(output)
    folders = [Path(folder) for folder in (ref, ref_ending) if folder]
    sources = [(folder, json.loads((folder / "draft_info.json").read_text(encoding="utf8"))) for folder in folders]
    # Procura tudo antes de apagar o pacote anterior
    roles = {role: find_role(sources, names[name], kind, occurrence) for role, (name, kind, occurrence) in ROLES.items()}
    if output.exists():
        shutil.rmtree(output)
    (output / "subdraft").mkdir(parents=True)
    (output / COMPOUND_AUDIO).mkdir(parents=True)
    compounds, entries = set(), []
    for folder, item in roles.values():
        compounds |= copy_compound_files(folder, item, output)
        entries += [entry for entry in compound_entries(folder, compounds) if entry not in entries]
    pack = {"roles": {role: item for role, (_, item) in roles.items()}, "meta18": entries}
    (output / "pack.json").write_text(json.dumps(pack, ensure_ascii=False, indent=1), encoding="utf8")
    print(f"pacote de marca gravado em {output}: {sorted(roles)} · {len(compounds)} clipes compostos")
    return output


def load(folder=DEFAULT_PACK):
    """Carrega o pacote; None se não existir (o projeto sai sem marca).

    Args:
        folder (Path): Pasta.

    Returns:
        Optional[dict]: O pacote, ou None.
    """
    pack_file = Path(folder) / "pack.json"
    if not pack_file.exists():
        return None
    return {**json.loads(pack_file.read_text(encoding="utf8")), "folder": Path(folder)}


# ---------- segmentos ----------
def duration_of(item):
    """Duração do item do pacote, em microssegundos.

    Args:
        item (dict): Item do pacote.

    Returns:
        int: Microssegundos.
    """
    return item["segment"]["target_timerange"]["duration"]


def clone_item(item, materials, start, duration, source_start=0):
    """Segmento novo a partir de um item do pacote, com ids e materiais próprios.

    Args:
        item (dict): Item do pacote.
        materials (dict): Materiais do rascunho, por tipo.
        start (int): Início, em microssegundos.
        duration (Optional[int]): Duração, em microssegundos.
        source_start (int): Início na fonte, em microssegundos.

    Returns:
        dict: O segmento.
    """
    group, main = item["main"]
    material = {**deepcopy(main), "id": new_id()}
    materials.setdefault(group, []).append(material)
    references = []
    for extra_group, extra in item["extras"]:
        # Sem normalização de volume: não funciona no CapCut, e o nível já está no segmento
        if extra_group == "loudnesses":
            continue
        clone = {**deepcopy(extra), "id": new_id()}
        materials.setdefault(extra_group, []).append(clone)
        references.append(clone["id"])
    return {
        **deepcopy(item["segment"]), "id": new_id(), "material_id": material["id"], "extra_material_refs": references,
        "source_timerange": span(source_start, duration), "target_timerange": span(start, duration),
    }


def clone_references(references, materials):
    """Copia os materiais auxiliares, para a segunda metade de um segmento cortado.

    Args:
        references (list): Identificadores dos materiais auxiliares.
        materials (dict): Materiais do rascunho, por tipo.

    Returns:
        list: Identificadores das cópias.
    """
    index, cloned = index_materials(materials), []
    for reference in references:
        if reference in index:
            group, material = index[reference]
            clone = {**deepcopy(material), "id": new_id()}
            materials[group].append(clone)
            cloned.append(clone["id"])
    return cloned


def slice_segment(segment, start, end):
    """Pedaço do segmento entre `start` e `end`, com a fonte acompanhando; None se quase nada sobra.

    Args:
        segment (dict): Segmento do rascunho.
        start (int): Início, em microssegundos.
        end (int): Fim, em microssegundos.

    Returns:
        Optional[dict]: O pedaço, ou None.
    """
    first = max(segment["target_timerange"]["start"], start)
    length = min(span_end(segment), end) - first
    if length < MIN_PIECE:
        return None
    speed = segment.get("speed") or 1.0
    skipped = int(round((first - segment["target_timerange"]["start"]) * speed))
    source = span(segment["source_timerange"]["start"] + skipped, int(round(length * speed)))
    return {**deepcopy(segment), "source_timerange": source, "target_timerange": span(first, length)}


def lengthen(segment, extra):
    """Estica o segmento na linha do tempo; a fonte acompanha a velocidade.

    Args:
        segment (dict): Segmento do rascunho.
        extra (int): Microssegundos a somar.
    """
    segment["target_timerange"]["duration"] += extra
    segment["source_timerange"]["duration"] += int(round(extra * (segment.get("speed") or 1.0)))


# ---------- propaganda ----------
def make_room(tracks, materials, stop, resume, promo_duration):
    """Abre espaço para a propaganda. A fala para em `stop` e retoma em `resume`; o silêncio entre os dois some.

    O que vem depois anda; o que atravessa o corte vira dois segmentos, e o segundo continua a fonte de onde o primeiro parou.

    Args:
        tracks (list): Trilhas do rascunho.
        materials (dict): Materiais do rascunho, por tipo.
        stop (int): Onde a fala para, em microssegundos.
        resume (int): Onde a fala retoma, em microssegundos.
        promo_duration (int): Duração da propaganda, em microssegundos.
    """
    shift = promo_duration - (resume - stop)
    for track in tracks:
        # O fundo é contínuo: só estica
        if track["name"] == "filler":
            lengthen(track["segments"][-1], shift)
            continue
        pieces = []
        for segment in track["segments"]:
            before, after = slice_segment(segment, 0, stop), slice_segment(segment, resume, float("inf"))
            if after:
                after["target_timerange"]["start"] += shift
            if before and after:
                after.update(id=new_id(), extra_material_refs=clone_references(segment.get("extra_material_refs", []), materials))
            pieces += [piece for piece in (before, after) if piece]
        if track["name"] == "overlay":
            pieces = [piece for piece in pieces if piece["target_timerange"]["duration"] >= MIN_OVERLAY_PIECE]
        track["segments"] = pieces


def decrypt_audio(encrypted, target):
    """Decifra o áudio de uma composição para um arquivo comum e diz se conseguiu.

    O CapCut cifra com XOR de um byte, e a chave fica no projeto de origem: num projeto novo ele mostraria "formato incompatível".
    Todo MP4 começa com um byte zero, então o primeiro byte cifrado é a própria chave.

    Args:
        encrypted (Path): Áudio cifrado.
        target (Path): Onde gravar.

    Returns:
        bool: True se deu certo.
    """
    raw = Path(encrypted).read_bytes()
    for data in (raw.translate(bytes(byte ^ raw[0] for byte in range(256))), raw):
        target.write_bytes(data)
        command = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(target)]
        try:
            if float(subprocess.run(command, capture_output=True, text=True).stdout.strip()) > 1:
                return True
        except ValueError:
            continue
    target.unlink(missing_ok=True)
    return False


def pack_promo(pack, materials, project, start, duration):
    """Vídeo e áudio da propaganda do pacote. O áudio vira arquivo comum em media/ e o vídeo fica mudo.

    Args:
        pack (dict): Pacote de marca.
        materials (dict): Materiais do rascunho, por tipo.
        project (Path): Pasta do rascunho.
        start (int): Início, em microssegundos.
        duration (int): Duração, em microssegundos.

    Returns:
        tuple: Segmentos de vídeo e de áudio.
    """
    video = clone_item(pack["roles"]["promo_video"], materials, start, duration)
    audio = clone_item(pack["roles"]["promo_audio"], materials, start, duration)
    material = next((item for item in materials.get("audios", []) if item["id"] == audio["material_id"]), None)
    if material and "Resources/combination/" in (material.get("path") or ""):
        encrypted = pack["folder"] / COMPOUND_AUDIO / material["path"].rsplit("/", 1)[-1]
        media = project / "media"
        media.mkdir(parents=True, exist_ok=True)
        if encrypted.exists() and decrypt_audio(encrypted, media / "promo_audio.m4a"):
            material.update(path=f"{PLACEHOLDER}/media/promo_audio.m4a", type="extract_music", video_id="")
            video["volume"] = 0.0
    return video, audio


def insert_segment(track, segment):
    """Inclui o segmento na trilha, mantendo a ordem de tempo.

    Args:
        track (dict): Trilha do rascunho.
        segment (dict): Segmento do rascunho.
    """
    track["segments"] = sorted([*track["segments"], segment], key=lambda item: item["target_timerange"]["start"])


def insert_promo(pack, tracks, materials, project, stop, resume, custom):
    """Abre o espaço e põe a propaganda (a própria, ou a do pacote). Devolve a duração dela.

    Args:
        pack (dict): Pacote de marca.
        tracks (list): Trilhas do rascunho.
        materials (dict): Materiais do rascunho, por tipo.
        project (Path): Pasta do rascunho.
        stop (int): Onde a fala para, em microssegundos.
        resume (int): Onde a fala retoma, em microssegundos.
        custom (Optional[dict]): Propaganda própria.

    Returns:
        int: Duração da propaganda, em microssegundos.
    """
    duration = custom["dur_us"] if custom else duration_of(pack["roles"]["promo_video"])
    make_room(list(tracks.values()), materials, stop, resume, duration)
    if custom:
        video, audio = custom["video_seg"], custom["audio_seg"]
        for segment in (video, audio):
            segment["target_timerange"] = span(stop, duration)
    else:
        video, audio = pack_promo(pack, materials, project, stop, duration)
    insert_segment(tracks["clips"], video)
    insert_segment(tracks["narration"], audio)
    return duration


# ---------- avatar, vinheta e música ----------
def reach_the_end(tracks, total, extend_broll):
    """Fundo e B-roll vão até o fim; a vinheta final fica por cima.

    Args:
        tracks (list): Trilhas do rascunho.
        total (int): Duração do vídeo, em microssegundos.
        extend_broll (bool): Estica o B-roll até o fim.
    """
    filler = tracks["filler"]["segments"][-1]
    if span_end(filler) < total:
        lengthen(filler, total - span_end(filler))
    clips = tracks["clips"]["segments"]
    if extend_broll and clips:
        last = max(clips, key=lambda segment: segment["target_timerange"]["start"])
        if 0 < total - span_end(last) < MAX_CLOSED_GAP:
            lengthen(last, total - span_end(last))


def avatar_segments(roles, materials, end):
    """Avatar do começo até `end`, inclusive durante a propaganda: a entrada animada e depois a continuação.

    Args:
        roles (dict): Itens do pacote, por papel.
        materials (dict): Materiais do rascunho, por tipo.
        end (int): Fim, em microssegundos.

    Returns:
        list: Os segmentos.
    """
    split = min(duration_of(roles["avatar_start"]), end)
    continuation = roles["avatar_continues"]
    segments = [clone_item(roles["avatar_start"], materials, 0, split)]
    if end > split:
        segments.append(clone_item(continuation, materials, split, end - split, continuation["segment"]["source_timerange"]["start"]))
    for segment, layer in zip(segments, AVATAR_LAYERS):
        segment["render_index"] = segment["track_render_index"] = layer
    return segments


def music_segments(item, materials, total):
    """Música do começo ao fim, repetida se o vídeo for mais longo.

    Args:
        item (dict): Item do pacote.
        materials (dict): Materiais do rascunho, por tipo.
        total (int): Duração do vídeo, em microssegundos.

    Returns:
        list: Os segmentos.
    """
    length = duration_of(item)
    return [clone_item(item, materials, start, min(length, total - start)) for start in range(0, total, length)]


def copy_pack_files(pack, project, meta):
    """Copia as composições do pacote para o projeto e as registra na lista de mídia.

    Args:
        pack (dict): Pacote de marca.
        project (Path): Pasta do rascunho.
        meta (dict): Lista de mídia do projeto.
    """
    for name in ("subdraft", COMPOUND_AUDIO):
        shutil.copytree(pack["folder"] / name, project / name, dirs_exist_ok=True)
    group = next((item for item in meta["draft_materials"] if item.get("type") == COMPOUND_GROUP), None)
    if group is not None:
        group["value"] += [{**deepcopy(entry), "id": new_id()} for entry in pack.get("meta18", [])]


def apply(pack, tracks, materials, project, meta, narration_us, stop, resume=None, ending_before_end=6_900_000, extend_broll=True, custom_promo=None, options=None):
    """Põe a marca num projeto em montagem. Todos os tempos em microssegundos. Altera `tracks`, `materials` e `meta`.

    Args:
        pack (dict): Pacote de marca, vindo de load.
        tracks (list): Trilhas do rascunho.
        materials (dict): Materiais do rascunho, por tipo.
        project (Path): Pasta do rascunho.
        meta (dict): Lista de mídia do projeto.
        narration_us (int): Duração da narração sem a propaganda, em microssegundos.
        stop (Optional[int]): Onde a fala para, em microssegundos; None deixa sem propaganda.
        resume (Optional[int]): Onde a fala retoma, em microssegundos.
        ending_before_end (float): Antecedência da vinheta final.
        extend_broll (bool): Estica o B-roll até o fim.
        custom_promo (Optional[dict]): Propaganda própria.
        options (Optional[dict]): O que entra: avatar, ending e music (True por padrão), e music_segments, uma função que recebe a
            duração do vídeo e devolve os segmentos da música própria.

    Returns:
        tuple: Trilhas e duração total.
    """
    options = {"avatar": True, "ending": True, "music": True, "music_segments": None, **(options or {})}
    roles, by_name = pack["roles"], {track["name"]: track for track in tracks}
    if stop is None:
        narration_end = narration_us
    else:
        resume = stop if resume is None else resume
        narration_end = narration_us + insert_promo(pack, by_name, materials, project, stop, resume, custom_promo) - (resume - stop)
    ending_start = narration_end - ending_before_end if options["ending"] else narration_end
    total = max(narration_end, ending_start + duration_of(roles["final"])) if options["ending"] else narration_end
    reach_the_end(by_name, total, extend_broll)

    models = {kind: next(track for track in tracks if track["type"] == kind) for kind in ("video", "audio")}
    new_track = lambda kind, name, segments: {**deepcopy(models[kind]), "id": new_id(), "name": name, "segments": segments}
    position = next(index for index, track in enumerate(tracks) if track["name"] == "narration")
    above, below = [], []
    if options["avatar"]:
        above.append(new_track("video", "avatar", avatar_segments(roles, materials, ending_start)))
    if options["ending"]:
        ending = clone_item(roles["final"], materials, ending_start, duration_of(roles["final"]))
        ending["render_index"] = ending["track_render_index"] = ENDING_LAYER
        above.append(new_track("video", "final", [ending]))
    if options["music"]:
        own_music = options["music_segments"]
        below.append(new_track("audio", "music", own_music(total) if own_music else music_segments(roles["music"], materials, total)))
    copy_pack_files(pack, project, meta)
    return [*tracks[:position], *above, *tracks[position:], *below], total
