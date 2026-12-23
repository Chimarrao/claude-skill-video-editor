#!/usr/bin/env python3
"""Transcreve ../pronto.wav com o tempo de cada palavra (transcription.json e transcription.txt).

Com GROQ_API_KEY no .env, usa o Groq e termina em segundos. Sem a chave, ou quando os créditos do dia acabam, transcreve aqui mesmo:
em pedaços de até 30 s cortados nos silêncios, retomável (rodar de novo até aparecer "transcrição completa"). Áudio trocado é percebido sozinho.

A qualidade vem antes da velocidade: a transcrição daqui usa sempre um modelo large, que leva alguns minutos por minuto de áudio.

Uso: transcribe.py [segundos_por_chamada=130]
    WHISPER_ENGINE=local         não usa o Groq
    vocabulario.txt (opcional)   nomes próprios do vídeo, separados por vírgula
    WHISPER_MODEL=large-v2       outro modelo large, só na transcrição local (padrão: large-v3)
"""

import array
import hashlib
import os
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import project

# Tamanho máximo de cada pedaço, em segundos: a janela que o modelo ouve de uma vez
MAX_CHUNK = 30
# O corte é procurado nos últimos segundos do pedaço, no ponto mais silencioso
CUT_SEARCH = 10
# Duração de cada medida de volume, em segundos
VOLUME_STEP = 0.1
# Pasta dos pedaços já transcritos
CHUNKS_DIR = project.ANIMATION_DIR / "chunks"
# Narração final do vídeo e a versão mono 16 kHz que o modelo usa
NARRATION = project.VIDEO_DIR / "pronto.wav"
# Versão mono em 16 kHz, a que o modelo ouve
MONO_AUDIO = project.ANIMATION_DIR / "a16.wav"
# Nomes que o modelo costuma errar, comuns a todos os vídeos
BASE_VOCABULARY = "Linux, Ubuntu, Debian, Fedora, Arch, Mint, kernel, systemd, apt, snap, Flatpak, SSH, Docker, Windows, GitHub"


def audio_signature(path, model):
    """Identifica o par áudio + modelo; mudou, a transcrição antiga não vale mais.

    Args:
        path (Path): Caminho do arquivo.
        model (str): Modelo de transcrição.

    Returns:
        str: A identificação.
    """
    return hashlib.sha1(Path(path).read_bytes()).hexdigest() + model


def measure_volume(path):
    """Volume do áudio ao longo do tempo.

    Args:
        path (Path): WAV mono de 16 bits.

    Returns:
        list: Uma medida a cada VOLUME_STEP segundos.
    """
    volumes = []
    with wave.open(str(path)) as audio:
        while frames := audio.readframes(int(audio.getframerate() * VOLUME_STEP)):
            samples = array.array("h", frames)
            volumes.append(sum(map(abs, samples)) / len(samples))
    return volumes


def plan_chunks(volumes, duration):
    """Divide o áudio em pedaços sem cortar palavras.

    Args:
        volumes (list): Medidas de measure_volume.
        duration (float): Duração, em segundos.

    Returns:
        list: Pares (início, fim) em segundos. Cada corte fica no meio do trecho mais silencioso.
    """
    chunks, start = [], 0.0
    while duration - start > MAX_CHUNK:
        first, last = round((start + MAX_CHUNK - CUT_SEARCH) / VOLUME_STEP), round((start + MAX_CHUNK) / VOLUME_STEP) - 1
        # soma com os vizinhos: um silêncio de verdade dura mais que uma medida
        quietest = min(range(first, last), key=lambda index: sum(volumes[index - 1:index + 2]))
        cut = round((quietest + 0.5) * VOLUME_STEP, 2)
        chunks.append((start, cut))
        start = cut
    return chunks + [(start, duration)]


def longest_silences(words, count=3):
    """Os maiores silêncios entre palavras, como (duração, início, fim): candidatos à propaganda.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        count (int): Quantidade.

    Returns:
        list: Os silêncios.
    """
    gaps = [(round(after["s"] - before["e"], 1), round(before["e"], 1), round(after["s"], 1)) for before, after in zip(words, words[1:])]
    return sorted(gaps, reverse=True)[:count]


def prepare(model):
    """Converte o áudio e descarta pedaços de uma narração anterior. Devolve a duração em segundos.

    Args:
        model (str): Modelo de transcrição.

    Returns:
        float: Segundos.
    """
    if not NARRATION.exists():
        raise project.ProjectError(f"falta o áudio: {NARRATION}")
    CHUNKS_DIR.mkdir(exist_ok=True)
    signature_file = CHUNKS_DIR / "sig"
    signature = audio_signature(NARRATION, model)
    same_audio = signature_file.exists() and signature_file.read_text() == signature
    if not same_audio:
        for old in CHUNKS_DIR.glob("c*.json"):
            old.replace(old.with_suffix(".json.antigo"))
    if not same_audio or not MONO_AUDIO.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(NARRATION), "-ac", "1", "-ar", "16000", str(MONO_AUDIO)], check=True)
        signature_file.write_text(signature)
    return project.media_duration(MONO_AUDIO)


def transcribe_chunk(model, span, vocabulary):
    """Transcreve um pedaço.

    Args:
        model (WhisperModel): Modelo carregado.
        span (tuple): Início e fim, em segundos.
        vocabulary (str): Nomes que ajudam o reconhecimento.

    Returns:
        list: Segmentos com tempos do áudio inteiro.
    """
    offset, end = span
    with tempfile.TemporaryDirectory() as folder:
        piece = os.path.join(folder, "piece.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(offset), "-t", str(round(end - offset, 2)), "-i", str(MONO_AUDIO), piece], check=True)
        segments, _ = model.transcribe(piece, language="pt", word_timestamps=True, initial_prompt=vocabulary, beam_size=5, condition_on_previous_text=False, vad_filter=False)
        return [
            {
                "s": round(segment.start + offset, 2),
                "e": round(segment.end + offset, 2),
                "text": segment.text.strip(),
                "words": [{"w": word.word.strip(), "s": round(word.start + offset, 2), "e": round(word.end + offset, 2)} for word in segment.words],
            }
            for segment in segments
        ]


def read_vocabulary():
    """Nomes que ajudam o reconhecimento.

    Returns:
        str: Os nomes do vídeo, de vocabulario.txt, seguidos dos comuns a todos.
    """
    extra = project.ANIMATION_DIR / "vocabulario.txt"
    return (extra.read_text(encoding="utf8").strip() + ", " if extra.exists() else "") + BASE_VOCABULARY


def transcribe_online(duration, vocabulary):
    """Transcreve tudo pelo Groq, se der.

    Args:
        duration (float): Duração da narração, em segundos.
        vocabulary (str): Nomes que ajudam o reconhecimento.

    Returns:
        Optional[list]: Os segmentos, ou None quando é preciso transcrever aqui.
    """
    sys.path.insert(0, str(project.skill_root() / "scripts" / "common"))
    import groq_speech

    if os.environ.get("WHISPER_ENGINE") == "local" or not groq_speech.is_available():
        return None
    try:
        phrases = groq_speech.transcribe_file(MONO_AUDIO, duration, vocabulary)
    except groq_speech.SpeechUnavailable as error:
        print(f"Groq indisponível ({error}): transcrevendo aqui")
        return None
    return [
        {"s": phrase["start"], "e": phrase["end"], "text": phrase["text"], "words": [{"w": word["word"], "s": word["start"], "e": word["end"]} for word in phrase["words"]]}
        for phrase in phrases
    ]


def save(segments):
    """Grava a transcrição e mostra um resumo.

    Args:
        segments (list): Frases com s, e, text e words.
    """
    project.write_json(project.ANIMATION_DIR / "transcription.json", {"segments": segments})
    lines = [f"{segment['s']:7.1f}-{segment['e']:7.1f} {segment['text']}" for segment in segments]
    (project.ANIMATION_DIR / "transcription.txt").write_text("\n".join(lines), encoding="utf8")
    words = [word for segment in segments for word in segment["words"]]
    print(f"transcrição completa: {len(words)} palavras; maiores silêncios (duração, início, fim): {longest_silences(words)}")


def main():
    """Transcreve pelo Groq ou, aqui, o que couber no tempo; junta tudo quando termina.

    Returns:
        int: 0 se terminou, 2 se é preciso rodar de novo.
    """
    budget = float(sys.argv[1]) if len(sys.argv) > 1 else 130
    sys.path.insert(0, str(project.skill_root() / "scripts" / "common"))
    from speech_model import pick_local_model

    model_name = pick_local_model(os.environ.get("WHISPER_MODEL"))
    duration, vocabulary = prepare(model_name), read_vocabulary()
    started_here = any(CHUNKS_DIR.glob("c*.json"))
    online = None if started_here else transcribe_online(duration, vocabulary)
    if online:
        save(online)
        return 0
    chunks = plan_chunks(measure_volume(MONO_AUDIO), duration)
    total = len(chunks)
    pending = [index for index in range(total) if not (CHUNKS_DIR / f"c{index:02d}.json").exists()]
    if pending:
        # Na máquina virtual o disco é pequeno: o modelo fica ao lado dos vídeos, se a pasta existir
        shared_cache = project.skill_root().parents[2] / ".hf_cache"
        if shared_cache.is_dir():
            os.environ.setdefault("HF_HOME", str(shared_cache))
        from faster_whisper import WhisperModel

        started = time.time()
        model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
        while pending and time.time() - started < budget:
            index = pending.pop(0)
            project.write_json(CHUNKS_DIR / f"c{index:02d}.json", transcribe_chunk(model, chunks[index], vocabulary))
            print(f"pedaço {index + 1} de {total}", flush=True)
    if pending:
        print(f"faltam {len(pending)} pedaços: rode de novo")
        return 2
    save([segment for index in range(total) for segment in project.read_json(CHUNKS_DIR / f"c{index:02d}.json")])
    return 0


if __name__ == "__main__":
    project.run_cli(main)
