#!/usr/bin/env python3
"""Transcreve ../pronto.wav com o tempo de cada palavra (transcription.json e transcription.txt).

Trabalha em pedaços de 60 s e é retomável: rodar de novo até aparecer "transcrição completa".
Áudio trocado é percebido sozinho (os pedaços antigos são postos de lado).

Uso: transcribe.py [segundos_por_chamada=130]
    vocabulario.txt (opcional)   nomes próprios do vídeo, separados por vírgula
    WHISPER_MODEL=medium         troca o modelo (padrão: small)
"""

import hashlib
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import project

# Tamanho de cada pedaço, em segundos
CHUNK_SECONDS = 60
# Pasta dos pedaços já transcritos
CHUNKS_DIR = project.ANIMATION_DIR / "chunks"
# Narração final do vídeo e a versão mono 16 kHz que o modelo usa
NARRATION = project.VIDEO_DIR / "pronto.wav"
MONO_AUDIO = project.ANIMATION_DIR / "a16.wav"
# Nomes que o modelo costuma errar, comuns a todos os vídeos
BASE_VOCABULARY = "Linux, Ubuntu, Debian, Fedora, Arch, Mint, kernel, systemd, apt, snap, Flatpak, SSH, Docker, Windows, GitHub"


def audio_signature(path, model):
    """Identifica o par áudio + modelo; mudou, a transcrição antiga não vale mais."""
    return hashlib.sha1(Path(path).read_bytes()).hexdigest() + model


def chunk_count(duration):
    """Quantos pedaços cobrem `duration` (uma sobra menor que 0,05 s não conta)."""
    return int(duration // CHUNK_SECONDS) + (duration % CHUNK_SECONDS > 0.05)


def longest_silences(words, count=3):
    """Os maiores silêncios entre palavras, como (duração, início, fim): candidatos à propaganda."""
    gaps = [(round(after["s"] - before["e"], 1), round(before["e"], 1), round(after["s"], 1)) for before, after in zip(words, words[1:])]
    return sorted(gaps, reverse=True)[:count]


def prepare(model):
    """Converte o áudio e descarta pedaços de uma narração anterior. Devolve a duração em segundos."""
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


def transcribe_chunk(model, index, vocabulary):
    """Transcreve um pedaço e devolve os segmentos com tempos relativos ao áudio inteiro."""
    offset = index * CHUNK_SECONDS
    with tempfile.TemporaryDirectory() as folder:
        piece = os.path.join(folder, "piece.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(offset), "-t", str(CHUNK_SECONDS), "-i", str(MONO_AUDIO), piece], check=True)
        segments, _ = model.transcribe(piece, language="pt", word_timestamps=True, initial_prompt=vocabulary, beam_size=3, vad_filter=False)
        return [
            {
                "s": round(segment.start + offset, 2),
                "e": round(segment.end + offset, 2),
                "text": segment.text.strip(),
                "words": [{"w": word.word.strip(), "s": round(word.start + offset, 2), "e": round(word.end + offset, 2)} for word in segment.words],
            }
            for segment in segments
        ]


def main():
    """Transcreve o que couber no tempo e junta tudo quando termina."""
    budget = float(sys.argv[1]) if len(sys.argv) > 1 else 130
    model_name = os.environ.get("WHISPER_MODEL", "small")
    total = chunk_count(prepare(model_name))
    pending = [index for index in range(total) if not (CHUNKS_DIR / f"c{index:02d}.json").exists()]
    if pending:
        # Na máquina virtual o disco é pequeno: o modelo fica ao lado dos vídeos, se a pasta existir
        shared_cache = project.skill_root().parents[2] / ".hf_cache"
        if shared_cache.is_dir():
            os.environ.setdefault("HF_HOME", str(shared_cache))
        from faster_whisper import WhisperModel

        started = time.time()
        extra = project.ANIMATION_DIR / "vocabulario.txt"
        vocabulary = (extra.read_text(encoding="utf8").strip() + ", " if extra.exists() else "") + BASE_VOCABULARY
        model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
        while pending and time.time() - started < budget:
            index = pending.pop(0)
            project.write_json(CHUNKS_DIR / f"c{index:02d}.json", transcribe_chunk(model, index, vocabulary))
            print(f"pedaço {index + 1} de {total}", flush=True)
    if pending:
        print(f"faltam {len(pending)} pedaços: rode de novo")
        return 2
    segments = [segment for index in range(total) for segment in project.read_json(CHUNKS_DIR / f"c{index:02d}.json")]
    project.write_json(project.ANIMATION_DIR / "transcription.json", {"segments": segments})
    lines = [f"{segment['s']:7.1f}-{segment['e']:7.1f} {segment['text']}" for segment in segments]
    (project.ANIMATION_DIR / "transcription.txt").write_text("\n".join(lines), encoding="utf8")
    words = [word for segment in segments for word in segment["words"]]
    print(f"transcrição completa: {len(words)} palavras; maiores silêncios (duração, início, fim): {longest_silences(words)}")
    return 0


if __name__ == "__main__":
    project.run_cli(main)
