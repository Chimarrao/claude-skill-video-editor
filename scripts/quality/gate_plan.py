#!/usr/bin/env python3
"""QUALITY GATE 1 (estático): confere os JSONs gerados pelo plan.py contra cada defeito que o usuário já reprovou.
Roda em animacao/ depois de `plan.py`. Sai com 1 se houver ERRO; AVISO pede olhar a folha de contato (gate_frames.py).

 P1 ritmo        itens de um grafo entram a >= ITEM_GAP s; no gancho (35 s) no máx. ~0,55 entradas/s
 P2 setas        ligação única/≤2 ramos = reta e alinhada; a seta não corta rótulo/ícone (geometry.py); rótulos não se sobrepõem
 P3 enumerações  itens sem ligações = fileira lado a lado (mesmo y), nunca coluna
 P4 linha do tempo  proibida na abertura (< 120 s) salvo ALLOW_TIMELINE_INTRO=True; marcos precisam de âncora falada
 P5 imagens      rótulo que cita um assunto do catálogo (BeOS, NeXTSTEP, Windows XP…) com ícone genérico = ERRO: use a logo/foto
 P6 janelas vazias  trecho > 4 s sem animação NEM clipe (só fundo + fala) = ERRO (abertura inclusa), exceto `Empty` declarado
 P7 rótulos      <= 26 caracteres, primeira letra maiúscula, sem rótulo repetido no mesmo grafo
 P8 clipes       dois clipes nunca repetem o mesmo trecho do mesmo vídeo-fonte, nem se sobrepõem na linha do tempo
 P9 título×grafo item de grafo NUNCA entra enquanto um título cobre o palco (o resto escurece: os itens "aparecem do nada" depois)
 P11 legendas    legenda (rótulo) de B-roll nunca entra < 1,5 s depois de uma animação sair, nem a legenda some e volta (pisca-pisca)
 P12 sem aspas   rótulo/título sem crase, aspas ou apóstrofo em volta de nome técnico (X11, apps, comandos aparecem escritos, sem aspas)
 P13 sincronia   logo/rótulo ancorado numa palavra que não é a falada (ex.: Zorin ancorado em "senão"); item precisa ficar ≥ 1,5 s completo
 P14 final       nenhuma animação/legenda entra nos últimos `final_before_end` s (a vinheta final cobre; o usuário cortou "legenda do nada" no fim)
 P10 quadro      ícone ou RÓTULO a < 60 px da borda do quadro ou dentro da zona do avatar (canto inferior direito), já com ampliação/deslocamento
Grava qa/gate_plan.json. Uso: python gate_plan.py [--gap 0.9] [--allow-empty id1,id2]
"""

import argparse, json, os, re, sys
from pathlib import Path

cwd = Path.cwd()
ap = argparse.ArgumentParser()
ap.add_argument("--gap", type=float, default=None, help="intervalo mínimo entre itens (padrão: ITEM_GAP do plan_data ou 0,9)")
ap.add_argument("--allow-empty", default="", help="ids de cenas que podem ficar sem nada na tela (ex.: Empty declarado de propósito)")
ap.add_argument("--hook-seconds", type=float, default=35.0)
args = ap.parse_args()
assert (cwd / "plan.json").exists() and (cwd / "src/scenes/scenes.json").exists(), "rode dentro de animacao/ depois do plan.py"
sys.path.insert(0, str(cwd))
import geometry  # noqa: E402  (copiado do template para o projeto)

J = lambda p: json.load(open(cwd / p))
plan, scenes, meta = J("plan.json"), J("src/scenes/scenes.json"), J("src/scenes/scene1.meta")
broll = J("src/scenes/broll.json") if (cwd / "src/scenes/broll.json").exists() else []
src = (cwd / "plan_data.py").read_text(encoding="utf8") if (cwd / "plan_data.py").exists() else ""


def flag(project_name, default):
    """Valor de uma constante de plan_data.py lido do código, ou o padrão."""
    m = re.search(rf"^{project_name}\s*=\s*([^\s#]+)", src, re.M)
    return m.group(1) if m else default


GAP = args.gap if args.gap is not None else float(flag("ITEM_GAP", "0.9"))
ALLOW_TL = str(flag("ALLOW_TIMELINE_INTRO", "False")) == "True"
events = {e["name"]: e["targetTime"] for e in meta["timeEvents"]}
errors, warns = [], []
fail_check = lambda c, m: errors.append(f"{c}: {m}")
warn = lambda c, m: warns.append(f"{c}: {m}")

# ---------- catálogo (sugestões de imagem) ----------
ROOT = Path(__file__).resolve().parents[2]
catalog = {}
cat_path = ROOT / "database" / "image_catalog.json"
if cat_path.exists():
    catalog = json.load(open(cat_path, encoding="utf8")).get("images", {})
public = json.load(open(ROOT / "images" / "public" / "catalog.json", encoding="utf8"))
assets = {"logo_" + alias for alias, target in public["aliases"].items() if target.startswith("logos/")}
subjects = {}  # slug -> melhor nome de arquivo de logo/foto
for name, v in catalog.items():
    if v.get("quality", "ok") == "ok":  # só sugere imagem verificada (check/low ficam de fora)
        subjects.setdefault(v["subject"], []).append(name)
for a in assets:
    if a.startswith(("logo_", "foto_")):
        subjects.setdefault(a.split("_", 1)[1], []).append(a)


def norm(s):
    """Palavras do texto, sem pontuação e em minúsculas."""
    return re.sub(r"[^a-z0-9 ]+", " ", s.lower()).split()


def suggestion(label):
    """Assunto do catálogo citado no rótulo (todas as palavras do slug presentes), com a melhor imagem sugerida."""
    toks = set(norm(label))
    best_options = []
    for slug, files in subjects.items():
        filter_parts = [p for p in slug.split("_") if p]
        if len(filter_parts) == 0 or (len(filter_parts) == 1 and len(filter_parts[0]) < 3):
            continue
        if all(p in toks for p in filter_parts):
            pref = sorted(files, key=lambda n: (not n.startswith(("logo_", "foto_")), len(n)))
            best_options.append((len(filter_parts), slug, pref[0]))
    return max(best_options)[2] if best_options else None


# ---------- grafos (cenas G e peças Graph dentro de item/section) ----------
def iter_graphs():
    """Todos os grafos: (cena, itens, ligações, eventos, (zoom, dx, dy))."""
    for c in scenes:
        if c["kind"] == "graph":
            yield c["id"], c["items"], c["edges"], None, (1.0, 0.0, 0.0)
        for p in c.get("pieces", []):
            if p["kind"] == "graph":
                pr = p["props"]
                yield c["id"] + "/graph", pr["items"], pr["edges"], pr.get("events"), (pr.get("zoom", 1.0), pr.get("dx", 0.0), pr.get("dy", 0.0))


for gid, items, edges, evs, (zoom, gdx, gdy) in iter_graphs():
    base = gid.split("/")[0]
    # P10 quadro: nada (ícone nem rótulo) na borda ou na zona do avatar
    for pb in geometry.frame_problems(items, zoom, gdx, gdy):
        fail_check("P10 quadro", f"[{gid}] {pb}")
    # P2 geometria
    for pb in geometry.problems(items, edges):
        fail_check("P2 setas", f"[{gid}] {pb}")
    kids, parent_ids = {}, {}
    for e in edges:
        kids.setdefault(e["src"], []).append(e["dst"])
        parent_ids.setdefault(e["dst"], []).append(e["src"])
    for e in edges:
        a, b = items[e["src"]], items[e["dst"]]
        side_name = "x" if e["sides"][0] in ("bottom", "top") else "y"
        deviation = abs(a[side_name] - b[side_name])
        if len(kids[e["src"]]) == 1 and len(parent_ids[e["dst"]]) == 1:
            if e["style"] != "straight" or deviation > 8:
                fail_check("P2 setas", f"[{gid}] ligação única {e['src'] + 1}→{e['dst'] + 1} não é reta/alinhada (estilo {e['style']}, desvio {deviation:.0f}px)")
        elif len(kids[e["src"]]) <= 2 and e["style"] != "straight":
            fail_check("P2 setas", f"[{gid}] {e['src'] + 1}→{e['dst'] + 1}: até 2 ramos devem ser retos")
    # P3 enumeração em fileira
    if not edges and len([i for i in items if i.get("img")]) >= 3:
        ys = [i["y"] for i in items if i.get("img") and not i.get("beat") == "x"]
        if max(ys) - min(ys) > 8:
            fail_check("P3 enumeração", f"[{gid}] {len(ys)} itens sem ligações em coluna/desalinhados (y varia {max(ys) - min(ys):.0f}px): deve ser fileira lado a lado")
    # P5 imagens do catálogo
    for k, it in enumerate(items):
        lab = it.get("label") or ""
        if str(it.get("img", "")).startswith("ic-") and lab:
            sug = suggestion(lab)
            if sug:
                fail_check("P5 imagens", f"[{gid}] item {k + 1} '{lab}' usa ícone genérico, mas há imagem no catálogo: {sug} (Item('{sug}', plate=True…))")
        # P7 rótulos
        if lab and len(lab) > 26:
            fail_check("P7 rótulos", f"[{gid}] '{lab}' > 26 caracteres")
    labs = [i.get("label") for i in items if i.get("label")]
    if len(labs) != len(set(labs)):
        warn("P7 rótulos", f"[{gid}] rótulo repetido no mesmo grafo")
    # P1 ritmo (por evento do item)
    time_cuts = []
    if evs:
        time_cuts = sorted({round(events[e], 2) for e in evs if e and e in events})
    else:
        beats = sorted({i["beat"] for i in items if i.get("beat")})
        time_cuts = sorted({round(events.get(f"{base}-{b}", 0), 2) for b in beats if f"{base}-{b}" in events})
    for a, b in zip(time_cuts, time_cuts[1:]):
        if b - a < GAP - 0.06:
            fail_check("P1 ritmo", f"[{gid}] itens a {b - a:.2f}s um do outro ({a:.1f}→{b:.1f}s; mínimo {GAP}s)")

# P1 densidade do gancho
reveals = sorted({round(t, 1) for n, t in events.items() if re.search(r"-g\d+_|-b\d+$", n) and t < args.hook_seconds})
if len(reveals) / args.hook_seconds > 0.55:
    fail_check("P1 ritmo", f"gancho com {len(reveals)} entradas em {args.hook_seconds:.0f}s ({len(reveals) / args.hook_seconds:.2f}/s > 0,55/s): reduza ou espace as animações")

# P4 linha do tempo
for c in scenes:
    if c["kind"] == "timeline":
        t0 = plan["windows"].get(c["id"], [0])[0]
        if t0 < 120 and not ALLOW_TL:
            fail_check("P4 linha do tempo", f"[{c['id']}] linha do tempo na abertura ({t0:.0f}s): não prende nem explica; use animação ancorada na fala (ALLOW_TIMELINE_INTRO=True libera)")

# P6 janelas vazias (só fundo + fala): união de animação (plan.json life) + clipes
coverage_ratio = []
for k, spans in plan.get("life", {}).items():
    coverage_ratio += [tuple(s) for s in spans]
coverage_ratio += [(b["t_start"], b["t_end"]) for b in broll]
if plan.get("promo_t") is not None:  # a propaganda do CapCut ocupa esse trecho: não é janela vazia
    coverage_ratio.append((plan["promo_t"], plan.get("promo_resume") or plan["promo_t"]))
coverage_ratio.sort()
merged = []
for a, b in coverage_ratio:
    if merged and a <= merged[-1][1] + 0.05:
        merged[-1][1] = max(merged[-1][1], b)
    else:
        merged.append([a, b])
allowed_ids = set(filter(None, args.allow_empty.split(",")))
t = 0.0
empty_windows = []
for a, b in merged + [[plan["duration"], plan["duration"]]]:
    if a - t > 4.0:
        empty_windows.append((round(t, 1), round(a, 1)))
    t = max(t, b)
for a, b in empty_windows:
    if b >= plan["duration"] - 0.5 and (b - a) <= float(plan.get("final_before_end") or 6.9) + 4.0:
        continue  # fecho do vídeo: a vinheta final cobre este trecho
    ids = [i for i, w in plan["windows"].items() if w[0] <= a + 0.1 and w[1] >= b - 0.1]
    if ids and all(i in allowed_ids for i in ids):
        continue
    # o vazio é maior que a janela do Empty (saída/entrada das cenas vizinhas): vale se os Empty permitidos cobrem quase todo o trecho
    cob = sum(max(0.0, min(b, w[1]) - max(a, w[0])) for i, w in plan["windows"].items() if i in allowed_ids)
    if allowed_ids and cob >= (b - a) - 1.0:
        continue
    fail_check("P6 janela vazia", f"{a:.1f}–{b:.1f}s ({b - a:.1f}s, cena {','.join(ids) or '?'}) só com fundo e fala: coloque animação/B-roll")

# P9 título×grafo: o título cobre o palco (o resto escurece) de `início` até `início + 0,25 + 0,4 + digitação + dur + 0,35`;
# item de grafo que entra nesse intervalo fica invisível e "aparece do nada" quando o título sai
for c in scenes:
    for p in c.get("pieces", []):
        if p["slot"] != "overlay" or p["kind"] != "title":
            continue
        t_begin = events.get(f"{c['id']}-{p['beat']}")
        if t_begin is None:
            continue
        word_list = [w for l in p["props"]["lines"] for w in re.sub(r"\*([a-z]:)?", "", l).split()]
        typing_issues = sum(max(0.07, len(w) * 0.028) + 0.04 for w in word_list)
        t_end = t_begin + 0.25 + 0.4 + typing_issues + p["props"]["dur"] + 0.35
        for q in c.get("pieces", []):
            if q["kind"] != "graph":
                continue
            for ev in q["props"].get("events") or []:
                te = events.get(ev)
                if te is not None and t_begin + 0.05 < te < t_end - 0.3:
                    fail_check("P9 título×grafo", f"[{c['id']}] item de grafo em {te:.1f}s entra com o título cobrindo o palco ({t_begin:.1f}–{t_end:.1f}s): encurte o título (dur) ou ancore o item depois")

# P8 clipes: trecho repetido do mesmo arquivo (o espectador vê a mesma cena duas vezes) ou clipes sobrepostos no tempo
by_file = {}
for k, b in enumerate(broll, 1):
    for k2, a0, a1 in by_file.get(b["file"], []):
        if min(a1, b["out"]) - max(a0, b["in"]) > 0.5:
            fail_check("P8 clipes", f"clip {k} ({b['in']:.0f}–{b['out']:.0f}s) repete o trecho do clip {k2} ({a0:.0f}–{a1:.0f}s) de {os.path.basename(b['file'])}")
    by_file.setdefault(b["file"], []).append((k, b["in"], b["out"]))
for k, (a, b) in enumerate(zip(broll, broll[1:]), 1):
    if b["t_start"] < a["t_end"] - 0.05:
        fail_check("P8 clipes", f"clip {k + 1} começa em {b['t_start']:.1f}s antes de o clip {k} terminar ({a['t_end']:.1f}s)")

# P11 legendas: a legenda do B-roll (overlay_light) não pode surgir logo depois de uma animação sair (aparece, some, aparece de novo)
MIN_LABEL_GAP = 1.5
spans_anim = [tuple(s) for spans in plan.get("life", {}).values() for s in spans]
for a, b in sorted(tuple(s) for s in plan.get("overlay_light", [])):
    for x0, x1 in spans_anim:
        if 0.0 < a - x1 < MIN_LABEL_GAP and x0 < a:
            fail_check("P11 legendas", f"legenda do B-roll entra em {a:.1f}s, só {a - x1:.1f}s depois de uma animação sair ({x1:.1f}s): pisca-pisca; espere ≥ {MIN_LABEL_GAP}s (LABEL_DELAY) ou tire a legenda")
    other_images = [s for s in plan.get("overlay_light", []) if tuple(s) != (a, b) and abs(s[0] - b) < MIN_LABEL_GAP and s[0] >= b]
    if other_images:
        fail_check("P11 legendas", f"legenda termina em {b:.1f}s e outra entra em {other_images[0][0]:.1f}s: some e volta")

# P12 sem aspas: nenhum texto na tela leva crase/aspas em volta de nome técnico (o usuário reprovou `X11`, `Velocity`...)
BAD_QUALITY = re.compile(r"[`\"“”‘’]")


def _visible_texts(o, key_name=""):
    """Todos os textos que aparecem na tela, em qualquer nível da cena."""
    if isinstance(o, dict):
        for k, v in o.items():
            yield from _visible_texts(v, k)
    elif isinstance(o, list):
        for v in o:
            yield from _visible_texts(v, key_name)
    elif isinstance(o, str) and key_name in ("label", "title", "lines", "sub", "data", "name", "text", "heading", "note"):
        yield o


for c in scenes:
    for tx in _visible_texts(c):
        if BAD_QUALITY.search(tx):
            fail_check("P12 sem aspas", f"[{c['id']}] '{tx}' tem aspas/crase: nomes técnicos e apps aparecem escritos, sem aspas")

# P13 sincronia: o item que cita uma marca/nome próprio (Zorin, GNOME, Mint…) tem que entrar quando a palavra é falada (±1,2 s da fala mais próxima)
_tp = cwd / "transcription.json"
if _tp.exists():
    _tj = json.load(open(_tp, encoding="utf8"))
    _W = _tj.get("words") or [w for s in _tj.get("segments", []) for w in s.get("words", [])]
    _spoken_phrases = [(re.sub(r"[^a-z0-9]", "", w["word"].lower()), w["start"]) for w in _W]
    for c in scenes:
        for p in c.get("pieces", []):
            if p["kind"] != "graph":
                continue
            its, evs = p["props"].get("items") or [], p["props"].get("events") or []
            for it, ev in zip(its, evs):
                te = events.get(ev)
                lab = it.get("label") or ""
                name_list = [re.sub(r"[^a-z0-9]", "", w.lower()) for w in lab.split()[:1] if w[:1].isupper() and len(w) >= 4 and w.lower().strip(":") not in ("linux", "mint", "mais", "sem")]
                if te is None or not name_list:
                    continue
                is_near = [abs(s - te) for n, s in _spoken_phrases if n.startswith(name_list[0]) and abs(s - te) < 12]
                if is_near and min(is_near) > 1.2:
                    warn("P13 sincronia", f"[{c['id']}] '{lab}' entra em {te:.1f}s mas '{lab.split()[0]}' é falado a {min(is_near):.1f}s: ancore o item na palavra falada")

# P14 final: a vinheta final começa `final_before_end` s antes do fim; nada de animação/legenda nova ali (surgia "do nada" por cima da vinheta)
_fz = plan["duration"] - float(plan.get("final_before_end") or 6.9)
for _n, _t in plan.get("events", []):
    if _n.endswith("-in") and _t > _fz - 0.2:
        fail_check("P14 final", f"'{_n}' entra em {_t:.1f}s, dentro da vinheta final (começa em {_fz:.1f}s): termine a última animação antes ou encurte-a")
for _a, _b in plan.get("overlay_light", []):
    if _a > _fz - 0.2:
        fail_check("P14 final", f"legenda de B-roll entra em {_a:.1f}s, dentro da vinheta final ({_fz:.1f}s)")

os.makedirs(cwd / "qa", exist_ok=True)
json.dump(dict(errors=errors, warnings=warns, gap=GAP), open(cwd / "qa/gate_plan.json", "w"), ensure_ascii=False, indent=1)
for w in warns:
    print("AVISO ", w)
for e in errors:
    print("ERRO  ", e)
print(f"\nGATE 1 (plano): {'FALHOU' if errors else 'OK'} — {len(errors)} erro(s), {len(warns)} aviso(s)")
sys.exit(1 if errors else 0)
