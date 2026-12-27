#!/usr/bin/env python3
"""Monta um projeto novo no CapCut a partir de uma receita JSON: voz, B-roll com velocidade por trecho e overlay com transparência.

Uso: build_draft.py spec.json [--no-backup] [--force]
  --no-backup  apaga o rascunho anterior de mesmo nome em vez de guardar uma cópia
  --force      roda mesmo com o CapCut aberto (ele reescreve rascunhos abertos)

spec.json:
  name            nome do projeto
  voice           áudio da narração
  filler          vídeo de fundo contínuo (opcional)
  overlay         vídeo com transparência, ou overlay_parts: [{file, start, duration}]
  clips           [{file, in, out, speed, t_start, item}]: trecho da fonte, velocidade e posição no vídeo, em segundos
  sfx             {file, volume}: trilha de efeitos (opcional)
  brand           música, avatar, propaganda e vinheta (opcional; precisa do pacote privado). O que a receita não disser vem do
                  config.json da pasta dela, ou do da skill: pack, music, music_file, music_volume, ending e avatar
  cover_frame     imagem da capa (opcional)
  windows         janelas do plano, só para o resumo por item

Trilhas, de baixo para cima: "filler" cobre o vídeo inteiro, porque o CapCut não aceita vazio na primeira trilha; "clips" pode ter buracos;
"overlay" fica por cima; "narration" é o áudio.
Formato do CapCut: ids em UUID maiúsculo, tempos em microssegundos e mídia copiada para <rascunho>/media.
Variáveis: CAPCUT_DRAFTS_DIR (pasta dos rascunhos), CAPCUT_TEST=1 (atalho em vez de cópia), CAPCUT_RESUME=1 (aproveita mídia já copiada)."""

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "common")]
import brand  # noqa: E402
import broll_report  # noqa: E402
import channel_config  # noqa: E402
import draft_project  # noqa: E402
from background import RetiredBackground, check_background, default_background  # noqa: E402
from draft_format import FPS, MICROSECONDS, DraftFactory, audio_duration, copy_media, cover_scale, frames_to_us, probe_video, span, span_end, to_frames, to_us  # noqa: E402

# Acima desta duração, em segundos, o preenchimento é usado até o último quadro
LONG_FILLER_SECONDS = 120
# Sobreposição entre clipes vizinhos, em quadros, atribuída a arredondamento
MAX_ROUNDING_OVERLAP = 3
# Nome da narração dentro do rascunho
NARRATION = "voice_narration.wav"


@dataclass
class PlacedClip:
    """Clipe de B-roll já na linha do tempo; `first` e `end` em quadros, `end` fora."""

    first: int
    end: int
    segment: dict
    item: str
    name: str
    source_in: float
    source_out: float
    speed: float


def require(condition, message):
    """Interrompe com uma mensagem clara quando a receita está errada.

    Args:
        condition (bool): Condição que precisa ser verdadeira.
        message (str): Texto mostrado ao usuário.
    """
    if not condition:
        raise SystemExit(message)


def clip_zoom(spec, name):
    """Ampliação extra pedida para um arquivo, para tirar bordas; 1 se não há.

    Args:
        spec (dict): Receita da montagem.
        name (str): Nome do arquivo.

    Returns:
        float: A ampliação.
    """
    return next((float(zoom) for fragment, zoom in (spec.get("clip_zoom") or {}).items() if fragment in name), 1.0)


def place_clip(factory, spec, clip, media, total_frames):
    """Copia um clipe da receita e o põe na linha do tempo, em quadros inteiros.

    Args:
        factory (DraftFactory): Fábrica de segmentos e materiais.
        spec (dict): Receita da montagem.
        clip (dict): Clipe do plano.
        media (Path): Pasta media/ do rascunho.
        total_frames (int): Duração do vídeo, em quadros.

    Returns:
        PlacedClip: O clipe na linha do tempo.
    """
    source = Path(clip["file"])
    require(source.exists(), f"clipe não encontrado: {source}")
    copy_media(source, media / source.name)
    file_seconds, width, height = probe_video(source)
    speed, begin, finish = float(clip.get("speed", 1.0)), float(clip["in"]), float(clip["out"])
    require(0 <= begin < finish <= file_seconds + 0.05, f"trecho fora do arquivo: {source.name} {begin}-{finish} (dur {file_seconds:.1f})")
    first = to_frames(clip["t_start"])
    end = min(first + max(1, to_frames((finish - begin) / speed)), total_frames)
    length = frames_to_us(end - first)
    material = factory.add_video(source.name, file_seconds, width, height)
    scale = cover_scale(width, height) * clip_zoom(spec, source.name)
    segment = factory.video_segment(material, span(to_us(begin), int(round(length * speed))), span(frames_to_us(first), length), speed, scale)
    return PlacedClip(first, end, segment, clip.get("item", ""), source.name, begin, finish, speed)


def trim_overlaps(clips):
    """Apara de 1 a 3 quadros de sobreposição, que são arredondamento; mais que isso é erro da receita.

    Args:
        clips (list): Clipes do plano.
    """
    for clip, following in zip(clips, clips[1:]):
        overlap = clip.end - following.first
        if 0 < overlap <= MAX_ROUNDING_OVERLAP and clip.end - clip.first > overlap:
            target = clip.segment["target_timerange"]
            target["duration"] -= frames_to_us(overlap)
            clip.segment["source_timerange"]["duration"] = int(round(target["duration"] * clip.speed))
            clip.end = following.first
        require(clip.end <= following.first, f"clipes sobrepostos na timeline: {clip.name} e {following.name}")


def filler_segments(factory, spec, media, total_frames):
    """Fundo contínuo, repetido quantas vezes for preciso; a última cópia é aparada.

    Args:
        factory (DraftFactory): Fábrica de segmentos e materiais.
        spec (dict): Receita da montagem.
        media (Path): Pasta media/ do rascunho.
        total_frames (int): Duração do vídeo, em quadros.

    Returns:
        list: Os segmentos.
    """
    try:
        source = check_background(spec.get("filler") or default_background())
    except RetiredBackground as error:
        raise SystemExit(f"!! {error}") from error
    require(source.exists(), f"vídeo de preenchimento não encontrado: {source}")
    seconds, width, height = probe_video(source)
    copy_media(source, media / source.name)
    # Num arquivo curto, o último quadro pode não existir
    available = max(1, to_frames(seconds) - (0 if seconds > LONG_FILLER_SECONDS else 1))
    segments, cursor, position = [], 0, 0
    while cursor < total_frames:
        frames = min(available, total_frames - cursor)
        length = frames_to_us(frames)
        material = factory.add_video(source.name, seconds, width, height, label="FILLER")
        segments.append(factory.video_segment(material, span(0, length), span(position, length), scale=cover_scale(width, height)))
        cursor += frames
        # Soma as durações já arredondadas, para não sobrar vão entre as cópias
        position += length
    return segments


def overlay_parts(spec):
    """Partes do overlay com transparência; vazio se a receita não tem overlay.

    Args:
        spec (dict): Receita da montagem.

    Returns:
        list: As partes.
    """
    if spec.get("overlay_parts"):
        return spec["overlay_parts"]
    if not spec.get("overlay"):
        return []
    return [{"file": spec["overlay"], "start": 0.0, "duration": probe_video(spec["overlay"])[0]}]


def overlay_segments(factory, spec, parts, media, total_frames, voice_seconds):
    """Um segmento para cada cruzamento entre as partes e as janelas pedidas (overlay_segments, ou o vídeo todo).

    Args:
        factory (DraftFactory): Fábrica de segmentos e materiais.
        spec (dict): Receita da montagem.
        parts (list): Partes do overlay.
        media (Path): Pasta media/ do rascunho.
        total_frames (int): Duração do vídeo, em quadros.
        voice_seconds (float): Duração da narração, em segundos.

    Returns:
        list: Os segmentos.
    """
    files = []
    for part in parts:
        source = Path(part["file"])
        seconds, width, height = probe_video(source)
        copy_media(source, media / source.name)
        files.append((factory.add_video(source.name, seconds, width, height, overlay=True), float(part["start"]), float(part["start"]) + float(part["duration"])))
    windows = spec.get("overlay_segments") or [[0, min(files[-1][2], voice_seconds)]]
    segments = []
    for window_start, window_end in windows:
        for material, part_start, part_end in files:
            first = to_frames(max(window_start, part_start))
            end = min(to_frames(min(window_end, part_end)), total_frames)
            if end <= first:
                continue
            length = frames_to_us(end - first)
            source = span(frames_to_us(first - to_frames(part_start)), length)
            segments.append(factory.video_segment(material, source, span(frames_to_us(first), length), layer=2, overlay=True))
    return segments


def custom_promo(factory, settings, media):
    """Propaganda própria (vídeo mudo + áudio) nos formatos que brand.apply espera; None se a receita não tem.

    Args:
        factory (DraftFactory): Fábrica de segmentos e materiais.
        settings (dict): Opções da receita.
        media (Path): Pasta media/ do rascunho.

    Returns:
        Optional[dict]: A propaganda, ou None.
    """
    if settings.get("promo_t") is None or not settings.get("custom_promo"):
        return None
    video, audio = Path(settings["custom_promo"]["video"]), Path(settings["custom_promo"]["audio"])
    seconds, width, height = probe_video(video)
    copy_media(video, media / video.name)
    copy_media(audio, media / audio.name)
    duration = to_us(seconds)
    material = factory.add_video(video.name, seconds, width, height)
    video_segment = factory.video_segment(material, span(0, duration), span(to_us(settings["promo_t"]), duration), scale=cover_scale(width, height))
    audio_segment = factory.audio_segment(audio.name, to_us(audio_duration(audio)))
    audio_segment["source_timerange"]["duration"] = min(audio_segment["source_timerange"]["duration"], duration)
    return {"dur_us": duration, "video_seg": video_segment, "audio_seg": audio_segment}


def own_music(factory, settings, media):
    """Música própria, repetida até o fim do vídeo; None se a do pacote de marca deve ser usada.

    Args:
        factory (DraftFactory): Fábrica de segmentos e materiais.
        settings (dict): Opções da marca.
        media (Path): Pasta media/ do rascunho.

    Returns:
        Optional[Callable]: Função que recebe a duração do vídeo, em microssegundos, e devolve os segmentos.
    """
    if not settings.get("music_file"):
        return None
    source = Path(settings["music_file"])
    require(source.exists(), f"música não encontrada: {source}")
    copy_media(source, media / source.name)
    length = to_us(audio_duration(source))
    volume = float(settings.get("music_volume", 0.47))
    return lambda total: [
        factory.audio_segment(source.name, length, span(start, min(length, total - start)), volume) for start in range(0, total, length)
    ]


def apply_brand(factory, settings, tracks, project, meta, voice_us):
    """Aplica música, avatar, propaganda e vinheta. Devolve (trilhas, duração total), ou (trilhas, None) se não há pacote.

    Args:
        factory (DraftFactory): Fábrica de segmentos e materiais.
        settings (dict): Opções da receita.
        tracks (list): Trilhas do rascunho.
        project (Path): Pasta do rascunho.
        meta (dict): Lista de mídia do projeto.
        voice_us (int): Duração da narração, em microssegundos.

    Returns:
        tuple: Trilhas e duração total.
    """
    if not settings:
        return tracks, None
    pack = brand.load(settings.get("pack") or brand.DEFAULT_PACK)
    if pack is None:
        print("[capcut] AVISO: a receita pede marca, mas o pacote privado não existe (rode extract_brand_pack.py); projeto sem marca")
        return tracks, None
    promo = settings.get("promo_t")
    stop = None if promo is None else to_us(promo)
    resume = None if promo is None else to_us(settings.get("promo_resume", promo))
    tracks, total = brand.apply(
        pack, tracks, factory.materials, project, meta, voice_us, stop, resume, to_us(settings.get("final_before_end", 6.9)),
        custom_promo=custom_promo(factory, settings, project / "media"),
        options={
            **{name: settings.get(name, True) for name in ("avatar", "ending", "music")},
            "music_segments": own_music(factory, settings, project / "media"),
        },
    )
    promo_text = "SEM propaganda" if promo is None else f"propaganda em {promo:.1f}s (tudo depois desloca)"
    pieces = " + ".join(label for name, label in (("music", "música"), ("avatar", "avatar"), ("ending", "vinheta final")) if settings.get(name, True))
    print(f"[capcut] marca aplicada: {promo_text}, {pieces or 'sem música, avatar nem vinheta'}; duração total {total / MICROSECONDS:.1f}s")
    return tracks, total


def effects_track(factory, spec, media):
    """Trilha separada de efeitos sonoros; None se não há, ou se os tempos não consideram a propaganda (`shifted`).

    Args:
        factory (DraftFactory): Fábrica de segmentos e materiais.
        spec (dict): Receita da montagem.
        media (Path): Pasta media/ do rascunho.

    Returns:
        Optional[dict]: A trilha, ou None.
    """
    effects = spec.get("sfx")
    has_promo = (spec.get("brand") or {}).get("promo_t") is not None
    if not effects or not Path(effects["file"]).exists() or (has_promo and not effects.get("shifted")):
        return None
    source = Path(effects["file"])
    copy_media(source, media / source.name)
    duration, volume = to_us(audio_duration(source)), float(effects.get("volume", 0.5))
    print(f"[capcut] trilha SFX separada: {source.name} ({duration / MICROSECONDS:.1f}s, volume {volume})")
    return factory.track("SFX", [factory.audio_segment(source.name, duration, volume=volume)], "audio")


def build(spec, backup=True, force=False):
    """Monta o rascunho completo a partir da receita e devolve a pasta dele.

    Args:
        spec (dict): Receita da montagem.
        backup (bool): Guarda uma cópia antes.
        force (bool): Ignora as travas.

    Returns:
        Path: A pasta do rascunho.
    """
    if subprocess.run(["pgrep", "-x", "CapCut"], capture_output=True).returncode == 0 and not force:
        sys.exit("O CapCut está aberto (ele reescreve drafts abertos). Feche-o ou use --force.")
    voice = Path(spec["voice"])
    require(voice.exists(), f"voz não encontrada: {voice}")
    project = draft_project.prepare_folder(spec["name"], backup)
    media = project / "media"
    model = json.loads((project / "draft_info.json").read_text(encoding="utf8"))
    meta = json.loads((project / "draft_meta_info.json").read_text(encoding="utf8"))
    factory = DraftFactory(model)
    voice_us = to_us(audio_duration(voice))
    total_frames = int(voice_us * FPS // MICROSECONDS)

    clips = [place_clip(factory, spec, clip, media, total_frames) for clip in sorted(spec.get("clips", []), key=lambda item: item["t_start"])]
    trim_overlaps(clips)
    filler = filler_segments(factory, spec, media, total_frames)
    copy_media(voice, media / NARRATION)
    narration = factory.audio_segment(NARRATION, voice_us)
    for clip in clips:
        clip.segment.update(render_index=1, track_render_index=1)

    tracks = [factory.track("filler", filler), factory.track("clips", [clip.segment for clip in clips])]
    parts = overlay_parts(spec)
    if parts:
        tracks.append(factory.track("overlay", overlay_segments(factory, spec, parts, media, total_frames, voice_us / MICROSECONDS), "overlay"))
    tracks.append(factory.track("narration", [narration], "audio"))
    tracks, brand_total = apply_brand(factory, spec.get("brand"), tracks, project, meta, voice_us)
    effects = effects_track(factory, spec, media)
    if effects:
        tracks.append(effects)

    total = brand_total or max([voice_us, *(span_end(clip.segment) for clip in clips)])
    draft_project.write_cover(spec, project / "draft_cover.jpg")
    draft_project.save(project, model, spec["name"], total, factory.materials, tracks, meta)
    empty_seconds, clip_lines, table = broll_report.report(clips, spec, total_frames)
    print(f"[capcut] OK «{spec['name']}» · {total / MICROSECONDS:.1f}s · {len(clips)} clipes de B-roll · {empty_seconds:.1f}s sem clipe · overlay: {'sim' if parts else 'não'} · {project}")
    print("\n".join([*clip_lines, table]))
    (project / "SUMMARY_BROLL.md").write_text(f"{table}\n", encoding="utf8")
    return project


def main():
    """Lê a receita e monta o rascunho."""
    parser = argparse.ArgumentParser(description="Monta um projeto do CapCut a partir de uma receita")
    parser.add_argument("spec", type=Path)
    parser.add_argument("--no-backup", action="store_true")
    parser.add_argument("--force", action="store_true")
    options = parser.parse_args()
    spec = json.loads(options.spec.read_text(encoding="utf8"))
    if spec.get("brand"):
        folder = options.spec.resolve().parent
        try:
            preferences = channel_config.brand_options(channel_config.load(folder), folder)
        except channel_config.ConfigError as error:
            sys.exit(f"config.json com problema\n{error}")
        spec["brand"] = {**preferences, **spec["brand"]}
    build(spec, backup=not options.no_backup, force=options.force)


if __name__ == "__main__":
    main()
