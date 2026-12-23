#!/usr/bin/env python3
"""TESTE: a MARCA (música, avatar, propaganda, vinheta final) foi aplicada corretamente no draft do CapCut?
Monta o draft numa pasta TEMPORÁRIA (nada é escrito nos seus projetos) e confere:
   M1 integridade: todo material_id / extra_material_refs existe e não há IDs repetidos entre materiais
   M2 trilhas na ordem  preenchimento · clipes · overlay · avatar · final · narracao · musica
   M3 música cobre 0..fim sem buracos e termina junto com o vídeo
   M4 avatar presente o tempo todo, inclusive na propaganda, e ausente na vinheta final
   M5 propaganda (vídeo + áudio) começa no instante pedido e tem a duração do pacote; nada do overlay/B-roll/narração sobrepõe a propaganda
   M6 vinheta final nos últimos segundos, por cima do B-roll; B-roll e preenchimento chegam até o fim
   M7 nenhuma trilha tem segmentos sobrepostos
   M8 áudio da propaganda como arquivo comum em media/ (legível), nunca o .m4a cifrado de Resources/combination
Rode em animacao/ (precisa de plan.json com promo_t, capcut_spec.json e o pacote privado). Sai 1 se algo falhar.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CAP = Path(__file__).resolve().parent.parent / "capcut"
source_spec = Path("capcut_spec.json")
assert source_spec.exists(), "rode `spec_from_plan.py` antes (capcut_spec.json) dentro de animacao/"
spec = json.load(open(source_spec))
assert spec.get("brand"), "spec sem 'brand': defina PROMO_AFTER no plan_data.py (e extraia o pacote)"
tmp = Path(tempfile.mkdtemp(prefix="cc_brand_"))
drafts = tmp / "drafts"
drafts.mkdir()
spec["brand"].pop("custom_promo", None)  # este teste cobre a propaganda PADRÃO da marca; o anúncio próprio (custom_promo) é conferido à parte
spec["name"] = "TESTE marca"
json.dump(spec, open(tmp / "spec.json", "w"))
env = dict(os.environ, CAPCUT_DRAFTS_DIR=str(drafts), CAPCUT_TEST="1")
r = subprocess.run(
    [sys.executable, str(CAP / "build_draft.py"), str(tmp / "spec.json"), "--force"],
    capture_output=True,
    text=True,
    env=env,
)
assert r.returncode == 0, r.stdout[-1200:] + r.stderr[-1200:]
info = json.load(open(drafts / "TESTE marca" / "draft_info.json"))
total = info["duration"] / 1e6
errors = []

# M1 integridade
ids = {}
for material_list, items in info["materials"].items():
    if isinstance(items, list):
        for m in items:
            if isinstance(m, dict) and "id" in m:
                if m["id"] in ids:
                    errors.append(f"M1: id repetido {m['id'][:8]} em {material_list}/{ids[m['id']]}")
                ids[m["id"]] = material_list
for t in info["tracks"]:
    for s in t["segments"]:
        for ref in [s["material_id"]] + s.get("extra_material_refs", []):
            if ref not in ids:
                errors.append(f"M1: referência inexistente {ref[:8]} na trilha {t.get('name')}")

# M8 áudio da propaganda: arquivo COMUM em media/ e legível (o do pacote é cifrado: no projeto novo dava "Formato de mídia incompatível")
for m in info["materials"].get("audios", []):
    if "Resources/combination/" in (m.get("path") or ""):
        errors.append(f"M8: áudio ainda aponta para Resources/combination (cifrado): {m['path'][-60:]}")
promo_audio = drafts / "TESTE marca" / "media" / "promo_audio.m4a"
if not promo_audio.exists():
    errors.append("M8: media/promo_audio.m4a não foi criado")
else:
    _p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(promo_audio)], capture_output=True, text=True)
    try:
        if float(_p.stdout.strip()) < 5:
            errors.append(f"M8: promo_audio.m4a com duração suspeita ({_p.stdout.strip()}s)")
    except ValueError:
        errors.append("M8: promo_audio.m4a ilegível pelo ffprobe (formato incompatível)")

# M2 ordem das trilhas
names = [t.get("name") for t in info["tracks"]]
expected = ["filler", "clips", "overlay", "avatar", "final", "narration", "music"]
if names != expected:
    errors.append(f"M2: ordem das trilhas {names} != {expected}")
tracks_by_name = {t["name"]: t for t in info["tracks"]}
segments = lambda n: sorted(
    [
        (
            s["target_timerange"]["start"] / 1e6,
            (s["target_timerange"]["start"] + s["target_timerange"]["duration"]) / 1e6,
            s,
        )
        for s in tracks_by_name[n]["segments"]
    ],
    key=lambda x: x[0],
)

# M7 sobreposição por trilha
for n in expected:
    s = segments(n)
    for (a0, a1, _), (b0, b1, _) in zip(s, s[1:]):
        if b0 < a1 - 0.034 and n not in ("narration",):
            errors.append(f"M7: trilha {n} tem sobreposição {a0:.2f}-{a1:.2f} × {b0:.2f}-{b1:.2f}")

# M3 música
music = segments("music")
if abs(music[0][0]) > 0.034:
    errors.append("M3: música não começa em 0")
for (a0, a1, _), (b0, b1, _) in zip(music, music[1:]):
    if abs(b0 - a1) > 0.034:
        errors.append(f"M3: buraco/sobreposição na música {a1:.2f}→{b0:.2f}")
if abs(music[-1][1] - total) > 0.1:
    errors.append(f"M3: música termina em {music[-1][1]:.2f}s, vídeo em {total:.2f}s")

# M5 propaganda
promo_time = spec["brand"]["promo_t"]
resume_time = spec["brand"].get("promo_resume", promo_time)
promo_video_clips = [
    x
    for x in segments("clips")
    if "predefin" in json.dumps(x[2].get("extra_material_refs", [])) or abs(x[0] - promo_time) < 0.05
]
promo_video_clips = [x for x in segments("clips") if abs(x[0] - promo_time) < 0.05]
if not promo_video_clips:
    errors.append(f"M5: propaganda (vídeo) não começa em {promo_time}s")
    promo_duration = 0
else:
    promo_duration = promo_video_clips[0][1] - promo_video_clips[0][0]
if not any(abs(x[0] - promo_time) < 0.05 for x in segments("narration")):
    errors.append("M5: áudio da propaganda não começa em T")
for n in ("clips", "overlay"):
    for a0, a1, s in segments(n):
        if abs(a0 - promo_time) < 0.05 and n == "clips":
            continue
        if a0 < promo_time + promo_duration - 0.034 and a1 > promo_time + 0.034:
            errors.append(f"M5: {n} {a0:.2f}-{a1:.2f} SOBRE a propaganda ({promo_time:.1f}-{promo_time + promo_duration:.1f})")
after = [
    x
    for x in segments("narration")
    if x[0] >= promo_time + promo_duration - 0.05
    and "extract_music" in json.dumps(x[2].get("extra_material_refs", []))
    or x[0] >= promo_time + promo_duration - 0.05
]
if after:
    src_start = after[0][2]["source_timerange"]["start"] / 1e6
    if abs(src_start - resume_time) > 0.1:
        errors.append(
            f"M5: a narração retoma da fonte em {src_start:.2f}s, esperado {resume_time:.2f}s (o silêncio {promo_time:.1f}-{resume_time:.1f}s deve ser removido)"
        )
for a0, a1, s in segments("narration"):
    if a0 < promo_time + promo_duration - 0.034 and a1 > promo_time + 0.034 and abs(a0 - promo_time) > 0.05:
        errors.append(f"M5: narração {a0:.2f}-{a1:.2f} sobre a propaganda")


def merge_touching(pieces):
    """Junta segmentos que se encostam: o avatar pode ser um só ou vários em sequência.

    Args:
        pieces (list): Segmentos em ordem.

    Returns:
        list: Os segmentos unidos.
    """
    joined = []
    for start, end, _ in pieces:
        if joined and start <= joined[-1][1] + 0.034:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])
    return joined


# M4/M6 avatar e vinheta final
other_name = segments("final")
if len(other_name) != 1 or other_name[0][1] < total - 0.1:
    errors.append(
        f"M6: vinheta final deveria terminar com o vídeo ({other_name[0][1] if other_name else None} vs {total:.2f})"
    )
else:
    f0, f1, _ = other_name[0]
    for a0, a1, _ in segments("avatar"):
        if a1 > f0 + 0.034:
            errors.append(f"M4: avatar {a0:.2f}-{a1:.2f} aparece na vinheta final ({f0:.1f}s)")
    avatar = segments("avatar")
    if promo_duration and not any(a0 <= promo_time + 0.034 and a1 >= promo_time + promo_duration - 0.034 for a0, a1 in merge_touching(avatar)):
        errors.append("M4: avatar some durante a propaganda")
    if abs(avatar[0][0]) > 0.034 or abs(avatar[-1][1] - f0) > 0.1:
        errors.append(
            f"M4: avatar deve ir de 0 até o início da vinheta ({f0:.1f}s): {[(round(a, 1), round(b, 1)) for a, b, _ in avatar]}"
        )
    # B-roll chega até o fim por baixo da vinheta
    clips = [x for x in segments("clips") if abs(x[0] - promo_time) > 0.05]
    _webdoc = json.load(open("plan.json")).get("video_kind") in ("webdoc_broll", "webdoc_rounds") if os.path.exists("plan.json") else False
    # webdoc: o fim do vídeo costuma ser animação/vazio (sem B-roll); só o preenchimento precisa chegar ao fim
    if not _webdoc and (not clips or clips[-1][1] < total - 0.1):
        errors.append(
            f"M6: B-roll termina em {clips[-1][1] if clips else None}, o vídeo em {total:.2f}s (B-roll precisa ir até o fim)"
        )
filler = segments("filler")
if filler[-1][1] < total - 0.1:
    errors.append("M6: preenchimento não chega ao fim")
shutil.rmtree(tmp, ignore_errors=True)
print(f"trilhas {names} · total {total:.1f}s · propaganda em {promo_time:.1f}s ({promo_duration:.1f}s)")
if errors:
    print("FALHOU:")
    [print("  -", e) for e in errors[:40]]
    sys.exit(1)
print("OK: marca aplicada (música/avatar/propaganda/vinheta) sem sobreposições nem buracos")
