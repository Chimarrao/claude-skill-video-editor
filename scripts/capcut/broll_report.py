"""Relatório da montagem: onde há B-roll, onde a trilha de clipes ficou vazia, e o resumo por item do vídeo."""

from draft_format import FPS, to_frames


def item_windows(windows, menu_duration):
    """Janelas dos itens: [(início, fim, número do item)], com a cartela de abertura separada do conteúdo.

    Args:
        windows (dict): Janela de cada cena.
        menu_duration (float): Duração da cartela de abertura do item, em segundos.

    Returns:
        list: As janelas.
    """
    spans, number = [], 0
    for start, end, kind in sorted(windows.values(), key=lambda window: window[0]):
        if kind == "item":
            number += 1
            card_end = min(start + menu_duration, end)
            spans += [(start, card_end, number), (card_end, end, number)]
    return spans


def empty_spans(clips, total_frames):
    """Trechos, em quadros, sem nenhum clipe. `clips` está em ordem.

    Args:
        clips (list): Clipes do plano.
        total_frames (int): Duração do vídeo, em quadros.

    Returns:
        list: Os trechos.
    """
    spans, cursor = [], 0
    for clip in clips:
        if clip.first > cursor:
            spans.append((cursor, clip.first))
        cursor = max(cursor, clip.end)
    if cursor < total_frames:
        spans.append((cursor, total_frames))
    return spans


def empty_by_item(empty, items, total_frames):
    """Segundos sem clipe dentro de cada item: {número: segundos}.

    Args:
        empty (list): Trechos sem clipe, em quadros.
        items (list): Janelas dos itens.
        total_frames (int): Duração do vídeo, em quadros.

    Returns:
        dict: Segundos por item.
    """
    totals = {}
    for start, end, number in items:
        first, last = to_frames(start), min(to_frames(end), total_frames)
        for gap_start, gap_end in empty:
            overlap = min(gap_end, last) - max(gap_start, first)
            if overlap > 0:
                totals[number] = totals.get(number, 0) + overlap / FPS
    return totals


def item_table(clips, windows, by_item, empty_seconds):
    """Tabela em Markdown: item, arquivos usados e segundos vazios.

    Args:
        clips (list): Clipes do plano.
        windows (list): Janelas dos itens.
        by_item (dict): Clipes por item.
        empty_seconds (dict): Segundos vazios por item.

    Returns:
        str: A tabela.
    """
    used = {}
    for clip in clips:
        used.setdefault(clip.item, []).append(f"{clip.name} [{clip.source_in:.1f}–{clip.source_out:.1f}] {clip.speed}x")
    names = [name for name, window in sorted(windows.items(), key=lambda pair: pair[1][0]) if window[2] == "item"] or sorted(used)
    lines = ["| item | tem B-roll? | arquivos / trechos / velocidade | vazio na trilha de clipes (s) |", "|---|---|---|---|"]
    for number, name in enumerate(names, start=1):
        status = "sim" if name in used else "NÃO (vazio: colocar vídeo)"
        lines.append(f"| {number:02d} {name} | {status} | {'; '.join(used.get(name, [])) or '—'} | {by_item.get(number, 0):.1f} |")
    lines.append(f"| intro/seções/conclusão | — | — | {empty_seconds - sum(by_item.values()):.1f} |")
    return "\n".join(lines)


def report(clips, spec, total_frames):
    """Devolve (segundos vazios, linhas dos clipes, tabela por item).

    Args:
        clips (list): Clipes do plano.
        spec (dict): Receita da montagem.
        total_frames (int): Duração do vídeo, em quadros.

    Returns:
        tuple: Segundos vazios, linhas dos clipes e tabela.
    """
    windows = spec.get("windows") or {}
    empty = empty_spans(clips, total_frames)
    seconds = sum(end - start for start, end in empty) / FPS
    by_item = empty_by_item(empty, item_windows(windows, float(spec.get("menu_duration", 3.7))), total_frames)
    lines = [f"   {clip.first / FPS:7.1f}s  {(clip.end - clip.first) / FPS:5.1f}s  {clip.speed}x  {clip.name} [{clip.source_in:.1f}-{clip.source_out:.1f}]  {clip.item}" for clip in clips]
    return seconds, lines, item_table(clips, windows, by_item, seconds)
