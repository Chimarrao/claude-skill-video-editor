#!/usr/bin/env python3
"""Aviso de B-roll repetido: trecho que já saiu em outro vídeo do canal.

Cada vídeo montado anota os trechos que usou em private/broll_usado.json. O plano novo é comparado com essa lista:
    MESMO TRECHO   mesma fonte, nos mesmos segundos
    MESMA IMAGEM   outro arquivo, mas os quadros são iguais (o mesmo vídeo baixado de outro canal, por exemplo)
Usar a mesma fonte em outro ponto é normal e não vira aviso; a contagem sai só no resumo.

É AVISO, nunca reprova: às vezes repetir é a escolha certa.

Uso:
  gate_reused_broll.py                      compara o plano
  gate_reused_broll.py --register           anota os trechos deste vídeo (o assemble.sh faz no fim)
  gate_reused_broll.py --import PASTA...    anota vídeos já prontos (pasta animacao/ de cada um)
Variável: BROLL_REGISTRY=arquivo   usa outra lista (os testes usam)
"""

import ast
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import origins
import project

# Pontos de cada clipe guardados como impressão digital, em parte da duração
SAMPLES = (0.2, 0.5, 0.8)
# Segundos em comum para contar como o mesmo trecho
MIN_SHARED = 0.7
# Bits diferentes aceitos entre duas impressões (de 256): o mesmo papel de parede com outra janela aberta já passa disso
MAX_DISTANCE = 10
# Quadro liso demais (tela preta, terminal vazio) combina com qualquer outro: contraste mínimo, em desvio de cinza
MIN_CONTRAST = 14
# Dimensões em que o quadro é reduzido para a impressão digital
PRINT_WIDTH, PRINT_HEIGHT = 17, 16


def registry_file():
    """Lista dos trechos usados, por vídeo. Fica fora do git.

    Returns:
        Path: O arquivo.
    """
    return Path(os.environ.get("BROLL_REGISTRY") or project.skill_root() / "private" / "broll_usado.json")


def fingerprint(path, second):
    """Impressão digital de um quadro: diz, ponto a ponto, se a imagem clareia ou escurece para a direita.

    Args:
        path (Path): O vídeo.
        second (float): Instante, em segundos.

    Returns:
        Optional[str]: 256 bits em hexadecimal, ou None se o quadro é liso demais.
    """
    # O recorte tira legenda de rodapé e barra do sistema, que mudam de um arquivo para outro
    command = ["ffmpeg", "-v", "error", "-ss", f"{second:.2f}", "-i", str(path), "-frames:v", "1", "-vf", f"crop=iw*0.9:ih*0.8,scale={PRINT_WIDTH}:{PRINT_HEIGHT}:flags=area,format=gray", "-f", "rawvideo", "-"]
    raw = subprocess.run(command, capture_output=True).stdout
    if len(raw) != PRINT_WIDTH * PRINT_HEIGHT:
        return None
    frame = np.frombuffer(raw, np.uint8).reshape(PRINT_HEIGHT, PRINT_WIDTH).astype(int)
    if frame.std() < MIN_CONTRAST:
        return None
    return np.packbits(frame[:, 1:] > frame[:, :-1]).tobytes().hex()


def distance(first, second):
    """Bits diferentes entre duas impressões digitais.

    Args:
        first (str): Uma.
        second (str): Outra.

    Returns:
        int: De 0 (iguais) a 256.
    """
    return (int(first, 16) ^ int(second, 16)).bit_count() if hasattr(int, "bit_count") else bin(int(first, 16) ^ int(second, 16)).count("1")


def describe_clips(clips, sources, videos_dir, find_origin):
    """Trechos de um plano no formato da lista.

    Args:
        clips (list): Clipes do plano.
        sources (dict): ID do vídeo por letra.
        videos_dir (Path): Pasta dos arquivos.
        find_origin (Callable): Devolve o ID original de um arquivo recortado.

    Returns:
        list: Um dicionário por trecho: id, in, out, t, cut e prints.
    """

    def describe(clip):
        """Um trecho do plano.

        Args:
            clip (dict): Clipe do plano.

        Returns:
            dict: O trecho, com as impressões digitais que der para ler.
        """
        source = sources[clip["src"]]
        try:
            path = project.find_source(source, videos_dir)
            prints = [fingerprint(path, clip["in"] + (clip["out"] - clip["in"]) * part) for part in SAMPLES]
        except project.ProjectError:
            prints = []
        # Arquivo recortado começa a contar de outro ponto: o tempo dele não serve para comparar com o original
        return {"id": find_origin(source), "in": clip["in"], "out": clip["out"], "t": clip["t"], "cut": find_origin(source) != source, "prints": prints}

    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(describe, clips))


def same_excerpt(first, second):
    """True se dois trechos são da mesma fonte e se cruzam.

    Args:
        first (dict): Um trecho.
        second (dict): Outro.

    Returns:
        bool: True se é o mesmo.
    """
    shared = min(first["out"], second["out"]) - max(first["in"], second["in"])
    return first["id"] == second["id"] and not first["cut"] and not second["cut"] and shared >= MIN_SHARED


def same_image(first, second):
    """True se os trechos mostram a mesma coisa, mesmo vindo de arquivos diferentes.

    Args:
        first (dict): Um trecho.
        second (dict): Outro.

    Returns:
        bool: True se pelo menos dois quadros combinam.
    """
    matches = sum(any(other and distance(print_, other) <= MAX_DISTANCE for other in second["prints"]) for print_ in first["prints"] if print_)
    return matches >= 2


def find_repeats(excerpts, registry, video):
    """Trechos que já saíram em outros vídeos.

    Args:
        excerpts (list): Trechos do plano novo.
        registry (dict): Trechos por vídeo.
        video (str): Nome do vídeo atual, que não conta.

    Returns:
        list: Quádruplas (número do clipe, tipo, vídeo anterior, trecho anterior).
    """
    found = []
    for number, excerpt in enumerate(excerpts, start=1):
        for name, used in registry.items():
            if name == video:
                continue
            match = next((("MESMO TRECHO", other) for other in used if same_excerpt(excerpt, other)), None)
            match = match or next((("MESMA IMAGEM", other) for other in used if same_image(excerpt, other)), None)
            if match:
                found.append((number, match[0], name, match[1]))
    return found


def read_sources(blocks_file):
    """O dicionário SRC de um blocks.py, sem executar o arquivo.

    Args:
        blocks_file (Path): O arquivo.

    Returns:
        dict: ID do vídeo por letra.
    """
    for node in ast.parse(blocks_file.read_text(encoding="utf8")).body:
        if isinstance(node, ast.Assign) and any(getattr(target, "id", "") == "SRC" for target in node.targets):
            return ast.literal_eval(node.value)
    return {}


def import_video(folder):
    """Trechos de um vídeo já pronto.

    Args:
        folder (Path): Pasta animacao/ dele.

    Returns:
        tuple: Nome do vídeo e trechos.
    """
    video_dir = folder.parent
    settings = project.read_json(folder / "projeto.json", {})
    cuts = project.read_json(video_dir / "Assets" / "origens.json", {})
    clips = project.read_json(folder / "plan.json")["clips"]
    excerpts = describe_clips(clips, read_sources(folder / "blocks.py"), video_dir / "Assets" / "videos", lambda name: cuts.get(name, name))
    return settings.get("nome") or video_dir.name, excerpts


def main():
    """Compara, anota ou importa.

    Returns:
        int: Sempre 0: é aviso.
    """
    registry = project.read_json(registry_file(), {})
    if "--import" in sys.argv:
        for folder in map(Path, sys.argv[sys.argv.index("--import") + 1 :]):
            name, registry[name] = import_video(folder)
            print(f"anotado: {name} ({len(registry[name])} trechos)")
        registry_file().parent.mkdir(exist_ok=True)
        project.write_json(registry_file(), registry, indent=0)
        return 0
    import blocks

    video = project.load_config()["nome"]
    clips = project.read_json(project.ANIMATION_DIR / "plan.json")["clips"]
    excerpts = describe_clips(clips, blocks.SRC, project.VIDEO_DIR / "Assets" / "videos", origins.original_id)
    if "--register" in sys.argv:
        registry[video] = excerpts
        registry_file().parent.mkdir(exist_ok=True)
        project.write_json(registry_file(), registry, indent=0)
        print(f"B-roll anotado: {len(excerpts)} trechos de «{video}»")
        return 0
    repeats = find_repeats(excerpts, registry, video)
    for number, kind, name, other in repeats:
        print(f"  ?? g{number:02d} {clips[number - 1]['t']:.1f}s fonte {clips[number - 1]['src']}: {kind} de «{name}», em {other['t']:.0f}s")
    others = {excerpt["id"] for name, used in registry.items() if name != video for excerpt in used}
    known = {excerpt["id"] for excerpt in excerpts} & others
    print(f"AVISO DE REPETIDO: {len(repeats)} clipe(s) já usados em outro vídeo; {len(known)} fonte(s) conhecidas; {len([name for name in registry if name != video])} vídeo(s) na lista")
    return 0


if __name__ == "__main__":
    project.run_cli(main)
