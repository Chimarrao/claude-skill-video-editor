"""Apoio aos testes: carrega módulos pelo caminho e fabrica mídia sintética."""

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "template" / "webdoc_engine"
# Pastas cujos módulos se importam pelo nome
MODULE_FOLDERS = ("scripts", "scripts/images", "scripts/capcut", "scripts/kdenlive", "scripts/common", "scripts/backup", "scripts/news", "scripts/quality", "scripts/broll", "scripts/shorts", "scripts/preview", "scripts/audio", "template", "template/webdoc_engine")
for folder in MODULE_FOLDERS:
    sys.path.append(str(ROOT / folder))

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="precisa do ffmpeg")
needs_tesseract = pytest.mark.skipif(not shutil.which("tesseract"), reason="precisa do tesseract")


def load(relative_path):
    """Importa um arquivo da skill pelo caminho, com nome único (há arquivos de mesmo nome em pastas diferentes).

    Args:
        relative_path (str): Caminho a partir da raiz da skill.

    Returns:
        module: O módulo.
    """
    name = "skill_" + re.sub(r"\W", "_", relative_path)
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def run_script(relative_path, *arguments, cwd=None, check=True, **environment):
    """Roda um script da skill como na linha de comando.

    Args:
        relative_path (str): Caminho a partir da raiz da skill.
        *arguments (Any): Argumentos do script.
        cwd (Path): Pasta de execução.
        check (bool): Falha se o script falhar.
        **environment (Any): Variáveis de ambiente.

    Returns:
        subprocess.CompletedProcess: O resultado.
    """
    import os

    command = [sys.executable if relative_path.endswith(".py") else "bash", str(ROOT / relative_path), *map(str, arguments)]
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, env={**os.environ, **{key: str(value) for key, value in environment.items()}})
    if check:
        assert result.returncode == 0, result.stdout + result.stderr
    return result


def ffmpeg(*arguments):
    """Roda o ffmpeg em silêncio.

    Args:
        *arguments (Any): Argumentos do ffmpeg.
    """
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, arguments)], check=True)


def make_video(path, seconds=2, size="320x180", source="testsrc2", fps=30):
    """Vídeo de teste com som.

    Args:
        path (Path): Caminho do arquivo.
        seconds (float): Tempo, em segundos.
        size (str): Tamanho, como 320x180.
        source (str): Imagem gerada pelo ffmpeg.
        fps (float): Quadros por segundo.

    Returns:
        Path: O arquivo.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    picture = f"color={source.split('=')[1]}:s={size}:r={fps}:d={seconds}" if source.startswith("color=") else f"{source}=s={size}:r={fps}:d={seconds}"
    ffmpeg("-f", "lavfi", "-i", picture, "-f", "lavfi", "-i", f"sine=f=440:r=48000:d={seconds}", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path)
    return path


def make_tone(path, seconds=1, frequency=440):
    """Áudio de teste.

    Args:
        path (Path): Caminho do arquivo.
        seconds (float): Tempo, em segundos.
        frequency (int): Frequência, em hertz.

    Returns:
        Path: O arquivo.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg("-f", "lavfi", "-i", f"sine=f={frequency}:r=48000:d={seconds}", path)
    return path


def write_json(path, data):
    """Grava um JSON, criando a pasta.

    Args:
        path (Path): Caminho do arquivo.
        data (Any): Conteúdo a gravar.

    Returns:
        Path: O arquivo.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    return path


def read_json(path):
    """Lê um JSON.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        Any: O conteúdo.
    """
    return json.loads(Path(path).read_text(encoding="utf8"))


def transcription(sentence, start=0.0, word_length=0.3, gap=0.1):
    """Transcrição de uma frase, com palavras igualmente espaçadas.

    Args:
        sentence (str): A frase.
        start (float): Início, em segundos.
        word_length (float): Duração de cada palavra, em segundos.
        gap (float): Pausa, em segundos.

    Returns:
        dict: A transcrição.
    """
    words = []
    for word in sentence.split():
        words.append({"w": word, "s": round(start, 2), "e": round(start + word_length, 2)})
        start += word_length + gap
    return {"segments": [{"s": words[0]["s"], "e": words[-1]["e"], "text": sentence, "words": words}]}
