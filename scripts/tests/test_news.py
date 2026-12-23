#!/usr/bin/env python3
"""TESTE do tipo NEWS (sem rede, sem vídeo): transcrição e features sintéticas → regras de detecção e construção dos cortes.
 N1 pausa longa é encurtada com respiro e o corte cai em silêncio, a >= 80 ms das palavras     N2 regravação (início repetido) → fica a última versão
 N3 sufixo repetido ("É uma | É uma plataforma") sai do enunciado anterior                      N4 reticências ("...") = frase abandonada sai
 N5 fragmento curto sem pontuação final sai; frase curta com ponto final fica                   N6 comando falado remove a tentativa que falhou
 N7 a ORDEM nunca muda e os trechos mantidos não se sobrepõem                                   N8 início/fim: corta antes da 1ª fala e depois da última
 N9 tudo cai na grade de 60 fps  N10 palavrinha repetida  N11 palavra esticada sobre o silêncio (alinhamento)"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "news"))
import json

import plan_cuts as pc
from news_cuts import build_cuts
from news_detect import detect_removals

P = json.load(open(Path(__file__).resolve().parents[1] / "news" / "news_params.json"))
ok, failures = [], []


def check(project_name, cond, msg=""):
    """Anota o resultado de uma verificação.

    Args:
        project_name (str): Nome da verificação.
        cond (bool): Condição que precisa ser verdadeira.
        msg (str): Explicação mostrada quando falha.
    """
    (ok if cond else failures).append(project_name if cond else f"{project_name}: {msg}")


def make_words(phrases, dur):
    """frases = [(início, [palavras], dur_palavra)] → (words, feats). Cada palavra dura `dur_palavra`, 0,1 s entre palavras da frase.

    Args:
        phrases (list): Frases, como (início, palavras, duração de cada palavra).
        dur (float): Duração, em segundos.

    Returns:
        tuple: Palavras e medidas.
    """
    words = []
    for t0, ws, dw in phrases:
        t = t0
        for w in ws:
            words.append(dict(w=w, n=pc.norm(w), s=t, e=t + dw, p=0.99))
            t += dw + 0.1
    e = np.full(int(dur / 0.01), -68.0, dtype=np.float32)
    for w in words:
        e[int(w["s"] / 0.01) : int(w["e"] / 0.01)] = -30.0
    fr = np.zeros((int(dur * 10) + 2, 54, 96), dtype=np.uint8)
    return words, dict(energy_db=e, frames=fr, motion=np.zeros(len(fr) - 1, dtype=np.float32), fps=10.0)


def run_editor(phrases, dur=40.0, **over):
    """Passa frases sintéticas pelo editor completo e devolve o resultado.

    Args:
        phrases (list): Frases, como (início, palavras, duração de cada palavra).
        dur (float): Duração, em segundos.
        **over (dict): Parâmetros trocados.

    Returns:
        tuple: Palavras, resultado e remoções.
    """
    Q = dict(P, **over)
    words, feats = make_words(phrases, dur)
    pc.tighten_words(words, feats, Q)
    utts = pc.split_utterances(words, Q["utterance_gap_s"])
    rem = detect_removals(words, utts, feats, Q)
    return words, build_cuts(words, rem, feats, Q), rem


# N1 pausa longa
w, r, _ = run_editor([(2.0, "Olá pessoal vamos começar hoje.".split(), 0.3), (8.0, "A notícia é bem interessante mesmo.".split(), 0.3)])
cut_rows = [x for x in r["removed"] if x["reason"] == "pausa"]
check("N1 pausa de ~4 s vira corte", len(cut_rows) == 1, f"{r['removed']}")
if cut_rows:
    c = cut_rows[0]
    ult = [x for x in w if x["e"] < 6][-1]
    prox = [x for x in w if x["s"] > 7][0]
    check("N1 corte a >= 80 ms das palavras", c["start"] >= ult["e"] + 0.08 - 1e-6 and c["end"] <= prox["s"] - 0.08 + 1e-6, f"{c} {ult['e']} {prox['s']}")
    check("N1 deixa respiro (>= 0,1 s dos dois lados)", c["start"] - ult["e"] >= 0.1 and prox["s"] - c["end"] >= 0.1)
# pausa curta não corta
w, r, _ = run_editor([(2.0, "Olá pessoal.".split(), 0.3), (3.0, "Vamos lá.".split(), 0.3)])
check("N1 pausa curta (<= pause_max) não vira corte", not [x for x in r["removed"] if x["reason"] == "pausa"], f"{r['removed']}")

# N2 regravação por início repetido
w, r, rem = run_editor([(2.0, "Primeiramente com relação ao email eu fiz uma busca aqui".split(), 0.25), (9.0, "Primeiramente com relação ao email eu fiz a busca completa".split(), 0.25)])
txt = " ".join(x["w"] for x in w if any(a <= x["s"] < b for a, b in r["kept"]))
check("N2 fica só a última versão da frase", txt.count("Primeiramente") == 1 and "completa" in txt, txt)

# N3 sufixo repetido
w, r, _ = run_editor([(2.0, "Aqui tem eventos esportivos é uma".split(), 0.25), (6.0, "é uma plataforma famosa no Brasil".split(), 0.25)], margin_tiers=[0.08, 0.04])  # fala colada (0,1 s entre palavras): só com margem menor
txt = " ".join(x["w"] for x in w if any(a <= x["s"] < b for a, b in r["kept"]))
check("N3 sufixo repetido sai do enunciado anterior", txt.count("é uma") == 1 and "plataforma" in txt and "esportivos" in txt, txt)

# N4 reticências
w, r, _ = run_editor([(2.0, "Acredito que a proporção não seja...".split(), 0.25), (8.0, "Acredito que o impacto não seja grande.".split(), 0.25)])
txt = " ".join(x["w"] for x in w if any(a <= x["s"] < b for a, b in r["kept"]))
check("N4 frase com reticências sai", "proporção" not in txt and "impacto" in txt, txt)

# N5 fragmento sem ponto vs frase curta com ponto
w, r, _ = run_editor([(2.0, "Isso é importante.".split(), 0.25), (5.0, ["mas"], 0.25), (8.0, "Agora vamos ver o caso de hoje.".split(), 0.25), (12.0, ["Tá."], 0.25), (15.0, "Seguindo em frente com o assunto.".split(), 0.25)])
txt = " ".join(x["w"] for x in w if any(a <= x["s"] < b for a, b in r["kept"]))
check("N5 fragmento 'mas' sai", " mas " not in f" {txt} ", txt)
check("N5 'Tá.' com ponto final fica", "Tá." in txt, txt)

# N6 comando falado
w, r, _ = run_editor([(2.0, "Então a empresa disse que o erro foi".split(), 0.25), (8.0, ["corta"], 0.3), (12.0, "A empresa informou que houve falha.".split(), 0.25)])
txt = " ".join(x["w"] for x in w if any(a <= x["s"] < b for a, b in r["kept"]))
check("N6 comando remove a tentativa que falhou e o próprio comando", "corta" not in txt and "erro" not in txt and "informou" in txt, txt)


# N6b "Corta." como frase própria no meio de enunciado longo: sai a tentativa abandonada (até o fim da frase anterior) + o comando; "corta" como verbo fica
w, r, _ = run_editor([(2.0, "Isso é importante.".split(), 0.25), (6.0, "E para evitar processos eles fazem esse... Corta. E para evitar qualquer complicação legal eles fazem a sala limpa.".split(), 0.25)], margin_tiers=[0.08, 0.04])
txt = " ".join(x["w"] for x in w if any(a <= x["s"] < b for a, b in r["kept"]))
check("N6b comando 'Corta.' remove a tentativa abandonada inteira", "processos" not in txt and "Corta." not in txt and "sala limpa" in txt, txt)
w, r, _ = run_editor([(2.0, "A empresa corta custos todo ano.".split(), 0.25)])
txt = " ".join(x["w"] for x in w if any(a <= x["s"] < b for a, b in r["kept"]))
check("N6c 'corta' como verbo no meio da frase não é comando", "corta" in txt, txt)


# N10 palavrinha dita 2× seguidas ("tá? tá?"): sai a 1ª
w, r, _ = run_editor([(2.0, "Então é relativamente recente tá?".split(), 0.25), (5.0, "tá? Entrou justamente nesse projeto.".split(), 0.25)])
txt = " ".join(x["w"] for x in w if any(a <= x["s"] < b for a, b in r["kept"]))
check("N10 'tá? tá?' vira um só", txt.count("tá?") == 1, txt)

# N11 o alinhador estica uma palavra sobre o silêncio (ela = 8 s): a pausa tem que aparecer e ser cortada
words_, feats_ = make_words([(2.0, "no Linux a implementação do NTFS".split(), 0.25), (14.0, "só entrou no kernel".split(), 0.25)], 40.0)
words_.insert(6, dict(w="ela", n="ela", s=3.9, e=13.9, p=0.9))  # 'ela' falada em 0,25 s mas alinhada até a próxima frase
words_[6]["e"] = 13.95
feats_["energy_db"][int(3.9 / 0.01) : int(13.95 / 0.01)] = -68.0
feats_["energy_db"][int(3.9 / 0.01) : int(4.15 / 0.01)] = -30.0  # fala real só no começo
pc.tighten_words(words_, feats_, P)
check("N11 palavra esticada sobre o silêncio é encurtada (end <= 4,6 s)", words_[6]["e"] <= 4.6, f"{words_[6]['e']}")
utts_ = pc.split_utterances(words_, P["utterance_gap_s"])
res_ = build_cuts(words_, detect_removals(words_, utts_, feats_, P), feats_, P)
check("N11 a pausa de ~9 s agora é cortada", any(x["reason"] == "pausa" and x["end"] - x["start"] > 5 for x in res_["removed"]), str(res_["removed"][:3]))

# N7/N8/N9 invariantes
k = r["kept"]
check("N7 trechos mantidos em ordem e sem sobreposição", all(k[i][1] <= k[i + 1][0] + 1e-9 for i in range(len(k) - 1)) and all(a < b for a, b in k), str(k))
check("N8 corta antes da 1ª fala (pre-roll) e depois da última", k[0][0] > 0.5 and k[-1][1] < 40.0, str((k[0], k[-1])))
fps = P["fps_out"]
check("N9 tempos na grade de 60 fps", all(abs(t * fps - round(t * fps)) < 1e-6 for a, b in k for t in (a, b)), str(k[:2]))

print("\n".join(f"  ok    {n}" for n in ok))
if failures:
    print("\nFALHOU:\n  - " + "\n  - ".join(failures))
    sys.exit(1)
print(f"\nOK: {len(ok)} verificações do tipo NEWS passaram")
