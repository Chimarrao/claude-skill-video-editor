#!/usr/bin/env python3
"""Legendas nativas do CapCut: texto editável, um segmento por frase, com tempo por palavra.

Estilo: minúsculas, sem pontuação no fim, até ~34 caracteres, fonte branca tamanho 7, y=-0.73, em trilha própria.
Ligado por padrão. Para desligar: NATIVE_CAPTIONS=0, ou o arquivo animacao/native_captions.off no projeto.
Se existir animacao/legendas_usuario.json (legendas feitas à mão), elas têm prioridade.

Uso: native_captions.py transcription.json     (mostra uma amostra)
Como módulo: build("transcription.json") devolve {"tracks": [...], "materials": {"texts": [...], "material_animations": [...]}}
"""

import json
import os
import re
import sys
import uuid
from copy import deepcopy
from pathlib import Path

# Segmento e material de uma legenda real, usados como molde
MODEL = Path(__file__).resolve().parents[2] / "template" / "legendas" / "legenda_modelo_capcut.json"
# Limites de uma legenda: caracteres e palavras
MAX_CHARACTERS = 34
# Máximo de palavras em uma legenda
MAX_WORDS = 7
# Silêncio, em segundos, que encerra a legenda
MAX_GAP = 0.40
# Uma vírgula só quebra a legenda se ela já tiver este tamanho
COMMA_MIN_CHARACTERS = 16
# Duração mínima na tela, em segundos
MIN_DURATION = 0.4
# Palavras que não podem ficar penduradas no fim de uma legenda
CONNECTORS = set("a o as os um uma de da do das dos e em no na nos nas para pra por com que se ou mas ao à pro".split())


def new_id():
    """Identificador no formato do CapCut.

    Returns:
        str: O identificador.
    """
    return str(uuid.uuid4()).upper()


def enabled(project_dir):
    """As legendas automáticas estão ligadas neste projeto?

    Args:
        project_dir (Path): Pasta do projeto.

    Returns:
        bool: True se estão ligadas.
    """
    return os.environ.get("NATIVE_CAPTIONS", "1") != "0" and not (Path(project_dir) / "native_captions.off").exists()


def joined(words):
    """Texto de uma lista de (palavra, início, fim).

    Args:
        words (list): Palavras da transcrição, com texto e tempos.

    Returns:
        str: O texto.
    """
    return " ".join(word for word, _, _ in words)


def split_connectors(words):
    """Separa os conectivos do fim ("de", "para"...), que passam para a legenda seguinte. Sempre sobram 2 palavras.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.

    Returns:
        tuple: Palavras que ficam e palavras que passam adiante.
    """
    kept, carried = list(words), []
    while len(kept) > 2 and kept[-1][0].lower().strip(",") in CONNECTORS:
        carried.insert(0, kept.pop())
    return kept, carried


def chunks(transcription, max_characters=MAX_CHARACTERS, max_words=MAX_WORDS):
    """Divide a transcrição em legendas: listas de (palavra, início, fim).

    Args:
        transcription (dict): Transcrição com tempos por palavra.
        max_characters (int): Tamanho máximo de uma legenda.
        max_words (int): Máximo de palavras em uma legenda.

    Returns:
        list: As legendas.
    """
    captions, current, previous_end = [], [], None
    for segment in transcription["segments"]:
        for word in segment.get("words", []):
            text = word["w"].strip()
            if not text:
                continue
            if previous_end is not None and word["s"] - previous_end > MAX_GAP and current:
                captions.append(current)
                current = []
            current.append((text, word["s"], word["e"]))
            previous_end = word["e"]
            size = len(joined(current))
            ends_sentence = re.search(r"[.?!;:]$", text) or (text.endswith(",") and size >= COMMA_MIN_CHARACTERS)
            if ends_sentence:
                captions.append(current)
                current = []
            elif size >= max_characters or len(current) >= max_words:
                kept, current = split_connectors(current)
                captions.append(kept)
    if current:
        captions.append(current)
    return captions


def clean(words):
    """Tira a pontuação do fim das palavras e a maiúscula de começo de frase; siglas e marcas (GB, macOS, iPhone) ficam.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.

    Returns:
        list: As palavras limpas.
    """
    words = [(re.sub(r"[.,;:!?…]+$", "", text), start, end) for text, start, end in words]
    first, start, end = words[0]
    # Letra sozinha ("O", "É") é palavra comum, não sigla
    is_brand = (len(first) > 1 and first.isupper()) or re.match(r"^[A-Z][a-z]*[A-Z0-9]", first)
    if first[:1].isupper() and not is_brand:
        words[0] = (first[0].lower() + first[1:], start, end)
    return [word for word in words if word[0]]


def word_timing(words, origin):
    """Tempos por palavra, em milissegundos a partir de `origin`; o CapCut quer os espaços como itens próprios.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        origin (float): Início da legenda, em segundos.

    Returns:
        dict: Textos, inícios e fins.
    """
    starts, ends, texts = [], [], []
    for index, (text, start, end) in enumerate(words):
        begin = int((start - origin) * 1000)
        if index:
            starts.append(begin)
            ends.append(begin)
            texts.append(" ")
        starts.append(begin)
        ends.append(int((end - origin) * 1000))
        texts.append(text)
    return {"start_time": starts, "end_time": ends, "text": texts}


def text_material(model, text, words, origin):
    """Material de texto do CapCut para uma legenda.

    Args:
        model (dict): Modelo a copiar.
        text (str): Texto.
        words (list): Palavras da transcrição, com texto e tempos.
        origin (float): Início da legenda, em segundos.

    Returns:
        dict: O material.
    """
    material = {**deepcopy(model), "id": new_id(), "recognize_text": text, "recognize_task_id": ""}
    for key in ("content", "base_content"):
        content = json.loads(material[key])
        content["text"] = text
        content["styles"][0]["range"] = [0, len(text)]
        material[key] = json.dumps(content, ensure_ascii=False)
    material["words"] = word_timing(words, origin)
    return material


def build(transcription_path, max_characters=MAX_CHARACTERS, max_words=MAX_WORDS):
    """Gera a trilha e os materiais das legendas a partir de uma transcrição com tempos por palavra.

    Args:
        transcription_path (Path): Arquivo da transcrição.
        max_characters (int): Tamanho máximo de uma legenda.
        max_words (int): Máximo de palavras em uma legenda.

    Returns:
        dict: A trilha e os materiais.
    """
    model = json.loads(MODEL.read_text(encoding="utf8"))
    transcription = json.loads(Path(transcription_path).read_text(encoding="utf8"))
    track = {**deepcopy(model["track"]), "id": new_id(), "segments": []}
    texts, animations = [], []
    for raw_words in chunks(transcription, max_characters, max_words):
        words = clean(raw_words)
        if not words:
            continue
        start = words[0][1]
        end = max(words[-1][2], start + MIN_DURATION)
        material = text_material(model["text"], joined(words), words, start)
        animation = {**deepcopy(model["anim"]), "id": new_id()}
        span = {"start": int(start * 1e6), "duration": int((end - start) * 1e6)}
        segment = {**deepcopy(model["segment"]), "id": new_id(), "material_id": material["id"], "extra_material_refs": [animation["id"]], "target_timerange": span}
        track["segments"].append(segment)
        texts.append(material)
        animations.append(animation)
    return {"tracks": [track], "materials": {"texts": texts, "material_animations": animations}}


def main(arguments):
    """Mostra quantas legendas sairiam e uma amostra.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    captions = build(arguments[0])
    print(len(captions["tracks"][0]["segments"]), "legendas")
    print([json.loads(material["content"])["text"] for material in captions["materials"]["texts"][:8]])


if __name__ == "__main__":
    main(sys.argv[1:])
