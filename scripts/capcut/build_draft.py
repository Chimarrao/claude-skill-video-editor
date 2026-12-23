#!/usr/bin/env python3
"""Monta um projeto NOVO no CapCut (Mac) a partir de um spec JSON: voz + B-roll (velocidade por segmento, com buracos)
+ overlay .mov com alpha numa 2ª trilha de vídeo por cima. Baseado no gerador do VideoGen (test2/services/capcut-draft/cli.py):
clona um draft que abre no CapCut (aqui: scripts/capcut/template_draft, cópia mínima) e reescreve draft_info.json.

Uso:  python3 build_draft.py spec.json [--no-backup] [--force]
(apelidos antigos ainda aceitos: --without-backup, --force)
spec.json:
{ "nome": "Título do vídeo", "voz": "/abs/pronto.wav", "overlay": "/abs/animacao/output/project.mov" | null,
  "cover_frame": "/abs/frame.png" | null (senão extrai da voz/overlay), "preenchimento": "/abs/outro_fundo.mp4" (opcional),
  "clipes": [ {"arquivo": "/abs/Assets/x.mp4", "in": 12.0, "out": 30.0,      # trecho da FONTE (s)
               "velocidade": 2.0,                                           # 1.0 | 1.5 | 2.0 (aplicada no CapCut)
               "t_start": 85.4,                                            # posição na timeline (s); buracos permitidos
               "item": "Rust"} ] }
Ordem das trilhas (de baixo p/ cima): 1) "preenchimento" = vídeo de preenchimento (spec "preenchimento", padrão ../../assets/fundo_preenchimento.mp4)
contínuo cobrindo 100% da narração (cópias em sequência, última recortada, 1x, mudo) — NUNCA tem buraco (o CapCut não aceita vazio na 1ª trilha);
2) "clipes" = os trechos de B-roll nas posições exatas, 1.5x/2x, mudos, COM buracos (onde aparece o preenchimento de baixo; é onde o usuário coloca vídeo na mão);
3) "overlay" = .mov alpha; 4) "narracao". Opcional no spec: "janelas" e "menu_duration" (de plan.json) só para o resumo por item.
Formato (descoberto no VideoGen e confirmado aqui): IDs = UUID MAIÚSCULO; tempos em microssegundos; mídia copiada para <draft>/media e
referenciada por `##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##/media/<arq>`; speed no segmento + material `speeds`;
source_timerange.duration = (out-in); target_timerange.duration = (out-in)/velocidade."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import brand  # pacote de marca: música, avatar, propaganda, vinheta final

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "template_draft"
DRAFTS = Path(
    os.environ.get("CAPCUT_DRAFTS_DIR")
    or (Path.home() / "Movies/CapCut/User Data/Projects/com.lveditor.draft")
)  # CAPCUT_DRAFTS_DIR + CAPCUT_TEST=1: teste em pasta temporária (symlink em vez de cópia)
ROOT_STR = os.environ.get("CAPCUT_DRAFT_ROOT_STR") or str(DRAFTS)  # caminho REAL no Mac (quando o script roda numa VM com a pasta montada)
PH = "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"
CANVAS_W, CANVAS_H = 1920, 1080
BASE_NAMES = ("VideoGen-macos-FIX", "VideoGen-UNIX-Sovietico", "VideoGen-unix-sovietico")

uid = lambda: str(uuid.uuid4()).upper()
us = lambda s: int(round(float(s) * 1_000_000))
now = lambda: int(time.time() * 1_000_000)

FPS = 30


def to_frames(t):  # segundos -> frames inteiros
    """Segundos → frames inteiros."""
    return int(round(float(t) * FPS))


def frames_to_us(n):  # frames -> microssegundos
    """Frames → microssegundos (a unidade de tempo do CapCut)."""
    return int(round(n * 1_000_000 / FPS))


DEFAULT_FILLER = HERE.parent.parent / "assets" / "brand" / "background_filler.mp4"  # 20 s (fallback: várias cópias)
LONG_FILLER = (
    HERE.parent.parent / "assets" / "brand" / "background_filler_20min.mp4"
)  # 20 min (padrão: 1 segmento aparado)


def build_sections(spec, total_s):
    """Intervalos nomeados [(t0, t1, nome, item_idx|None)] cobrindo 0..total_s, p/ nomear os preenchimentos."""
    windows = spec.get("windows") or {}
    menu = float(spec.get("menu_duration", 3.7))
    categories = []
    order = sorted(windows.items(), key=lambda kv: kv[1][0])
    item_count = 0
    items = [k for k, v in order if v[2] == "item"]
    pos = 0.0
    for k, (a, b, type) in order:
        if a > pos + 1e-6:
            categories.append((pos, a, "PREENCHER_intro" if not categories else "PREENCHER_entre", None))
        if type == "item":
            item_count += 1
            categories.append((a, min(a + menu, b), f"PREENCHER_troca_{item_count:02d}", item_count))
            categories.append((min(a + menu, b), b, f"PREENCHER_item_{item_count:02d}", item_count))
        else:
            name = "PREENCHER_intro" if not categories else f"PREENCHER_{k}"
            categories.append((a, b, name, None))
        pos = b
    if total_s > pos + 1e-6:
        categories.append((pos, total_s, "PREENCHER_fim", None))
    if categories and not any(c[2] == "PREENCHER_intro" for c in categories):
        categories[0] = (categories[0][0], categories[0][1], "PREENCHER_intro", categories[0][3])
    if not categories:
        categories = [(0.0, total_s, "PREENCHER_intro", None)]
    if categories[-1][2] != "PREENCHER_fim" and not windows:
        categories[-1] = (categories[-1][0], categories[-1][1], "PREENCHER_fim", None)
    return categories, items


def probe(p):
    """Resolução e duração do vídeo (ffprobe)."""
    r = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height:format=duration",
            "-of",
            "json",
            str(p),
        ],
        capture_output=True,
        text=True,
    )
    d = json.loads(r.stdout or "{}")
    st = (d.get("streams") or [{}])[0]
    return (
        float((d.get("format") or {}).get("duration") or 0),
        int(st.get("width") or CANVAS_W),
        int(st.get("height") or CANVAS_H),
    )


def audio_duration(p):
    """Duração do áudio em segundos (ffprobe)."""
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
        capture_output=True,
        text=True,
    )
    return float(r.stdout.strip() or 0)


def mat_by_id(materials, mid):
    """Acha um material pelo id em qualquer lista de `materials` do draft; devolve `(lista, material)`."""
    for key, items in materials.items():
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict) and it.get("id") == mid:
                    return key, it
    return None, None


def clone_extras(refs, old_mats, out, speed=None):
    """Clona os materiais extras de um segmento (velocidade, canvas, som…) com ids novos, ajustando a velocidade."""
    new_ids = []
    for rid in refs or []:
        key, it = mat_by_id(old_mats, rid)
        if it is None:
            continue
        n = deepcopy(it)
        nid = uid()
        n["id"] = nid
        if key == "speeds" and speed is not None:
            n["speed"] = float(speed)  # mesmo valor do segmento (obrigatório)
        out.setdefault(key, []).append(n)
        new_ids.append(nid)
    return new_ids


def copy_media(src, dst):
    """Copia a mídia ORIGINAL (sem recodificar/proxy): clonefile no APFS, senão cópia normal; confere o tamanho."""
    _copy(src, dst)
    assert dst.stat().st_size == Path(src).stat().st_size, f"cópia incompleta: {src}"


def _copy(src, dst):
    """Copia a mídia para o draft sem ocupar espaço extra (clonefile do APFS); no modo de teste usa link simbólico."""
    if dst.exists() and dst.stat().st_size == Path(src).stat().st_size:
        return  # já copiado (retomável: o precopy_media.py copia em etapas quando o disco é lento)
    if os.environ.get("CAPCUT_TEST") == "1":
        os.symlink(os.path.abspath(src), dst)
        return
    if (
        subprocess.run(["cp", "-c", str(src), str(dst)], capture_output=True).returncode != 0
    ):  # clonefile (APFS), senão cópia normal
        shutil.copy2(src, dst)


def cover_scale(w, h):
    """Escala do CapCut p/ preencher 16:9 sem barras. Convenção: scale 1.0 = material 'contido' (fit) na tela; cobrir = razão entre os dois ajustes."""
    contain = min(CANVAS_W / w, CANVAS_H / h)
    cover = max(CANVAS_W / w, CANVAS_H / h)
    return round(cover / contain, 4)


def make_cover(spec, voice_dur, dest, tmp_dir):
    """Gera a capa do draft (frame de 640x360) a partir do frame pedido ou do início do primeiro clipe."""
    f = spec.get("cover_frame")
    if not f:
        overlay_src = spec.get("overlay")
        source = spec["clips"][0]["file"] if spec.get("clips") else overlay_src
        t = spec["clips"][0]["in"] + 1 if spec.get("clips") else 1
        f = str(tmp_dir / "capa_src.png")
        subprocess.run(["ffmpeg", "-y", "-ss", str(t), "-i", source, "-frames:v", "1", f], capture_output=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            f,
            "-vf",
            "scale=640:360:force_original_aspect_ratio=increase,crop=640:360",
            "-frames:v",
            "1",
            str(dest),
        ],
        capture_output=True,
    )
    if not dest.exists():
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=640x360:d=0.1",
                "-frames:v",
                "1",
                str(dest),
            ],
            capture_output=True,
        )


def build(spec, backup=True, force=False):
    """Monta o draft do CapCut a partir do spec: trilhas filler, clips, overlay, narração (+ marca) e registra o projeto."""
    capcut_running = subprocess.run(["pgrep", "-x", "CapCut"], capture_output=True).returncode == 0
    if capcut_running and not force:
        sys.exit("O CapCut está aberto (ele reescreve drafts abertos). Feche-o ou use --force.")
    name = spec["name"]
    voice = Path(spec["voice"])
    overlay = Path(spec["overlay"]) if spec.get("overlay") else (Path(spec["overlay_parts"][0]["file"]) if spec.get("overlay_parts") else None)  # partes sozinhas também contam como overlay
    assert voice.exists(), f"voz não encontrada: {voice}"
    project = DRAFTS / name
    if project.exists() and os.environ.get("CAPCUT_RESUME") == "1":
        pass  # projeto parcial (mídia já pré-copiada): reaproveita a pasta
    elif project.exists():
        if backup:
            backup = DRAFTS / f".backup_{name}_{time.strftime('%Y%m%d_%H%M%S')}"
            shutil.move(str(project), str(backup))
            print(f"[capcut] backup do draft anterior: {backup}")
        else:
            shutil.rmtree(project)
    if not (project / "draft_info.json").exists():
        shutil.copytree(TEMPLATE, project, dirs_exist_ok=True)  # também no RESUME (pasta só com media/)
    media_dir = project / "media"
    media_dir.mkdir(exist_ok=True)
    tmp_dir = Path("/tmp") / f"capcut_{uuid.uuid4().hex[:6]}"
    tmp_dir.mkdir()

    old_draft = json.loads((project / "draft_info.json").read_text())
    old_id = old_draft["id"]
    new_id = uid()
    now_us = now()
    v_tracks = [t for t in old_draft["tracks"] if t["type"] == "video"]
    a_track = next(t for t in old_draft["tracks"] if t["type"] == "audio")
    vseg_t = deepcopy(v_tracks[0]["segments"][0])
    oseg_t = deepcopy(v_tracks[1]["segments"][0])
    aseg_t = deepcopy(a_track["segments"][0])
    vmat_t = next(v for v in old_draft["materials"]["videos"] if v["id"] == vseg_t["material_id"])
    omat_t = next(v for v in old_draft["materials"]["videos"] if v["id"] == oseg_t["material_id"])
    amat_t = next(a for a in old_draft["materials"]["audios"] if a["id"] == aseg_t["material_id"])
    old_mats = old_draft["materials"]
    mats = deepcopy(old_mats)
    for k, v in list(mats.items()):
        if isinstance(v, list):
            mats[k] = []

    # ---- B-roll + PREENCHIMENTO (trilha principal contínua, sem buracos) ----
    voice_dur_us = us(audio_duration(voice))
    total_f = int(voice_dur_us * FPS // 1_000_000)  # voz inteira em frames
    # preenchimento: padrão = arquivo longo de 20 min (UM segmento aparado pela borda até a duração da narração; o arquivo inteiro fica no material,
    # então dá para puxar a borda no CapCut). Fallback: arquivo de 20 s em cópias sequenciais. Trocável via spec["preenchimento"].
    filler_p = Path(spec.get("filler") or (LONG_FILLER if LONG_FILLER.exists() else DEFAULT_FILLER))
    assert filler_p.exists(), f"vídeo de preenchimento não encontrado: {filler_p}"
    f_dur, fw, fh = probe(filler_p)
    f_frames = max(
        1, to_frames(f_dur) - (0 if f_dur > 120 else 1)
    )  # longo: usa todos os frames; curto: evita o último
    copy_media(filler_p, media_dir / filler_p.name)

    def new_video_seg(src_path, dest_name, file_dur, w, h, src_start_us, src_dur_us, tl_start_us, tl_dur_us, speed, mat_name):
        """Cria um segmento de vídeo novo (material + extras) apontando para o trecho da fonte e a posição na timeline."""
        mat = deepcopy(vmat_t)
        mid = uid()
        mat.update(
            {
                "id": mid,
                "duration": us(file_dur),
                "path": f"{PH}/media/{dest_name}",
                "material_name": mat_name,
                "width": w,
                "height": h,
                "has_audio": False,
                "type": "video",
            }
        )
        mats["videos"].append(mat)
        refs = clone_extras(vseg_t.get("extra_material_refs"), old_mats, mats, speed=speed)
        seg = deepcopy(vseg_t)
        seg["clip"] = deepcopy(seg.get("clip") or {})
        e = cover_scale(w, h)
        seg["clip"]["scale"] = {"x": e, "y": e}
        seg.update(
            {
                "id": uid(),
                "material_id": mid,
                "extra_material_refs": refs,
                "source_timerange": {"start": src_start_us, "duration": src_dur_us},
                "target_timerange": {"start": tl_start_us, "duration": tl_dur_us},
                "render_timerange": {"start": 0, "duration": 0},
                "volume": 0.0,
                "speed": speed,
                "render_index": 0,
                "track_render_index": 0,
            }
        )
        return seg

    timeline_clips = []  # (f0, f1, seg, summary)
    for c in sorted(spec.get("clips", []), key=lambda c: c["t_start"]):
        src = Path(c["file"])
        assert src.exists(), src
        copy_media(src, media_dir / src.name)
        file_dur, w, h = probe(src)
        speed = float(c.get("speed", 1.0))
        i0, i1 = float(c["in"]), float(c["out"])
        assert 0 <= i0 < i1 <= file_dur + 0.05, f"trecho fora do arquivo: {src.name} {i0}-{i1} (dur {file_dur:.1f})"
        f0 = to_frames(c["t_start"])
        nf = max(1, to_frames((i1 - i0) / speed))
        f1 = min(f0 + nf, total_f)
        tl_us = frames_to_us(f1 - f0)
        src_us = int(round(tl_us * speed))
        seg = new_video_seg(src, src.name, file_dur, w, h, us(i0), src_us, frames_to_us(f0), tl_us, speed, src.name)
        _z = next((float(v) for k, v in (spec.get("clip_zoom") or {}).items() if k in src.name), 1.0)
        if _z != 1.0:  # zoom extra do clipe (tira bordas/faixas escuras)
            _sc = seg["clip"]["scale"]["x"] * _z
            seg["clip"]["scale"] = {"x": _sc, "y": _sc}
        timeline_clips.append((f0, f1, seg, (c.get("item", ""), src.name, i0, i1, speed, f0 / FPS, (f1 - f0) / FPS)))
    timeline_clips.sort(key=lambda r: r[0])
    # arredondamento de quadros: clipes colados podem se sobrepor em 1-3 quadros -> apara o fim do anterior
    for _i in range(len(timeline_clips) - 1):
        _a, _b = timeline_clips[_i], timeline_clips[_i + 1]
        _ov = _a[1] - _b[0]
        if 0 < _ov <= 3 and _a[1] - _a[0] > _ov:
            _seg = _a[2]
            _seg["target_timerange"]["duration"] -= frames_to_us(_ov)
            _seg["source_timerange"]["duration"] = int(round(_seg["target_timerange"]["duration"] * _a[3][4]))
            _m = list(_a[3]); _m[6] = (_b[0] - _a[0]) / FPS
            timeline_clips[_i] = (_a[0], _b[0], _seg, tuple(_m))
    for a, b in zip(timeline_clips, timeline_clips[1:]):
        assert a[1] <= b[0], f"clipes sobrepostos na timeline: {a[3][1]} e {b[3][1]}"
    # lacunas -> preenchimento, quebrado por categoria (intro/troca/item/fim) para nomear
    categories, item_ids = build_sections(spec, total_f / FPS)
    categories_f = [(to_frames(a), to_frames(b), n, it) for a, b, n, it in categories]
    categories_f[-1] = (categories_f[-1][0], total_f, categories_f[-1][2], categories_f[-1][3])
    gaps = []
    cur = 0
    for f0, f1, _, _ in timeline_clips:
        if f0 > cur:
            gaps.append((cur, f0))
        cur = max(cur, f1)
    if cur < total_f:
        gaps.append((cur, total_f))
    # estatística dos vazios (clipes) por item — quem fica sem clipe = vazio na trilha 2 (o usuário põe vídeo na mão)
    filler_by_item = {}
    filler_total = 0
    for a_, b_ in gaps:
        for ca, cb, nm, it in categories_f:
            x, y = max(a_, ca), min(b_, cb)
            if y <= x:
                continue
            filler_total += y - x
            if it:
                filler_by_item[it] = filler_by_item.get(it, 0) + (y - x) / FPS
    # TRILHA 1 (base): preenchimento contínuo cobrindo 100% da narração, cópias em sequência, última recortada
    filler_segs = []
    cursor = 0
    while cursor < total_f:
        n = min(f_frames, total_f - cursor)
        filler_segs.append(
            (
                cursor,
                cursor + n,
                new_video_seg(
                    filler_p, filler_p.name, f_dur, fw, fh, 0, frames_to_us(n), frames_to_us(cursor), frames_to_us(n), 1.0, "FILLER"
                ),
            )
        )
        cursor += n
    pos = 0
    for _, _, sg in filler_segs:
        sg["target_timerange"]["start"] = pos
        pos += sg["target_timerange"]["duration"]
    assert abs(pos - frames_to_us(total_f)) <= 2, "preenchimento não cobre a narração"
    # TRILHA 2: clipes nas posições exatas (quantizadas), com buracos
    segs = [r[2] for r in timeline_clips]
    summary = [r[3] for r in timeline_clips]

    # ---- voz ----
    copy_media(voice, media_dir / "voice_narration.wav")
    aud = deepcopy(amat_t)
    aid = uid()
    aud.update(
        {
            "id": aid,
            "duration": voice_dur_us,
            "path": f"{PH}/media/voice_narration.wav",
            "name": "voice_narration.wav",
            "type": "extract_music",
        }
    )
    mats["audios"].append(aud)
    arefs = clone_extras(aseg_t.get("extra_material_refs"), old_mats, mats)
    aseg = deepcopy(aseg_t)
    aseg.update(
        {
            "id": uid(),
            "material_id": aid,
            "extra_material_refs": arefs,
            "source_timerange": {"start": 0, "duration": voice_dur_us},
            "target_timerange": {"start": 0, "duration": voice_dur_us},
            "volume": 1.0,
        }
    )

    # ---- overlay (2ª trilha de vídeo, por cima) ----
    tracks = [
        {
            **deepcopy(v_tracks[0]),
            "id": uid(),
            "name": "filler",
            "segments": [x[2] for x in filler_segs],
        },
        {**deepcopy(v_tracks[0]), "id": uid(), "name": "clips", "segments": segs},
    ]
    for i_t, t_ in enumerate(tracks):
        for sg in t_["segments"]:
            sg["track_render_index"] = i_t
            sg["render_index"] = i_t
    if overlay:
        # overlay em UMA ou VÁRIAS partes (spec["overlay_parts"] = [{"file","start","duration"}], contíguas): várias partes evitam concatenar GBs
        # quando o disco é lento (VM); cada janela do overlay é dividida nas fronteiras das partes.
        parts = spec.get("overlay_parts") or []
        if not parts:
            d_ov, w, h = probe(overlay)
            parts = [{"file": str(overlay), "start": 0.0, "duration": d_ov}]
        ov_files = []
        for part in parts:
            pf = Path(part["file"])
            d_p, w, h = probe(pf)
            copy_media(pf, media_dir / pf.name)
            mat = deepcopy(omat_t)
            mid = uid()
            mat.update({"id": mid, "duration": us(d_p), "path": f"{PH}/media/{pf.name}", "material_name": pf.name,
                        "width": w, "height": h, "has_audio": False, "type": "video"})
            mats["videos"].append(mat)
            ov_files.append((mid, float(part["start"]), float(part["start"]) + float(part["duration"])))
        d_ov = ov_files[-1][2]
        overlay_windows = spec.get("overlay_segments") or [[0, min(d_ov, voice_dur_us / 1e6)]]
        ov_segs = []
        for s0, s1 in overlay_windows:
            for mid, ps, pe in ov_files:
                a0, a1 = max(s0, ps), min(s1, pe)
                f0, f1 = to_frames(a0), min(to_frames(a1), total_f)
                if f1 - f0 < 1:
                    continue
                fp = to_frames(ps)
                refs = clone_extras(oseg_t.get("extra_material_refs"), old_mats, mats, speed=1.0)
                seg = deepcopy(oseg_t)
                seg["clip"] = deepcopy(seg.get("clip") or {})
                seg["clip"]["scale"] = {"x": 1.0, "y": 1.0}
                seg.update(
                    {
                        "id": uid(),
                        "material_id": mid,
                        "extra_material_refs": refs,
                        "source_timerange": {"start": frames_to_us(f0 - fp), "duration": frames_to_us(f1 - f0)},
                        "target_timerange": {"start": frames_to_us(f0), "duration": frames_to_us(f1 - f0)},
                        "render_timerange": {"start": 0, "duration": 0},
                        "volume": 0.0,
                        "speed": 1.0,
                        "track_render_index": 2,
                        "render_index": 2,
                    }
                )
                ov_segs.append(seg)
        tracks.append({**deepcopy(v_tracks[1]), "id": uid(), "name": "overlay", "segments": ov_segs})
    tracks.append({**deepcopy(a_track), "id": uid(), "name": "narration", "segments": [aseg]})

    # ---- marca (música, avatar, propaganda após o gancho, vinheta final) — só se o spec pedir e o pacote privado existir ----
    meta_path = project / "draft_meta_info.json"
    meta = json.loads(meta_path.read_text())
    brand_spec = spec.get("brand")
    brand_total = None
    if brand_spec:
        brand_pack = brand.load(brand_spec.get("pack") or brand.DEFAULT_PACK)
        if brand_pack is None:
            print(
                "[capcut] AVISO: spec pede 'marca' mas o pacote privado não existe (rode extract_brand_pack.py); projeto sem marca"
            )
        else:
            custom = None
            if brand_spec.get("promo_t") is not None and brand_spec.get("custom_promo"):
                cp = brand_spec["custom_promo"]
                cv, cw, ch = Path(cp["video"]), None, None
                cd, cw, ch = probe(cv)
                copy_media(cv, media_dir / cv.name)
                p_us = us(cd)
                vseg = new_video_seg(cv, cv.name, cd, cw, ch, 0, p_us, us(brand_spec["promo_t"]), p_us, 1.0, cv.name)
                ca = Path(cp["audio"])
                copy_media(ca, media_dir / ca.name)
                a_us = us(audio_duration(ca))
                amat = deepcopy(amat_t)
                amid = uid()
                amat.update({"id": amid, "duration": a_us, "path": f"{PH}/media/{ca.name}", "name": ca.name, "type": "extract_music"})
                mats["audios"].append(amat)
                aseg2 = deepcopy(aseg_t)
                aseg2.update({"id": uid(), "material_id": amid, "extra_material_refs": clone_extras(aseg_t.get("extra_material_refs"), old_mats, mats),
                              "source_timerange": {"start": 0, "duration": min(a_us, p_us)}, "volume": 1.0})
                custom = {"dur_us": p_us, "video_seg": vseg, "audio_seg": aseg2}
            tracks, brand_total = brand.apply(
                brand_pack,
                tracks,
                mats,
                project,
                meta,
                voice_dur_us,
                us(brand_spec["promo_t"]) if brand_spec.get("promo_t") is not None else None,
                us(brand_spec.get("promo_resume", brand_spec["promo_t"])) if brand_spec.get("promo_t") is not None else None,
                us(brand_spec.get("final_before_end", 6.9)),
                custom_promo=custom,
            )
            _pp = brand_spec.get("promo_t")
            print(
                "[capcut] marca aplicada: "
                + (f"propaganda em {_pp:.1f}s (tudo depois desloca), " if _pp is not None else "SEM propaganda, ")
                + f"música + avatar + vinheta final; duração total {brand_total / 1e6:.1f}s"
            )

    # EFEITOS SONOROS em trilha SEPARADA ("SFX"): o usuário baixa/ajusta o volume à mão; depois a skill lê os tempos no rascunho
    sfx_spec = spec.get("sfx")
    if sfx_spec and Path(sfx_spec["file"]).exists() and (sfx_spec.get("shifted") or not (brand_spec and brand_spec.get("promo_t") is not None)):
        sf = Path(sfx_spec["file"])
        copy_media(sf, media_dir / sf.name)
        s_us = us(audio_duration(sf))
        smat = deepcopy(amat_t)
        smid = uid()
        smat.update({"id": smid, "duration": s_us, "path": f"{PH}/media/{sf.name}", "name": sf.name, "type": "extract_music"})
        mats["audios"].append(smat)
        sseg = deepcopy(aseg_t)
        sseg.update({"id": uid(), "material_id": smid, "extra_material_refs": clone_extras(aseg_t.get("extra_material_refs"), old_mats, mats),
                     "target_timerange": {"start": 0, "duration": s_us}, "source_timerange": {"start": 0, "duration": s_us},
                     "volume": float(sfx_spec.get("volume", 0.5))})
        tracks.append({**deepcopy(a_track), "id": uid(), "name": "SFX", "segments": [sseg]})
        print(f"[capcut] trilha SFX separada: {sf.name} ({s_us / 1e6:.1f}s, volume {sseg['volume']})")

    total = brand_total or max(
        voice_dur_us, max((s["target_timerange"]["start"] + s["target_timerange"]["duration"] for s in segs), default=0)
    )
    info = deepcopy(old_draft)
    info.update(
        {
            "id": new_id,
            "name": name,
            "duration": total,
            "create_time": now_us,
            "update_time": now_us,
            "materials": mats,
            "tracks": tracks,
        }
    )
    payload = json.dumps(info, ensure_ascii=False, separators=(",", ":"))
    for n in ("draft_info.json", "draft_info.json.bak", "draft_content.json", "template-2.tmp"):
        (project / n).write_text(payload)

    # ---- capa + timelines ----
    make_cover(spec, voice_dur_us / 1e6, project / "draft_cover.jpg", tmp_dir)
    tl_root = project / "Timelines"
    old_tl = tl_root / old_id
    new_tl = tl_root / new_id
    if old_tl.exists():
        old_tl.rename(new_tl)
    else:
        dirs = [d for d in tl_root.iterdir() if d.is_dir()]
        (dirs[0].rename(new_tl) if dirs else new_tl.mkdir(parents=True))
    for n in ("draft_info.json", "draft_info.json.bak", "template-2.tmp"):
        (new_tl / n).write_text(payload)
    shutil.copy2(project / "draft_cover.jpg", new_tl / "draft_cover.jpg")
    pj_path = tl_root / "project.json"
    pj = json.loads(pj_path.read_text()) if pj_path.exists() else {}
    pj.update(
        {
            "create_time": now_us,
            "id": uid(),
            "main_timeline_id": new_id,
            "timelines": [
                {
                    "create_time": now_us,
                    "id": new_id,
                    "is_marked_delete": False,
                    "name": "Linha do tempo 01",
                    "update_time": now_us,
                }
            ],
            "update_time": now_us,
            "version": pj.get("version", 0),
        }
    )
    pj.setdefault(
        "config",
        {
            "color_space": -1,
            "mixed_track_mode_on": False,
            "render_index_track_mode_on": False,
            "use_float_render": False,
        },
    )
    pj_path.write_text(json.dumps(pj, ensure_ascii=False, separators=(",", ":")))
    (tl_root / "project.json.bak").write_text(pj_path.read_text())
    (project / "timeline_layout.json").write_text(
        json.dumps(
            {
                "dockItems": [
                    {
                        "dockIndex": 0,
                        "ratio": 1,
                        "timelineIds": [new_id],
                        "timelineNames": ["Linha do tempo 01"],
                    }
                ]
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
    )
    meta.update(
        {
            "draft_id": new_id,
            "draft_name": name,
            "draft_fold_path": f"{ROOT_STR}/{project.name}",
            "draft_root_path": ROOT_STR,
            "draft_cover": "draft_cover.jpg",
            "tm_draft_create": now_us,
            "tm_draft_modified": now_us,
            "tm_draft_removed": 0,
            "tm_duration": total,
        }
    )
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")))

    # ---- root_meta_info (lista de projetos do CapCut) ----
    root_path = DRAFTS / "root_meta_info.json"
    if not root_path.exists() and os.environ.get("CAPCUT_TEST") == "1":
        root_path.write_text(json.dumps({"all_draft_store": [], "draft_ids": []}))
    shutil.copy2(root_path, DRAFTS / f"root_meta_info.json.bak_{time.strftime('%Y%m%d_%H%M%S')}")
    root = json.loads(root_path.read_text())
    store = root.get("all_draft_store") or []
    store = [
        e
        for e in store
        if e.get("draft_name") != name
        and not str(e.get("draft_fold_path", "")).rstrip("/").endswith("/" + name)
    ]
    base = next(
        (deepcopy(e) for e in root.get("all_draft_store") or [] if e.get("draft_name") in BASE_NAMES), None
    ) or (deepcopy(store[0]) if store else {})
    msize = sum(f.stat().st_size for f in media_dir.rglob("*") if f.is_file())
    base.update(
        {
            "draft_id": new_id,
            "draft_name": name,
            "draft_fold_path": f"{ROOT_STR}/{project.name}",
            "draft_root_path": ROOT_STR,
            "draft_json_file": f"{ROOT_STR}/{project.name}/draft_info.json",
            "draft_cover": f"{ROOT_STR}/{project.name}/draft_cover.jpg",
            "tm_draft_create": now_us,
            "tm_draft_modified": now_us,
            "tm_draft_removed": 0,
            "tm_duration": total,
            "draft_timeline_materials_size": msize,
            "draft_is_invisible": False,
            "streaming_edit_draft_ready": True,
        }
    )
    store.insert(0, base)
    root["all_draft_store"] = store
    if isinstance(root.get("draft_ids"), list):
        root["draft_ids"] = [new_id] + [i for i in root["draft_ids"] if i != new_id]
    root_path.write_text(json.dumps(root, ensure_ascii=False, separators=(",", ":")))
    shutil.rmtree(tmp_dir, ignore_errors=True)

    print(
        f"[capcut] OK «{name}» · {total/1e6:.1f}s · {len(timeline_clips)} clipes de B-roll (trilha 2, com buracos) + base de preenchimento contínua ({len(filler_segs)} segmento(s), {filler_total/FPS:.1f}s de vazios na trilha 2) · overlay: {'sim' if overlay else 'não'} · {project}"
    )
    for it, f, a, b, v, t0, dd in summary:
        print(f"   {t0:7.1f}s  {dd:5.1f}s  {v}x  {f} [{a:.1f}-{b:.1f}]  {it}")
    # tabela final: item | tem B-roll? | arquivos/trechos/velocidade | segundos de preenchimento
    table = [
        "| item | tem B-roll? | arquivos / trechos / velocidade | vazio na trilha de clipes (s) |",
        "|---|---|---|---|",
    ]
    windows = spec.get("windows") or {}
    item_keys = [k for k, v in sorted(windows.items(), key=lambda kv: kv[1][0]) if v[2] == "item"]
    by_item = {}
    for it, f, a, b, v, t0, dd in summary:
        by_item.setdefault(it, []).append(f"{f} [{a:.1f}–{b:.1f}] {v}x")
    for n, k in enumerate(item_keys or sorted(by_item), 1):
        table.append(
            f"| {n:02d} {k} | {'sim' if k in by_item else 'NÃO (vazio: colocar vídeo)'} | {'; '.join(by_item.get(k, [])) or '—'} | {filler_by_item.get(n, 0):.1f} |"
        )
    other = filler_total / FPS - sum(filler_by_item.values())
    table.append(f"| intro/seções/conclusão | — | — | {other:.1f} |")
    print("\n".join(table))
    (project / "SUMMARY_BROLL.md").write_text("\n".join(table) + "\n")
    return project


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--no-backup", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    build(json.load(open(args.spec)), backup=not args.no_backup, force=args.force)
