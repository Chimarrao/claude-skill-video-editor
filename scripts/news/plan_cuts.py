#!/usr/bin/env python3
"""NEWS · PASSO 3 — o "editor": decide os cortes a partir da transcrição alinhada, da energia do áudio e do movimento da tela.

Uso: python plan_cuts.py "<pasta do episódio>" [--params news_params.json] [--out work/cuts.json]
Entrada (em <pasta>/work/): transcription.json (palavras alinhadas), features.npz (media_features.py).
Saída: cuts.json = {kept:[[ini,fim]...], removed:[{start,end,reason,text,confira}...], stats} em SEGUNDOS no arquivo fundido (= bruto).
Regras (ver SKILL.md → TIPO: News): ordem nunca muda; só se remove; regravação → fica a ÚLTIMA versão completa; comando falado, falso começo,
explicação refeita (só com alta certeza; senão vai para CONFIRA), pausas > pause_max encurtadas deixando respiro, início/fim; o corte cai em silêncio."""

import argparse, json, os, re, sys, unicodedata

import numpy as np

# Pasta deste script
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def norm(w):
    """Palavra sem acento/pontuação, minúscula.

    Args:
        w (str): A palavra.

    Returns:
        str: A palavra normalizada.
    """
    w = unicodedata.normalize("NFKD", w.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in w if not unicodedata.combining(c)))


def load_words(tr):
    """Lista plana de palavras {w, n, s, e, p} (texto, normalizada, início, fim, probabilidade).

    Args:
        tr (dict): Transcrição.

    Returns:
        list: As palavras.
    """
    out = []
    for seg in tr["segments"]:
        for w in seg["words"]:
            t = w["word"].strip()
            if not t:
                continue
            out.append(dict(w=t, n=norm(t), s=float(w["start"]), e=float(w["end"]), p=float(w.get("prob", 1.0))))
    # o alinhamento às vezes erra o tempo de uma palavra curta (cai DENTRO da vizinha): força tempos monotônicos e sem sobreposição
    for k in range(1, len(out)):
        if out[k]["s"] < out[k - 1]["e"]:
            out[k]["s"] = out[k - 1]["e"]
        if out[k]["e"] < out[k]["s"] + 0.02:
            out[k]["e"] = out[k]["s"] + 0.02
    return out


def tighten_words(words, feats, P):
    """O alinhamento forçado ESTICA uma palavra sobre o silêncio vizinho ("ela" com 7,8 s no ep. 05): palavra longa (> word_max_s) é encurtada para o trecho
    onde há fala de verdade (energia > piso + 25 dB). Sem isso a pausa some dos dados e o corte do silêncio nunca é feito.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        feats (dict): Medidas da gravação: energia do som e miniaturas dos quadros.
        P (dict): Parâmetros da detecção.

    Returns:
        list: As palavras, com os tempos corrigidos.
    """
    e = feats["energy_db"]
    thr = float(np.percentile(e, 5)) + 25.0
    for w in words:
        if w["e"] - w["s"] <= P.get("word_max_s", 0.9):
            continue
        i0, i1 = int(w["s"] / 0.01), min(int(w["e"] / 0.01), len(e))
        speech_indexes = np.where(e[i0:i1] > thr)[0]
        if len(speech_indexes) == 0:
            w["e"] = w["s"] + 0.05
            continue
        # a palavra é a PRIMEIRA rajada de fala (lacunas <= 0,3 s dentro dela); rajadas depois do silêncio pertencem às palavras seguintes (alinhadas errado)
        k = 0
        while k + 1 < len(speech_indexes) and speech_indexes[k + 1] - speech_indexes[k] <= 30:
            k += 1
        a, b = i0 + speech_indexes[0], i0 + speech_indexes[k]
        if a * 0.01 - w["s"] > 0.4:
            w["s"] = max(w["s"], a * 0.01 - 0.03)
        if w["e"] - b * 0.01 > 0.4:
            w["e"] = min(w["e"], b * 0.01 + 0.05)
    return words


def split_utterances(words, gap):
    """Agrupa palavras em enunciados: nova quebra quando a pausa antes da palavra >= gap. Devolve lista de (i0, i1) com i1 exclusivo.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        gap (float): Pausa, em segundos.

    Returns:
        list: Os enunciados.
    """
    utts, i0 = [], 0
    for i in range(1, len(words)):
        if words[i]["s"] - words[i - 1]["e"] >= gap:
            utts.append((i0, i))
            i0 = i
    utts.append((i0, len(words)))
    return utts


def words_text(words, i0, i1):
    """Texto das palavras [i0, i1).

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        i0 (int): Índice da primeira palavra.
        i1 (int): Índice depois da última palavra.

    Returns:
        str: O texto.
    """
    return " ".join(w["w"] for w in words[i0:i1])


class Removal:
    """Remoção em índices de palavra [i0, i1) com motivo; `confira` marca corte duvidoso para o relatório."""

    def __init__(self, i0, i1, reason_text, needs_review=False, note_text=""):
        """`i0` e `i1` são índices de palavra; `i1` fica de fora.

        Args:
            i0 (int): Índice da primeira palavra.
            i1 (int): Índice depois da última palavra.
            reason_text (str): Motivo.
            needs_review (bool): Pede conferência.
            note_text (str): Observação.
        """
        self.i0, self.i1, self.reason_text, self.needs_review, self.note_text = i0, i1, reason_text, needs_review, note_text


def main():
    """Decide os cortes do episódio, aplica a revisão manual (edits.json) e grava cuts.json."""
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta")
    ap.add_argument("--params", default=os.path.join(HERE, "news_params.json"))
    ap.add_argument("--out")
    ap.add_argument("--features")
    ap.add_argument("--edits", help="JSON do REVISOR (o agente): {remove:[{t0,t1,motivo,confira,nota}] (por PALAVRAS no intervalo), cut:[{t0,t1,motivo,nota}] (por TEMPO exato), keep:[{t0,t1}]} em segundos do bruto; padrão work/edits.json se existir")
    args = ap.parse_args()
    P = json.load(open(args.params))
    episode_dir = os.path.abspath(args.pasta)
    work = os.path.join(episode_dir, "work")
    tr = json.load(open(os.path.join(work, "transcription.json")))
    words = load_words(tr)
    z = np.load(args.features or os.path.join(work, "features.npz"))
    feats = {k: z[k] for k in z.files}  # carrega UMA vez (npz relê e descomprime a cada acesso)
    tighten_words(words, feats, P)
    from news_detect import detect_removals  # regras de detecção (arquivo separado)
    from news_cuts import build_cuts, apply_time_cuts  # transforma remoções em intervalos mantidos

    utts = split_utterances(words, P["utterance_gap_s"])
    rem = detect_removals(words, utts, feats, P)
    edits_path = args.edits or os.path.join(work, "edits.json")
    if os.path.exists(edits_path):  # revisão do agente: acrescenta remoções (ex.: explicação refeita) e protege trechos que o script cortou sem querer
        ed = json.load(open(edits_path))
        no = lambda t0, t1: [i for i, w in enumerate(words) if w["s"] >= t0 - 0.03 and w["e"] <= t1 + 0.03]
        for e in ed.get("keep", []):
            protected = set(no(e["t0"], e["t1"]))
            rem = [r for r in rem if not any(i in protected for i in range(r.i0, r.i1))]
        for e in ed.get("remove", []):
            ix = no(e["t0"], e["t1"])
            if ix:
                rem.append(Removal(ix[0], ix[-1] + 1, e.get("motivo", "revisão"), needs_review=e.get("confira", False), note_text=e.get("nota", "")))
        rem.sort(key=lambda r: (r.i0, r.i1))
    res = build_cuts(words, rem, feats, P)
    if os.path.exists(edits_path):
        time_cuts = json.load(open(edits_path)).get("cut", [])
        if time_cuts:
            res = apply_time_cuts(res, time_cuts, feats, P)
    out = args.out or os.path.join(work, "cuts.json")
    json.dump(res, open(out, "w"), ensure_ascii=False, indent=1)
    k = res["stats"]
    print(f"{len(res['kept'])} trechos mantidos · {k['kept_s']:.1f}s de {k['dur_s']:.1f}s ({100 * k['kept_s'] / k['dur_s']:.0f}%) · {len(res['removed'])} cortes → {out}")


if __name__ == "__main__":
    main()
