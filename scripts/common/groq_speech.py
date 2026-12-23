"""Transcrição pelo Groq, com o tempo de cada palavra. Rápida, mas com créditos diários: quem usa precisa ter um plano B."""

import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from settings import get_setting  # noqa: E402
from web import HttpError, request_json  # noqa: E402

# Endereço da transcrição
URL = "https://api.groq.com/openai/v1/audio/transcriptions"
# Modelo usado, o maior que o serviço oferece
MODEL = "whisper-large-v3"
# Maior bloco enviado de uma vez, em segundos
MAX_BLOCK = 210
# O serviço recusa vocabulários muito longos
MAX_PROMPT = 800
# Uma palavra pertence à frase que cobre o meio dela, com esta folga em segundos
TOLERANCE = 0.05


class SpeechUnavailable(Exception):
    """O Groq não pôde transcrever: sem chave, sem créditos ou fora do ar."""


def is_available():
    """Diz se há uma chave configurada.

    Returns:
        bool: True quando GROQ_API_KEY tem valor.
    """
    return bool(get_setting("GROQ_API_KEY"))


def build_form(fields, file_name, content):
    """Monta o corpo de um envio de arquivo.

    Args:
        fields (list): Pares (campo, valor).
        file_name (str): Nome do arquivo de áudio.
        content (bytes): O áudio.

    Returns:
        tuple: O corpo e o tipo dele, para o cabeçalho.
    """
    boundary = uuid.uuid4().hex
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode() for name, value in fields]
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file_name}"\r\nContent-Type: audio/wav\r\n\r\n'.encode() + content + b"\r\n")
    return b"".join(parts) + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def group_words(words, segments):
    """Distribui as palavras pelas frases.

    Args:
        words (list): Palavras com word, start e end.
        segments (list): Frases com start, end e text.

    Returns:
        list: Frases com start, end, text e as palavras delas. Sem frases, tudo vira uma só.
    """
    if not words:
        return []
    if not segments:
        segments = [{"start": words[0]["start"], "end": words[-1]["end"], "text": " ".join(word["word"].strip() for word in words)}]
    grouped, remaining = [], list(words)
    for index, segment in enumerate(segments):
        is_last = index == len(segments) - 1
        count = len(remaining) if is_last else sum((word["start"] + word["end"]) / 2 <= segment["end"] + TOLERANCE for word in remaining)
        inside, remaining = remaining[:count], remaining[count:]
        if inside:
            grouped.append({"start": inside[0]["start"], "end": inside[-1]["end"], "text": segment["text"].strip(), "words": inside})
    return grouped


def transcribe_block(audio, offset=0.0, length=MAX_BLOCK, vocabulary="", language="pt"):
    """Transcreve um pedaço do áudio.

    Args:
        audio (Path): O áudio inteiro, em qualquer formato que o ffmpeg leia.
        offset (float): Início do pedaço, em segundos.
        length (float): Duração do pedaço, até MAX_BLOCK.
        vocabulary (str): Nomes próprios que ajudam o reconhecimento.
        language (Optional[str]): Idioma da fala; None deixa o serviço descobrir.

    Returns:
        list: Frases com start, end, text e words; os tempos contam do início do áudio inteiro.

    Raises:
        SpeechUnavailable: Se faltar a chave ou o serviço recusar.
    """
    key = get_setting("GROQ_API_KEY")
    if not key:
        raise SpeechUnavailable("falta GROQ_API_KEY no .env")
    with tempfile.TemporaryDirectory() as folder:
        piece = Path(folder) / "bloco.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(offset), "-t", str(min(length, MAX_BLOCK)), "-i", str(audio), "-ac", "1", "-ar", "16000", str(piece)], check=True)
        fields = [("model", MODEL), ("response_format", "verbose_json"), ("temperature", "0")] + ([("language", language)] if language else [])
        fields += [("timestamp_granularities[]", name) for name in ("word", "segment")]
        if vocabulary:
            fields.append(("prompt", vocabulary[:MAX_PROMPT]))
        body, content_type = build_form(fields, piece.name, piece.read_bytes())
    try:
        answer = request_json(URL, {"Authorization": f"Bearer {key}", "Content-Type": content_type}, body, timeout=180)
    except HttpError as error:
        raise SpeechUnavailable("créditos do Groq esgotados por agora" if error.status == 429 else str(error)) from error
    phrases = group_words(answer.get("words") or [], answer.get("segments") or [])
    return [shift(phrase, offset) for phrase in phrases]


def transcribe_file(audio, duration, vocabulary="", language="pt"):
    """Transcreve um áudio de qualquer tamanho.

    Cada bloco recomeça no início da última frase do anterior, para nenhuma palavra ser cortada na emenda.

    Args:
        audio (Path): O áudio.
        duration (float): Duração dele, em segundos.
        vocabulary (str): Nomes próprios que ajudam o reconhecimento.
        language (Optional[str]): Idioma da fala; None deixa o serviço descobrir.

    Returns:
        list: Todas as frases, no formato de transcribe_block.

    Raises:
        SpeechUnavailable: Se algum bloco falhar; nada fica pela metade.
    """
    phrases, offset = [], 0.0
    while offset < duration - TOLERANCE:
        block = transcribe_block(audio, offset, MAX_BLOCK, vocabulary, language)
        is_last = offset + MAX_BLOCK >= duration
        if is_last or len(block) < 2:
            phrases += block
            offset += MAX_BLOCK
        else:
            phrases += block[:-1]
            offset = block[-1]["start"] - TOLERANCE
    return phrases


def shift(phrase, offset):
    """Soma o início do pedaço aos tempos de uma frase.

    Args:
        phrase (dict): Frase com start, end e words.
        offset (float): Segundos a somar.

    Returns:
        dict: A frase com os tempos do áudio inteiro.
    """
    words = [{"word": word["word"].strip(), "start": round(word["start"] + offset, 2), "end": round(word["end"] + offset, 2)} for word in phrase["words"]]
    return {"start": words[0]["start"], "end": words[-1]["end"], "text": phrase["text"], "words": words}
