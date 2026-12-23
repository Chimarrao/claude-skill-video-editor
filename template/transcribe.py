#!/usr/bin/env python3
"""Transcreve um áudio com o tempo de cada palavra. Depois rode o align.py, que afina os tempos.

Uso:  transcribe.py [audio]        (padrão: src/audio/pronto.wav)

Ordem de tentativa: transcrição já guardada no banco, Groq (com GROQ_API_KEY no .env) e, por fim, faster-whisper aqui mesmo.
Grava transcription.json, transcription_raw.json e transcription.txt.

    PROMPT="nomes, siglas"   vocabulário (ou o arquivo vocabulary.txt)
    MODEL=large-v2           outro modelo large, só na transcrição local (padrão: large-v3)
    WHISPER_ENGINE=local     não usa o Groq
    FORCE=1                  ignora o que está no banco
"""

import json
import os
import subprocess
import sys
from pathlib import Path

# Áudio usado quando nenhum é dado
DEFAULT_AUDIO = "src/audio/pronto.wav"
# Pasta da skill, a partir da raiz do canal
SKILL = Path(".claude") / "skills" / "animacao-narracao"
# Transcrição final, a original e a versão para ler
RESULT, RAW_RESULT, TEXT_RESULT = Path("transcription.json"), Path("transcription_raw.json"), Path("transcription.txt")
# Nome guardado no banco para as transcrições do Groq
ONLINE_MODEL = "whisper-large-v3 (groq)"


def skill_folder():
    """Procura a skill.

    Returns:
        Optional[Path]: A pasta dela, da pasta atual ou deste arquivo para cima.
    """
    starts = [Path.cwd(), *Path.cwd().parents]
    found = next((folder / SKILL for folder in starts if (folder / SKILL).is_dir()), None)
    own = Path(__file__).resolve().parents[1]
    return found or (own if (own / "SKILL.md").exists() else None)


def run_database(*arguments):
    """Chama o banco de assets da skill.

    Args:
        *arguments (str): Comando e opções do assets_db.py.

    Returns:
        bool: True se o comando deu certo.
    """
    skill = skill_folder()
    if skill is None:
        return False
    result = subprocess.run([sys.executable, str(skill / "scripts" / "assets_db.py"), *map(str, arguments)], capture_output=True, text=True)
    print(result.stdout.strip())
    return result.returncode == 0


def clock(seconds):
    """Formata um tempo.

    Args:
        seconds (float): Tempo em segundos.

    Returns:
        str: mm:ss.cc.
    """
    return f"{int(seconds // 60):02d}:{seconds % 60:05.2f}"


def read_vocabulary():
    """Nomes que ajudam o reconhecimento.

    Returns:
        str: O valor de PROMPT ou o conteúdo de vocabulary.txt; vazio se não houver.
    """
    file = Path("vocabulary.txt")
    return os.environ.get("PROMPT") or (file.read_text(encoding="utf8").strip() if file.exists() else "")


def media_duration(audio):
    """Mede o áudio.

    Args:
        audio (str): Caminho do arquivo.

    Returns:
        float: Duração em segundos.
    """
    command = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", audio]
    return float(subprocess.run(command, capture_output=True, text=True, check=True).stdout)


def transcribe_online(audio, vocabulary):
    """Transcreve pelo Groq.

    Args:
        audio (str): Caminho do arquivo.
        vocabulary (str): Nomes que ajudam o reconhecimento.

    Returns:
        Optional[dict]: Duração e segmentos, ou None quando é preciso transcrever aqui.
    """
    skill = skill_folder()
    if os.environ.get("WHISPER_ENGINE") == "local" or skill is None:
        return None
    sys.path.insert(0, str(skill / "scripts" / "common"))
    import groq_speech

    if not groq_speech.is_available():
        return None
    duration = media_duration(audio)
    try:
        segments = groq_speech.transcribe_file(audio, duration, vocabulary)
    except groq_speech.SpeechUnavailable as error:
        print(f"Groq indisponível ({error}): transcrevendo aqui")
        return None
    return {"duration": duration, "segments": segments}


def local_model():
    """Modelo da transcrição feita aqui, sempre um large.

    Returns:
        str: Nome do modelo.
    """
    skill = skill_folder()
    if skill is None:
        return "large-v3"
    sys.path.insert(0, str(skill / "scripts" / "common"))
    from speech_model import pick_local_model

    return pick_local_model(os.environ.get("MODEL"))


def transcribe_here(audio, vocabulary, model_name):
    """Transcreve com o faster-whisper, neste computador.

    Args:
        audio (str): Caminho do arquivo.
        vocabulary (str): Nomes que ajudam o reconhecimento.
        model_name (str): Modelo, como large-v3.

    Returns:
        dict: Duração e segmentos; cada palavra traz a confiança em prob.
    """
    import numpy
    from faster_whisper import WhisperModel

    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", audio, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True, check=True).stdout
    model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=os.cpu_count())
    found, info = model.transcribe(
        numpy.frombuffer(raw, dtype=numpy.float32), language="pt", word_timestamps=True, beam_size=5, best_of=5, temperature=0.0, condition_on_previous_text=False,
        initial_prompt=vocabulary or None, vad_filter=True, vad_parameters={"min_silence_duration_ms": 300, "speech_pad_ms": 120},
    )
    segments = []
    for segment in found:
        words = [{"start": word.start, "end": word.end, "word": word.word, "prob": word.probability} for word in segment.words]
        segments.append({"start": segment.start, "end": segment.end, "text": segment.text.strip(), "words": words})
        print(f"[{clock(segment.start)} - {clock(segment.end)}] {segment.text.strip()}", flush=True)
    return {"duration": info.duration, "segments": segments}


def write_text(result):
    """Grava a versão para ler.

    Args:
        result (dict): A transcrição.
    """
    TEXT_RESULT.write_text("".join(f"[{clock(segment['start'])} - {clock(segment['end'])}] {segment['text']}\n" for segment in result["segments"]), encoding="utf8")


def main():
    """Transcreve pelo caminho mais rápido disponível e guarda no banco.

    Returns:
        int: 0.
    """
    audio = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_AUDIO
    source = "do banco"
    if not os.environ.get("FORCE") and run_database("transcript-find", audio, "--output", RESULT):
        result = json.loads(RESULT.read_text(encoding="utf8"))
        RAW_RESULT.write_text(RESULT.read_text(encoding="utf8"), encoding="utf8")
    else:
        vocabulary = read_vocabulary()
        result, source = transcribe_online(audio, vocabulary), ONLINE_MODEL
        if result is None:
            source = local_model()
            result = transcribe_here(audio, vocabulary, source)
        text = json.dumps(result, ensure_ascii=False, indent=1)
        RAW_RESULT.write_text(text, encoding="utf8")
        RESULT.write_text(text, encoding="utf8")
        run_database("transcript-save", RAW_RESULT, audio, "--model", source)
    write_text(result)
    print("ok", result["duration"], len(result["segments"]), f"({source})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
