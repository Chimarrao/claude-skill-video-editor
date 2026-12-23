#!/usr/bin/env python3
"""News, passo 4a: projeto do CapCut só com cortes. Uma única trilha de vídeo, com o som no próprio vídeo, a 60 quadros por segundo.

Uso: build_news_draft.py <fundido.mov> <cuts.json> "News NN - tema" [--denoise 0.85] [--force]
Nunca sobrescreve um projeto existente: sai com código 4.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "capcut"))
import draft_project  # noqa: E402
from draft_format import CANVAS_HEIGHT, CANVAS_WIDTH, MICROSECONDS, DraftFactory, copy_media, cover_scale, frames_to_us, new_id, probe_video, span  # noqa: E402

# Quadros por segundo
FPS = 60
# Redução de ruído que o usuário aplica à mão
DEFAULT_DENOISE = 0.85
# Código de saída quando o projeto já existe
PROJECT_EXISTS = 4
# Campos que o CapCut grava ao ligar "Reduzir ruído" num clipe
DENOISE_FIELDS = {
    "type": "realtime_denoise", "is_denoise": True, "denoise_mode": 1.0, "sami_name": "denoise_v2", "sami_version": "1.0", "sami_type": 2, "is_from_hd_sounds": False,
    "path": "/Applications/CapCut.app/Contents/MacOS/../Resources/audiosami/unet_denoise_44k_music_model_v1.0.model",
}


def kept_segments(factory, media, kept, denoise):
    """Um segmento por trecho mantido, encostados um no outro. Devolve (segmentos, total de quadros).

    Args:
        factory (DraftFactory): Fábrica de segmentos e materiais.
        media (Path): Pasta media/ do rascunho.
        kept (list): Trechos mantidos, como pares (início, fim).
        denoise (bool): Liga a redução de ruído.

    Returns:
        tuple: Segmentos e total de quadros.
    """
    seconds, width, height = probe_video(media)
    segments, position = [], 0
    for start, end in kept:
        first, frames = round(start * FPS), round(end * FPS) - round(start * FPS)
        if frames <= 0:
            continue
        length = frames_to_us(frames, FPS)
        material = factory.add_video(media.name, seconds, width, height, has_audio=True)
        source, target = span(frames_to_us(first, FPS), length), span(frames_to_us(position, FPS), length)
        segment = factory.video_segment(material, source, target, scale=cover_scale(width, height), volume=1.0)
        if denoise > 0:
            effect = {**DENOISE_FIELDS, "id": new_id(), "denoise_rate": denoise}
            factory.materials.setdefault("realtime_denoises", []).append(effect)
            segment["extra_material_refs"].append(effect["id"])
        segments.append(segment)
        position += frames
    return segments, position


def main():
    """Cria o projeto do CapCut com os trechos mantidos; nunca sobrescreve um existente."""
    parser = argparse.ArgumentParser(description="Projeto do CapCut só com cortes")
    parser.add_argument("merged", type=Path)
    parser.add_argument("cuts", type=Path)
    parser.add_argument("name")
    parser.add_argument("--denoise", type=float, default=DEFAULT_DENOISE, help="redução de ruído, de 0 a 1; 0 desliga")
    parser.add_argument("--force", action="store_true", help="roda mesmo com o CapCut aberto (ele reescreve rascunhos abertos)")
    options = parser.parse_args()
    if subprocess.run(["pgrep", "-x", "CapCut"], capture_output=True).returncode == 0 and not options.force:
        sys.exit("O CapCut está aberto (ele reescreve drafts abertos). Feche-o ou use --force.")
    if (draft_project.DRAFTS / options.name).exists():
        print(f"JÁ EXISTE um projeto «{options.name}» — não sobrescrevo. Renomeie na mão ou escolha outro nome.")
        sys.exit(PROJECT_EXISTS)
    media, kept = options.merged.resolve(), json.loads(options.cuts.read_text(encoding="utf8"))["kept"]
    project = draft_project.prepare_folder(options.name)
    copy_media(media, project / "media" / media.name)
    model = json.loads((project / "draft_info.json").read_text(encoding="utf8"))
    meta = json.loads((project / "draft_meta_info.json").read_text(encoding="utf8"))
    factory = DraftFactory(model)
    segments, frames = kept_segments(factory, media, kept, options.denoise)
    cover = project / "draft_cover.jpg"
    command = ["ffmpeg", "-v", "error", "-y", "-ss", f"{kept[0][0] + 1:.2f}", "-i", str(media), "-frames:v", "1", "-vf", f"scale={CANVAS_WIDTH}:{CANVAS_HEIGHT}", str(cover)]
    subprocess.run(command, check=True)
    canvas = {**model.get("canvas_config", {}), "width": CANVAS_WIDTH, "height": CANVAS_HEIGHT, "ratio": "original"}
    total = frames_to_us(frames, FPS)
    draft_project.save(project, model, options.name, total, factory.materials, [factory.track("", segments)], meta, fps=float(FPS), canvas_config=canvas)
    print(f"[capcut] OK «{options.name}» · {total / MICROSECONDS:.1f}s · {len(segments)} trechos em UMA trilha · {FPS} fps · {project}")


if __name__ == "__main__":
    main()
