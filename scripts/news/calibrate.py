#!/usr/bin/env python3
"""NEWS — CALIBRAÇÃO: compara os cortes do editor automático (work/cuts.json) com os cortes REAIS do usuário (projeto do CapCut).
Uso: python calibrate.py "<pasta do episódio>" "<pasta do draft do CapCut>" [--tol 0.3] [--verbose]
Pontos de corte = bordas de cada trecho removido (exceto 0 e o fim do arquivo). Reproduzido = há ponto automático a ≤ tol s.
Mostra: % dos pontos do usuário reproduzidos; remoções iguais / só do usuário (perdidas) / só automáticas (extras), com o texto removido; cortes dentro de palavra."""

import argparse, json, os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from read_draft_cuts import kept_segments, removed as rem_from_kept

ap = argparse.ArgumentParser()
ap.add_argument("pasta")
ap.add_argument("draft")
ap.add_argument("--tol", type=float, default=0.3)
ap.add_argument("--verbose", action="store_true")
ap.add_argument("--json")
args = ap.parse_args()
work = os.path.join(os.path.abspath(args.pasta), "work")
mine = json.load(open(os.path.join(work, "cuts.json")))
tr = json.load(open(os.path.join(work, "transcription.json")))
import plan_cuts as _pc

_z = np.load(os.path.join(work, "features.npz"))
_P = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "news_params.json")))
words = [(w["s"], w["e"], w["w"]) for w in _pc.tighten_words(_pc.load_words(tr), {k: _z[k] for k in _z.files}, _P)]
dur = mine["stats"]["dur_s"]
gk, d = kept_segments(args.draft)
G = rem_from_kept(gk, max(m["duration"] for m in d["materials"]["videos"]) / 1e6)
M = [(r["start"], r["end"]) for r in mine["removed"]]


def pts(R, dur):
    """Bordas internas das remoções.

    Args:
        R (list): Remoções, como pares (início, fim).
        dur (float): Duração, em segundos.

    Returns:
        list: Os instantes.
    """
    return [t for a, b in R for t in (a, b) if 0.01 < t < dur - 0.05]


def txt(a, b):
    """Palavras que começam dentro de [a, b].

    Args:
        a (float): Início do trecho, em segundos.
        b (float): Fim do trecho, em segundos.

    Returns:
        str: O texto.
    """
    return " ".join(w for s, e, w in words if s >= a - 0.05 and e <= b + 0.05)


def distance_to_word(t):
    """Distância (s) até a palavra mais próxima; 0 se o ponto cai dentro de uma palavra.

    Args:
        t (float): Instante, em segundos.

    Returns:
        float: A distância.
    """
    return min((0.0 if s <= t <= e else min(abs(t - s), abs(t - e))) for s, e, _ in words)


gp, mp = pts(G, dur), pts(M, dur)
rec = [min(abs(t - u) for u in mp) <= args.tol for t in gp] if mp else [False] * len(gp)
pre = [min(abs(t - u) for u in gp) <= args.tol for t in mp] if gp else [False] * len(mp)
print(f"USUÁRIO: {len(G)} remoções, {sum(b - a for a, b in G):.0f}s removidos ({100 * (1 - sum(b - a for a, b in G) / dur):.0f}% mantido)")
print(f"AUTO   : {len(M)} remoções, {sum(b - a for a, b in M):.0f}s removidos ({100 * mine['stats']['kept_s'] / dur:.0f}% mantido)")
print(f"RECALL (pontos do usuário reproduzidos ±{args.tol}s): {sum(rec)}/{len(gp)} = {100 * sum(rec) / max(1, len(gp)):.0f}%")
print(f"PRECISÃO (pontos automáticos que o usuário também fez): {sum(pre)}/{len(mp)} = {100 * sum(pre) / max(1, len(mp)):.0f}%")


def has_match(r, R):
    """Remoção r tem par em R com as DUAS bordas ≤ tol?

    Args:
        r (tuple): Remoção procurada.
        R (list): Remoções, como pares (início, fim).

    Returns:
        bool: True se há um par.
    """
    return any(abs(r[0] - q[0]) <= args.tol and abs(r[1] - q[1]) <= args.tol for q in R)


def removed_word_indexes(R):
    """Índices das palavras cujo MEIO cai dentro de alguma remoção.

    Args:
        R (list): Remoções, como pares (início, fim).

    Returns:
        set: Os índices.
    """
    return {i for i, (s_, e_, _) in enumerate(words) if any(a <= (s_ + e_) / 2 <= b for a, b in R)}


gw, mw = removed_word_indexes(G), removed_word_indexes(M)
inter = len(gw & mw)
print(f"PALAVRAS removidas — usuário {len(gw)} · skill {len(mw)} · em comum {inter}: recall {100 * inter / max(1, len(gw)):.0f}% · precisão {100 * inter / max(1, len(mw)):.0f}%")
equal_cuts = [r for r in G if has_match(r, M)]
missed_cuts = [r for r in G if not has_match(r, M)]
extras = [r for r in M if not has_match(r, G) and r[0] > 0.01 and r[1] < dur - 0.05]
print(f"\nREMOÇÕES iguais: {len(equal_cuts)} · SÓ DO USUÁRIO (perdidas): {len(missed_cuts)} · SÓ AUTOMÁTICAS (extras): {len(extras)}")
print("\n--- PERDIDAS (usuário cortou, a skill não) ---")
for a, b in missed_cuts:
    print(f"  {a:7.2f}–{b:7.2f} ({b - a:5.1f}s) «{txt(a, b)[:150]}»")
print("\n--- EXTRAS (a skill cortou, o usuário não) ---")
for a, b in extras:
    reason_text = next((r["reason"] for r in mine["removed"] if abs(r["start"] - a) < 1e-6), "?")
    print(f"  {a:7.2f}–{b:7.2f} ({b - a:5.1f}s) [{reason_text}] «{txt(a, b)[:150]}»")
dp = [(t, distance_to_word(t)) for t in mp]
bad_items = [(t, m) for t, m in dp if m < 0.08]
print(f"\nCORTES AUTOMÁTICOS a < 80 ms de palavra: {len(bad_items)}/{len(mp)} {[(round(t, 2), round(m * 1000)) for t, m in bad_items][:10]}")
dpg = [(t, distance_to_word(t)) for t in gp]
print(f"(referência: cortes do usuário a < 80 ms de palavra: {sum(1 for _, m in dpg if m < 0.08)}/{len(gp)})")
if args.json:
    json.dump(dict(recall=sum(rec) / max(1, len(gp)), precision=sum(pre) / max(1, len(mp)), perdidas=missed_cuts, extras=extras, iguais=equal_cuts, cortes_em_palavra=len(bad_items)), open(args.json, "w"), indent=1)
