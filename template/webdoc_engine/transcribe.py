#!/usr/bin/env python3
"""Transcreve ../pronto.wav com o tempo de cada palavra (transcription.json e transcription.txt).

Com GROQ_API_KEY no .env, usa o Groq e termina em segundos. Sem a chave, ou quando os créditos do dia acabam, transcreve aqui mesmo:
em pedaços de até 30 s cortados nos silêncios, retomável (rodar de novo até aparecer "transcrição completa"). Áudio trocado é percebido sozinho.

A qualidade vem antes da velocidade: a transcrição daqui usa sempre um modelo large, que leva alguns minutos por minuto de áudio.

O Groq às vezes pula um trecho quando recebe os nomes do vídeo: intervalo longo que tem som é transcrito de novo, sem os nomes.
Com o mesmo áudio, a transcrição pronta é aproveitada, e correções feitas à mão em transcription.json não se perdem.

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
# Intervalo entre palavras, em segundos, a partir do qual se confere se a fala foi pulada
HOLE_SECONDS = 3.0
# O intervalo tem fala quando esta parte dele passa do volume mínimo (fração do volume típico da narração)
HOLE_SPOKEN_SHARE = 0.35
# Volume mínimo de fala, em fração do volume típico
HOLE_MIN_VOLUME = 0.3
# Folga de áudio antes e depois do intervalo pulado, em segundos: dá contexto ao modelo
HOLE_MARGIN = 12.0
# Pasta dos pedaços já transcritos
CHUNKS_DIR = project.ANIMATION_DIR / "chunks"
# Marca de que o Groq já transcreveu este áudio
ONLINE_DONE = CHUNKS_DIR / "online.ok"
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
        if ONLINE_DONE.exists():
            ONLINE_DONE.replace(ONLINE_DONE.with_suffix(".antigo"))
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
        segments = from_groq(groq_speech.transcribe_file(MONO_AUDIO, duration, vocabulary))
        return fill_holes(segments, measure_volume(MONO_AUDIO), lambda offset, length: from_groq(groq_speech.transcribe_block(MONO_AUDIO, offset, length)))
    except groq_speech.SpeechUnavailable as error:
        print(f"Groq indisponível ({error}): transcrevendo aqui")
        return None


def spoken_holes(words, volumes):
    """Intervalos longos entre palavras em que o áudio tem fala: trechos que o modelo pulou.

    Args:
        words (list): Palavras da transcrição, em ordem.
        volumes (list): Medidas de measure_volume.

    Returns:
        list: Pares (início, fim), em segundos.
    """
    minimum = sorted(volumes)[len(volumes) // 2] * HOLE_MIN_VOLUME
    edges = [(before["e"], after["s"]) for before, after in zip(words, words[1:])]
    holes = []
    for start, end in edges:
        if end - start < HOLE_SECONDS:
            continue
        inside = volumes[round(start / VOLUME_STEP):round(end / VOLUME_STEP)]
        if sum(volume > minimum for volume in inside) > HOLE_SPOKEN_SHARE * len(inside):
            holes.append((start, end))
    return holes


def insert_words(segments, hole, phrases):
    """Encaixa num intervalo as palavras que faltavam, sem repetir as das pontas.

    Args:
        segments (list): Frases da transcrição.
        hole (tuple): Início e fim do intervalo, em segundos.
        phrases (list): Frases do trecho transcrito de novo.

    Returns:
        list: As frases, em ordem.
    """
    start, end = hole
    found = [{**phrase, "words": [word for word in phrase["words"] if start - 0.05 <= word["s"] and word["e"] <= end + 0.05]} for phrase in phrases]
    pieces = []
    for segment in segments:
        # A frase que atravessa o intervalo é dividida nele
        for words in ([word for word in segment["words"] if word["s"] < end - 0.01], [word for word in segment["words"] if word["s"] >= end - 0.01]):
            pieces.append({**segment, "words": words})
    joined = [piece for piece in pieces + found if piece["words"]]
    joined = [{"s": piece["words"][0]["s"], "e": piece["words"][-1]["e"], "text": " ".join(word["w"] for word in piece["words"]), "words": piece["words"]} for piece in joined]
    return sorted(joined, key=lambda piece: piece["s"])


def fill_holes(segments, volumes, transcribe):
    """Transcreve de novo, sem os nomes do vídeo, os trechos falados que ficaram sem palavras.

    Args:
        segments (list): Frases da transcrição.
        volumes (list): Medidas de measure_volume.
        transcribe (callable): Recebe início e duração e devolve as frases do trecho.

    Returns:
        list: As frases, com os trechos recuperados.
    """
    for start, end in spoken_holes([word for segment in segments for word in segment["words"]], volumes):
        offset = max(0.0, start - HOLE_MARGIN)
        segments = insert_words(segments, (start, end), transcribe(offset, end + HOLE_MARGIN - offset))
        print(f"trecho pulado recuperado: {start:.1f}s a {end:.1f}s")
    return segments


def from_groq(phrases):
    """Converte as frases do Groq para o formato da transcrição.

    Args:
        phrases (list): Frases com start, end, text e words.

    Returns:
        list: Frases com s, e, text e words.
    """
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
    if ONLINE_DONE.exists() and (project.ANIMATION_DIR / "transcription.json").exists():
        print("transcrição completa (a mesma de antes: o áudio não mudou)")
        return 0
    started_here = any(CHUNKS_DIR.glob("c*.json"))
    online = None if started_here else transcribe_online(duration, vocabulary)
    if online:
        save(online)
        ONLINE_DONE.touch()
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
