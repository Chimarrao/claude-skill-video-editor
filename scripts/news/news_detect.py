"""Regras de detecção do editor NEWS (regravação, falso começo, comando falado, fragmento, explicação refeita, início/fim).
Cada regra devolve `Remocao`s em índices de palavra. A ordem das palavras NUNCA muda: só se remove."""

from difflib import SequenceMatcher

from plan_cuts import Removal, words_text  # noqa: E402

# Palavrinhas ignoradas ao comparar frases
PARTICLES = {"e", "mas", "que", "entao", "ta", "si", "ou", "de", "do", "da", "o", "a", "um", "uma", "ne", "ai", "tipo", "ate", "porque", "eh", "e", "sao", "ja", "pra", "pro", "em"}


def _toks(words, i0, i1):
    """Palavras normalizadas do intervalo, sem as vazias.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        i0 (int): Índice da primeira palavra.
        i1 (int): Índice depois da última palavra.

    Returns:
        list: As palavras.
    """
    return [w["n"] for w in words[i0:i1] if w["n"]]


def _ratio(a, b):
    """Semelhança entre duas listas de palavras, de 0 a 1.

    Args:
        a (list): Primeira lista.
        b (list): Segunda lista.

    Returns:
        float: A semelhança.
    """
    return SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def spoken_commands(words, utts, P):
    """Regra 5: comando falado ("corta", "de novo", "errei", "vou repetir", "pera"…). Vale quando o comando é uma FRASE própria — a palavra vem com
    pontuação ("Corta.", "corta...", "corta,"), ou fecha o enunciado, ou o enunciado tem <= command_max_utt_words palavras. Sem isso "a empresa corta custos" é conteúdo.
    Sai da tentativa que falhou até o fim do comando: se a palavra antes do comando NÃO fecha frase (termina em "...", vírgula ou nada), volta até o fim da
    frase anterior (. ? !); se a frase anterior estava completa, sai só o comando (a regravação que vem depois é tratada pelas regras de repetição).

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        utts (list): Enunciados, como pares (primeira palavra, última exclusiva).
        P (dict): Parâmetros da detecção.

    Returns:
        list: As remoções.
    """
    command_spans = [[_n(t) for t in c.split()] for c in P["command_words"]]
    close_span = lambda w: w["w"].rstrip().endswith((".", "?", "!")) and not w["w"].rstrip().endswith("...")
    uid = {}
    for u, (a, b) in enumerate(utts):
        for k in range(a, b):
            uid[k] = u
    out, n = [], len(words)
    for i in range(n):
        for c in command_spans:
            L = len(c)
            if [w["n"] for w in words[i : i + L]] != c:
                continue
            u = uid[i]
            a, b = utts[u]
            last_item = words[i + L - 1]
            is_own_sentence = last_item["w"].rstrip().endswith((".", "...", "…", ",", "!", "?")) or i + L >= b or (b - a) <= P["command_max_utt_words"]
            if not is_own_sentence:
                continue
            ini = i
            # 1) a tentativa que falhou começa onde as PRIMEIRAS palavras do reinício (logo depois do comando) já tinham sido ditas antes do comando
            offset_after = [w["n"] for w in words[i + L : i + L + 4] if w["n"]][:3]
            if len(offset_after) >= 2:
                for k in range(i - 1, max(-1, i - P["command_back_words"]), -1):
                    if [w["n"] for w in words[k : k + 2]] == offset_after[:2]:
                        ini = k
                        break
            # 2) sem reinício igual: volta até o fim da frase anterior (se a palavra antes do comando não fecha frase)
            if ini == i and i > 0 and not close_span(words[i - 1]):
                k = i - 1
                while k >= 0 and i - k <= P["command_back_words"] and not close_span(words[k]):
                    k -= 1
                ini = k + 1
            out.append(Removal(ini, i + L, "comando", note_text=f"«{words_text(words, ini, i + L)}»"))
            break
    return out


def _n(t):
    """Palavra normalizada, com a mesma regra de plan_cuts.

    Args:
        t (str): A palavra.

    Returns:
        str: A palavra normalizada.
    """
    from plan_cuts import norm

    return norm(t)


def repetitions(words, utts, P):
    """Regra 3 e 4: regravação / reinício. Um enunciado cujo COMEÇO se repete no enunciado seguinte (ignorando partículas iniciais como "e", "mas", "então")
    sai inteiro, junto com tudo que veio entre as duas tentativas; fica a última versão. Âncora: o 1º token (não-partícula) tem que casar.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        utts (list): Enunciados, como pares (primeira palavra, última exclusiva).
        P (dict): Parâmetros da detecção.

    Returns:
        list: As remoções.
    """
    out = []
    K = P["retake_prefix_words"]
    for j in range(1, len(utts)):
        tj = _toks(words, *utts[j])
        while len(tj) > 2 and tj[0] in PARTICLES:
            tj = tj[1:]
        if len(tj) < 2:
            continue
        for i in range(max(0, j - P["retake_lookback_utts"]), j):
            ti = _toks(words, *utts[i])
            while len(ti) > 2 and ti[0] in PARTICLES:
                ti = ti[1:]
            if len(ti) < 2:
                continue
            if words[utts[j][0]]["s"] - words[utts[i][1] - 1]["e"] > P["retake_lookback_s"]:
                continue
            k = min(K, len(ti), len(tj))
            sm = SequenceMatcher(None, ti[:k], tj[:k])
            block_list = [b for b in sm.get_matching_blocks() if b.size]
            matched_pairs = sum(b.size for b in block_list)
            anchor_index = bool(block_list) and block_list[0].a == 0 and block_list[0].b == 0
            if anchor_index and matched_pairs >= 2 and sm.ratio() >= P["retake_prefix_ratio"]:
                out.append(Removal(utts[i][0], utts[j][0], "regravação", note_text=f"«{words_text(words, *utts[i])[:70]}» repetido em {words[utts[j][0]]['s']:.1f}s"))
                break
    return out


def internal_repetition(words, utts, P):
    """Regra 3: a mesma sequência de >= internal_ngram palavras dita duas vezes DENTRO do enunciado, a no máx. internal_max_dist palavras uma da outra
    ("Isso depende do plano que estamos falando, isso depende do plano", "É um bom agregador, é um bom agregador", "ou seja ou seja"): sai da 1ª ocorrência
    até o começo da 2ª (reinício da frase). Repetição de 2 palavras só vale se for colada ("ou seja ou seja").

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        utts (list): Enunciados, como pares (primeira palavra, última exclusiva).
        P (dict): Parâmetros da detecção.

    Returns:
        list: As remoções.
    """
    out = []
    N = P["internal_ngram"]
    for a, b in utts:
        t = [w["n"] for w in words[a:b]]
        k = 0
        while k < len(t) - 1:
            was_found = False
            for L in range(min(8, (len(t) - k) // 2), 1, -1):
                g = t[k : k + L]
                if not all(g):
                    continue
                lim = 0 if L < N else P["internal_max_dist"]  # curtas (2 palavras): só coladas
                for d in range(L, L + lim + 1):
                    if t[k + d : k + d + L] == g and k + d + L <= len(t):
                        out.append(Removal(a + k, a + k + d, "regravação", note_text=f"«{words_text(words, a + k, a + k + d)}» dito de novo logo depois"))
                        k += d
                        was_found = True
                        break
                if was_found:
                    break
            if not was_found:
                k += 1
    return out


def repeated_particle(words, utts, P):
    """Regra 3: palavrinha curta dita 2× seguidas ("tá? tá?", "né né"): sai a 1ª.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        utts (list): Enunciados, como pares (primeira palavra, última exclusiva).
        P (dict): Parâmetros da detecção.

    Returns:
        list: As remoções.
    """
    out = []
    short_ones = {"ta", "ne", "entao", "e", "ai", "bom", "tipo", "ou", "mas"}
    for k in range(len(words) - 1):
        if words[k]["n"] in short_ones and words[k]["n"] == words[k + 1]["n"] and words[k + 1]["s"] - words[k]["e"] <= 1.5:
            out.append(Removal(k, k + 1, "regravação", note_text=f"«{words[k]['w']}» dito 2×"))
    return out


def ellipsis_restarts(words, utts, P):
    """Regra 4: enunciado que termina em "..." (a fala morreu no meio) e continua depois = frase abandonada.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        utts (list): Enunciados, como pares (primeira palavra, última exclusiva).
        P (dict): Parâmetros da detecção.

    Returns:
        list: As remoções.
    """
    out = []
    for j, (a, b) in enumerate(utts[:-1]):
        if words[b - 1]["w"].endswith(("...", "…")):
            out.append(Removal(a, b, "falso começo", note_text=f"«{words_text(words, a, b)[:70]}» (reticências)"))
    return out


def repeated_suffix(words, utts, P):
    """Regra 3: o FIM de um enunciado repete o COMEÇO do seguinte ("É uma | É uma plataforma", "ou seja ou seja", "então acredito | então acredito que"):
    sai o trecho repetido do enunciado anterior; fica a versão completa que vem depois.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        utts (list): Enunciados, como pares (primeira palavra, última exclusiva).
        P (dict): Parâmetros da detecção.

    Returns:
        list: As remoções.
    """
    out = []
    for j in range(1, len(utts)):
        a, b = utts[j - 1]
        c, d = utts[j]
        gap = words[c]["s"] - words[b - 1]["e"]
        if gap < P["suffix_min_gap_s"] or gap > P["retake_lookback_s"]:
            continue
        ti = [w["n"] for w in words[a:b]]
        tj = [w["n"] for w in words[c:d]]
        best_pair = None
        for k in range(min(P["suffix_max_words"], len(ti), len(tj)), 0, -1):
            suf, pre = ti[-k:], tj[:k]
            r = _ratio(suf, pre)
            if r >= P["suffix_ratio"] and (k >= 2 or len(suf[0]) >= P["suffix_min_len1"]):
                best_pair = k
                break
        if best_pair:
            out.append(Removal(b - best_pair, b, "regravação", note_text=f"«{words_text(words, b - best_pair, b)}» repetido logo depois"))
    return out


def fragments(words, utts, P):
    """Regra 4: enunciado curto (<= fragment_max_words palavras) que NÃO termina em ponto final/interrogação/exclamação = frase abandonada.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        utts (list): Enunciados, como pares (primeira palavra, última exclusiva).
        P (dict): Parâmetros da detecção.

    Returns:
        list: As remoções.
    """
    out = []
    for j, (a, b) in enumerate(utts):
        toks = _toks(words, a, b)
        if not toks or len(toks) > P["fragment_max_words"] or j == len(utts) - 1:
            continue
        last_index = words[b - 1]["w"]
        if last_index.endswith((".", "?", "!")) and not last_index.endswith("..."):
            continue
        if P.get("fragment_prev_punct") and a > 0 and not words[a - 1]["w"].rstrip().endswith((".", "?", "!", ",", ";", ":", "...", "…")):
            continue  # o enunciado anterior parou NO MEIO da frase ("…como | fonte de conhecimento,"): o fragmento é continuação, não falso começo
        if words[b]["s"] - words[b - 1]["e"] < P.get("fragment_post_gap_s", 0.0):
            continue
        out.append(Removal(a, b, "falso começo", note_text=f"«{words_text(words, a, b)}»"))
    return out


def repeated_blocks(words, utts, P):
    """Regra 6 (explicação refeita, o corte mais arriscado): uma sequência de >= block_ngram palavras IGUAIS aparece duas vezes (<= block_max_gap_s entre elas):
    a 1ª é a tentativa antiga. Sai do começo do enunciado da 1ª ocorrência até o começo do enunciado da 2ª — SE o conteúdo removido reaparece (>= block_overlap)
    na versão que fica (senão seria perder informação: só vira CONFIRA, não corta). Sempre marcado `confira`.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        utts (list): Enunciados, como pares (primeira palavra, última exclusiva).
        P (dict): Parâmetros da detecção.

    Returns:
        list: As remoções.
    """
    n = len(words)
    toks = [w["n"] for w in words]
    N = P["block_ngram"]
    uidx = {}
    for u, (a, b) in enumerate(utts):
        for k in range(a, b):
            uidx[k] = u
    was_seen, pair_list = {}, []
    for k in range(n - N + 1):
        if not all(toks[k : k + N]):
            continue
        g = tuple(toks[k : k + N])
        if g in was_seen:
            pair_list.append((was_seen[g], k))
        was_seen[g] = k  # a ocorrência mais recente
    out, used_items = [], set()
    for i, j in pair_list:
        ui, uj = uidx[i], uidx[j]
        if ui == uj or j - i < N + 2:
            continue
        if words[j]["s"] - words[i]["e"] > P["block_max_gap_s"]:
            continue
        ini, fim = utts[ui][0], utts[uj][0]
        if fim <= ini or any(k in used_items for k in range(ini, fim)):
            continue
        older = set(t for t in toks[ini:fim] if len(t) > 3)
        offset_after = set(t for t in toks[fim : fim + 2 * (fim - ini) + 10] if len(t) > 3)
        overlap_ratio = len(older & offset_after) / max(1, len(older))
        if overlap_ratio >= P["block_overlap"]:
            out.append(Removal(ini, fim, "explicação refeita", needs_review=True, note_text=f"trecho repetido «{words_text(words, i, i + N)}…» (sobreposição {overlap_ratio:.0%})"))
            used_items.update(range(ini, fim))
    return out


def detect_removals(words, utts, feats, P):
    """Todas as regras; remoções sobrepostas são unidas na etapa de construção (a primeira vence o motivo).

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        utts (list): Enunciados, como pares (primeira palavra, última exclusiva).
        feats (dict): Medidas da gravação: energia do som e miniaturas dos quadros.
        P (dict): Parâmetros da detecção.

    Returns:
        list: As remoções.
    """
    rem = []
    rem += spoken_commands(words, utts, P)
    rem += repetitions(words, utts, P)
    rem += repeated_blocks(words, utts, P)
    rem += internal_repetition(words, utts, P)
    rem += repeated_particle(words, utts, P)
    rem += ellipsis_restarts(words, utts, P)
    rem += repeated_suffix(words, utts, P)
    rem += fragments(words, utts, P)
    rem.sort(key=lambda r: (r.i0, r.i1))
    return rem
