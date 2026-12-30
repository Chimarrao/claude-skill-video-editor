"""CapCut, Kdenlive, bancos de imagens, News, painel e testes antigos da skill."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

import channel_config
import image_catalog
import numpy as np
import pytest
from helpers import ROOT, ffmpeg, load, make_tone, make_video, needs_ffmpeg, read_json, run_script, transcription, write_json
from PIL import Image

import draft_reader
import fcpxml_writer
import project_writer

captions = load("scripts/capcut/native_captions.py")
MICRO = 1_000_000


# ---------- legendas ----------
def texts_of(result):
    """Textos das legendas geradas.

    Args:
        result (dict): Resultado da análise.

    Returns:
        list: Os textos.
    """
    return [json.loads(material["content"])["text"] for material in result["materials"]["texts"]]


def test_caption_rules(tmp_path):
    """Minúscula no começo, sigla intacta, sem pontuação no fim, e quebra no fim da frase."""
    source = write_json(tmp_path / "t.json", transcription("O servidor usa SSH. Depois, o Docker sobe o resto do sistema para rodar tudo"))
    texts = texts_of(captions.build(source))
    assert texts[0] == "o servidor usa SSH"
    assert all(len(text.split()) <= captions.MAX_WORDS for text in texts)
    assert not any(text.split()[-1] in captions.CONNECTORS for text in texts)
    assert " ".join(texts).split()[-1] == "tudo"


def test_caption_breaks_on_silence():
    """Silêncio maior que o limite separa as legendas."""
    first = transcription("um dois")["segments"][0]["words"]
    second = transcription("tres", start=5)["segments"][0]["words"]
    assert [captions.joined(words) for words in captions.chunks({"segments": [{"words": first + second}]})] == ["um dois", "tres"]


def test_caption_timing_and_ids(tmp_path):
    """Tempo por palavra com espaços próprios, e ids sem repetição."""
    result = captions.build(write_json(tmp_path / "t.json", transcription("um dois", start=10)))
    timing = result["materials"]["texts"][0]["words"]
    assert timing["text"] == ["um", " ", "dois"] and timing["start_time"] == [0, 400, 400]
    segment = result["tracks"][0]["segments"][0]
    assert segment["target_timerange"]["start"] == 10 * MICRO and segment["material_id"] == result["materials"]["texts"][0]["id"]


# ---------- cópia da mídia ----------
def test_precopy_is_resumable(tmp_path):
    """Estourou o tempo, sobra para a próxima chamada; nada fica pela metade."""
    copier = load("scripts/capcut/precopy_media.py")
    files = [tmp_path / name for name in ("a", "b")]
    for file in files:
        file.write_text(file.name)
    target = tmp_path / "media"
    target.mkdir()
    ticks = iter([0, 0, 999])
    assert copier.copy_pending(files, target, 10, clock=lambda: next(ticks)) == 1
    assert copier.copy_pending(files, target, 10) == 0
    assert sorted(path.name for path in target.iterdir()) == ["a", "b"]
    spec = {"voice": "v", "filler": None, "clips": [{"file": "c"}], "overlay_parts": [{"file": "o"}], "sfx": {"file": "s"}}
    assert [str(path) for path in copier.spec_files(spec)] == ["v", "c", "o", "s"]


# ---------- pacote de marca ----------
def test_brand_pack_options():
    """--ending e o apelido antigo --final servem ao mesmo papel."""
    parser = load("scripts/capcut/extract_brand_pack.py").build_parser()
    for flag in ("--ending", "--final"):
        assert parser.parse_args(["--ref", "x", flag, "Y"]).final == "Y"


# ---------- rascunho completo ----------
@pytest.fixture(scope="module")
def draft(tmp_path_factory):
    """Rascunho do CapCut montado de verdade pelo build_draft.py com mídia sintética, sem pacote de marca.

    Args:
        tmp_path_factory (pytest.TempPathFactory): Criador de pastas do pytest.

    Returns:
        Path: A pasta do rascunho.
    """
    folder = tmp_path_factory.mktemp("draft")
    overlay = folder / "overlay.mov"
    # Metade esquerda vermelha e opaca, metade direita transparente
    ffmpeg("-f", "lavfi", "-i", "color=black@0:s=1920x1080:r=30:d=3,format=rgba,drawbox=0:0:960:1080:red@1:fill:replace=1", "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le", overlay)
    spec = {
        "name": "Teste", "voice": str(make_tone(folder / "voz.wav", 6)), "filler": str(make_video(folder / "fundo.mp4", 8, "1920x1080", "color=blue")),
        "overlay": None, "overlay_parts": [{"file": str(overlay), "start": 1.0, "duration": 3.0}],
        "clips": [{"file": str(make_video(folder / "clipe.mp4", 6, "1920x1080", "color=green")), "in": 1.0, "out": 3.0, "speed": 2.0, "t_start": 4.5, "item": "f01"}],
    }
    drafts = folder / "drafts"
    drafts.mkdir()
    run_script("scripts/capcut/build_draft.py", write_json(folder / "spec.json", spec), "--force", CAPCUT_DRAFTS_DIR=drafts, CAPCUT_TEST=1)
    return drafts / "Teste"


@needs_ffmpeg
def test_build_draft_structure(draft):
    """Todo segmento aponta para material existente, ids não se repetem e trilhas não têm sobreposição."""
    data = read_json(draft / "draft_info.json")
    materials = draft_reader.index_materials(data)
    every_id = [item["id"] for items in data["materials"].values() if isinstance(items, list) for item in items if isinstance(item, dict) and "id" in item]
    assert len(every_id) == len(set(every_id))
    names = [track["name"] for track in data["tracks"] if track["segments"]]
    assert names[:3] == ["filler", "clips", "overlay"] and "narration" in names
    for track in data["tracks"]:
        spans = [(segment["target_timerange"]["start"], segment["target_timerange"]["duration"]) for segment in track["segments"]]
        assert all(start + length <= following + 1 for (start, length), (following, _) in zip(spans, spans[1:]))
        for segment in track["segments"]:
            assert segment["material_id"] in materials
            assert all(reference in materials for reference in segment.get("extra_material_refs", []))


@needs_ffmpeg
def test_dump_draft(draft):
    """A listagem mostra trilhas, velocidade e materiais."""
    output = run_script("scripts/capcut/dump_draft.py", draft, "--materials").stdout
    assert "name='clips'" in output and "v=2.0" in output and "clipe.mp4" in output and "composições" in output
    assert run_script("scripts/capcut/dump_draft.py", draft.parent, check=False).returncode == 1


@needs_ffmpeg
def test_analyze_user_edits(draft, tmp_path):
    """Sem edição do usuário, o clipe sai como igual ao planejado."""
    report = tmp_path / "r.json"
    run_script("scripts/capcut/analyze_user_edits.py", draft, "--spec", draft.parents[1] / "spec.json", "--json", report)
    data = read_json(report)
    assert [clip["change"] for clip in data["clips"]] == ["equal"] and data["insertions"] == []


# ---------- Kdenlive ----------
@needs_ffmpeg
def test_read_draft(draft):
    """A linha do tempo neutra guarda velocidade, instantes e caminhos reais."""
    timeline = draft_reader.read_draft(draft)
    tracks = {track.name: track for track in timeline.tracks}
    clip = tracks["clips"].clips[0]
    assert (clip.start, clip.duration, clip.source_start, clip.speed, clip.volume) == (4.5 * MICRO, MICRO, MICRO, 2, 0)
    assert draft_reader.missing_files(timeline) == []
    with pytest.raises(draft_reader.DraftError):
        draft_reader.read_draft(draft.parent)


def compound_draft():
    """Rascunho com uma composição (vídeo + imagem reduzida) usada a partir do segundo 1.

    Returns:
        dict: O rascunho.
    """
    def span(start, duration):
        """Intervalo do CapCut, em segundos.

        Args:
            start (float): Início, em segundos.
            duration (float): Duração, em segundos.

        Returns:
            dict: O intervalo.
        """
        return {"start": start * MICRO, "duration": duration * MICRO}

    inner = {
        "materials": {"videos": [{"id": "v", "path": "/m/v.mp4", "type": "video"}, {"id": "p", "path": "/m/p.png", "type": "photo"}]},
        "tracks": [
            {"type": "video", "name": "", "segments": [{"material_id": "v", "target_timerange": span(0, 10), "source_timerange": span(0, 10), "volume": 0.5}]},
            {"type": "video", "name": "", "segments": [{"material_id": "p", "target_timerange": span(4, 6), "source_timerange": span(0, 6), "clip": {"scale": {"x": 0.5}, "transform": {"x": -0.5, "y": 0.5}, "alpha": 0.8}}]},
        ],
    }
    outer = {"material_id": "c", "extra_material_refs": ["d"], "target_timerange": span(20, 5), "source_timerange": span(1, 5), "volume": 0.5}
    return {"materials": {"videos": [{"id": "c", "type": "video"}], "drafts": [{"id": "d", "draft": inner}]}, "tracks": [{"type": "video", "name": "final", "segments": [outer]}]}


def test_compound_is_flattened():
    """As peças de dentro são recortadas, deslocadas e têm os volumes multiplicados; cada camada ocupa uma trilha."""
    tracks = draft_reader.read_tracks(compound_draft(), "/d")
    assert [track.name for track in tracks] == ["final 1", "final 2"]
    video, picture = tracks[0].clips[0], tracks[1].clips[0]
    assert (video.start, video.duration, video.source_start, video.volume) == (20 * MICRO, 5 * MICRO, MICRO, 0.25)
    assert (picture.start, picture.duration, picture.is_image) == (23 * MICRO, 2 * MICRO, True)


def test_unsupported_features_are_refused():
    """O que não sabemos exportar é erro, nunca um projeto errado em silêncio."""
    rotated = compound_draft()
    rotated["materials"]["drafts"][0]["draft"]["tracks"][0]["segments"][0]["clip"] = {"rotation": 10}
    with pytest.raises(draft_reader.DraftError):
        draft_reader.read_tracks(rotated, "/d")


def test_faster_compound_speeds_up_what_is_inside():
    """Composição a 2x: as peças de dentro andam a 2x e ocupam metade do tempo."""
    data = compound_draft()
    data["tracks"][0]["segments"][0]["speed"] = 2
    video, picture = (track.clips[0] for track in draft_reader.read_tracks(data, "/d"))
    assert (video.start, video.duration, video.source_start, video.speed) == (20 * MICRO, 4.5 * MICRO, MICRO, 2)
    assert (picture.start, picture.duration) == (21.5 * MICRO, 3 * MICRO)


def test_kdenlive_geometry_and_text():
    """Posição, volume, tempo das legendas e cor no formato de cada ferramenta."""
    clip = draft_reader.Clip("x", 0, 1, 0, scale=0.5, offset_x=-0.5, offset_y=0.5, opacity=0.8)
    assert project_writer.placement(clip, 1920, 1080) == "0.000 0.000 960.000 540.000 0.800"
    assert project_writer.placement(draft_reader.Clip("x", 0, 1, 0), 1920, 1080) is None
    assert project_writer.decibels(0.5) == pytest.approx(-6.02, abs=0.01)
    assert project_writer.srt_time(3_661_234_000) == "01:01:01,234"
    assert "PrimaryColour=&H00332211" in project_writer.subtitle_style({"color": "#112233"})
    text = project_writer.srt_text([draft_reader.Caption("oi", 0, MICRO), draft_reader.Caption("tchau", MICRO, MICRO)])
    assert text.startswith("1\n00:00:00,000 --> 00:00:01,000\noi\n\n2\n")


def sample_timeline(folder):
    """Linha do tempo com dois clipes separados por um vão, no segundo 1.

    Args:
        folder (Path): Pasta.

    Returns:
        Timeline: A linha do tempo.
    """
    clips = [draft_reader.Clip(str(folder / "a.mp4"), MICRO, MICRO, 2 * MICRO, speed=2, volume=0), draft_reader.Clip(str(folder / "a.mp4"), 3 * MICRO, MICRO, 0, volume=0.5)]
    return draft_reader.Timeline(1920, 1080, 30, 5 * MICRO, [draft_reader.Track("clips", "video", clips)], [draft_reader.Caption("oi", 0, MICRO)], {})


def test_kdenlive_document(tmp_path):
    """Vãos, velocidade, um clipe por arquivo no projeto e som só do que não é mudo."""
    created = project_writer.write_project(sample_timeline(tmp_path), "V", tmp_path / "v.kdenlive")
    assert [path.name for path in created] == ["v.kdenlive", "v.kdenlive.srt"]
    root = ElementTree.parse(created[0]).getroot()
    playlists = {item.get("id"): item for item in root.iter("playlist")}
    video = next(item for name, item in playlists.items() if len(item.findall("entry")) == 2 and name != "main_bin")
    assert [(item.tag, item.get("length")) for item in video if item.tag == "blank"] == [("blank", "30"), ("blank", "30")]
    assert [(item.get("in"), item.get("out")) for item in video.findall("entry")] == [("30", "59"), ("0", "29")]
    names = [item.text for item in root.iter("property") if item.get("name") == "kdenlive:track_name"]
    assert names == ["clips (som)", "clips"]
    # O perfil certo, uma pasta por trilha no painel e os marcadores na régua
    settings = {item.get("name"): item.text for item in root.iter("property")}
    assert settings["kdenlive:docproperties.profile"] == "atsc_1080p_30" and settings["kdenlive:folder.-1.3"] == "clips"
    marked = project_writer.ProjectWriter(sample_timeline(tmp_path), "V", [(1.5, "Início")]).build()
    guides = next(item.text for item in marked.iter("property") if item.get("name") == "kdenlive:sequenceproperties.guides")
    assert json.loads(guides) == [{"comment": "Início", "pos": 45, "type": 0}]
    resources = [item.text for item in root.iter("property") if item.get("name") == "resource"]
    assert f"2:{tmp_path}/a.mp4" in resources
    assert len(playlists["main_bin"].findall("entry")) == 2
    # Toda referência do documento existe
    known = {item.get("id") for item in root.iter() if item.get("id")}
    assert all(item.get("producer") in known for item in root.iter() if item.tag in ("entry", "track"))


def test_fcpxml_document(tmp_path):
    """DaVinci Resolve: tempo em fração, velocidade no tempo já acelerado, uma trilha por nível, volume, zoom e marcador."""
    timeline = sample_timeline(tmp_path)
    timeline.tracks[0].clips[0].zoom = [(0, 1.0), (MICRO, 1.05)]
    timeline.tracks.append(draft_reader.Track("voz", "audio", [draft_reader.Clip(str(tmp_path / "voz ção.wav"), 0, 2 * MICRO, 0, volume=0.5)]))

    def probe(path):
        """Dados inventados: vídeo de 25 quadros sem som ou áudio puro.

        Args:
            path (str): Caminho.

        Returns:
            dict: Os dados.
        """
        sound = path.endswith(".wav")
        return {"duration": Fraction(10), "rate": None if sound else Fraction(25), "width": 1920, "height": 1080, "channels": 2 if sound else 0, "sample_rate": "48000"}

    output = fcpxml_writer.write_fcpxml(timeline, "V", tmp_path / "v.fcpxml", lambda path: path.replace(str(tmp_path), "/Mac"), [(1.5, "Início")], probe)
    root = ElementTree.parse(output).getroot()
    base = root.find(".//gap")
    fast, normal, voice = base.findall("asset-clip")
    assert base.get("duration") == "5s" and root.find(".//sequence").get("duration") == "5s"
    assert (fast.get("offset"), fast.get("start"), fast.get("duration"), fast.get("lane")) == ("1s", "1s", "1s", "1")
    assert [(point.get("time"), point.get("value")) for point in fast.find("timeMap")] == [("0s", "0s"), ("5s", "10s")]
    assert [frame.get("time") for frame in fast.iter("keyframe")] == ["1s", "2s"]
    assert fast.find("conform-rate") is not None and normal.find("timeMap") is None
    # B-roll sem som não ganha volume; a narração, sim
    assert normal.find("adjust-volume") is None and voice.find("adjust-volume").get("amount") == "-6.02dB" and voice.get("lane") == "-1"
    assert base.find("marker").get("start") == "3/2s"
    # Em 60 quadros os instantes são os mesmos; muda só a grade
    timeline.fps = 60
    faster = ElementTree.parse(fcpxml_writer.write_fcpxml(timeline, "V", tmp_path / "v60.fcpxml", probe=probe)).getroot()
    assert faster.find(".//format").get("frameDuration") == "1/60s"
    assert [clip.get("offset") for clip in faster.iter("asset-clip")] == [clip.get("offset") for clip in root.iter("asset-clip")]
    sources = [asset.get("src") for asset in root.iter("asset")]
    assert sources == ["file:///Mac/a.mp4", "file:///Mac/voz%20%C3%A7%C3%A3o.wav"]


def test_change_rate_keeps_the_cuts():
    """De 30 para 60 quadros, um corte um pouco fora do quadro não vira fresta entre dois clipes."""
    exporter = load("scripts/kdenlive/export_kdenlive.py")
    clips = [draft_reader.Clip("a", 0, 1_010_000, 0), draft_reader.Clip("b", 990_000, MICRO, 0)]
    timeline = draft_reader.Timeline(1920, 1080, 30, 2 * MICRO, [draft_reader.Track("clips", "video", clips)], [], {})
    exporter.change_rate(timeline, 60)
    assert timeline.fps == 60 and clips[0].start + clips[0].duration == pytest.approx(MICRO) == clips[1].start


def test_one_frame_gap_is_closed():
    """Fresta de um quadro some; um vão de verdade continua."""
    exporter = load("scripts/kdenlive/export_kdenlive.py")
    clips = [draft_reader.Clip("a", 0, MICRO, 0), draft_reader.Clip("b", 1_033_333, MICRO, 0), draft_reader.Clip("c", 3 * MICRO, MICRO, 0)]
    exporter.close_slivers(draft_reader.Timeline(1920, 1080, 30, 4 * MICRO, [draft_reader.Track("clips", "video", clips)], [], {}))
    assert [clip.duration for clip in clips] == [1_033_333, MICRO, MICRO]


@needs_ffmpeg
def test_light_media_looks_the_same(tmp_path):
    """Animação de tela cheia vira MP4 com o fundo; o avatar é recortado e volta para o mesmo lugar da tela."""
    exporter, light = load("scripts/kdenlive/export_kdenlive.py"), load("scripts/kdenlive/light_media.py")
    media = tmp_path / "midia"
    media.mkdir()
    make_video(tmp_path / "fundo.mp4", 1, "1920x1080", "color=blue")
    alpha = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]
    for name, box in (("w000", "1000:1000:0:0"), ("avatar", "200:200:1600:800")):
        width, height, left, top = box.split(":")
        ffmpeg("-f", "lavfi", "-i", f"color=red:s={width}x{height}:r=30:d=0.5,format=rgba,pad=1920:1080:{left}:{top}:black@0", *alpha, media / f"{name}.mov")
    assert light.main([str(media), str(tmp_path / "leve"), "--background", str(tmp_path / "fundo.mp4")]) == 0
    assert light.frame_count(tmp_path / "leve" / "w000.mp4") == light.frame_count(media / "w000.mov") + light.TAIL
    clips = [draft_reader.Clip(str(media / f"{name}.mov"), 0, MICRO, 0) for name in ("w000", "avatar", "outro")]
    timeline = draft_reader.Timeline(1920, 1080, 30, MICRO, [draft_reader.Track("animacao", "video", clips)], [], {})
    assert exporter.use_light_media(timeline, tmp_path / "leve") == 2
    assert clips[0].path.endswith("leve/w000.mp4") and clips[2].path.endswith("midia/outro.mov")
    left, top, width, height, _ = map(float, project_writer.placement(clips[1], 1920, 1080).split())
    # O retângulo é o do quadro inteiro reduzido; o recorte fica no meio dele, na altura toda
    assert (left + width / 2, top, height) == (pytest.approx(1700, abs=2), pytest.approx(792, abs=2), pytest.approx(216, abs=4))


def test_collect_and_ready_compound(tmp_path):
    """A mídia vai para uma pasta só, sem trocar arquivos de mesmo nome, e os marcadores vêm do arquivo de texto."""
    exporter = load("scripts/kdenlive/export_kdenlive.py")
    clips = []
    for folder, content in (("um", "a"), ("dois", "bb")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "x.mp4").write_text(content)
        clips.append(draft_reader.Clip(str(tmp_path / folder / "x.mp4"), 0, MICRO, 0))
    timeline = draft_reader.Timeline(1920, 1080, 30, MICRO, [draft_reader.Track("clips", "video", clips)], [], {})
    assert exporter.collect_media(timeline, tmp_path / "midia") == 2
    assert [Path(clip.path).name for clip in clips] == ["x.mp4", "x 2.mp4"] and Path(clips[1].path).read_text() == "bb"
    (tmp_path / "m.txt").write_text("# notas\n1.5=Início\n", encoding="utf8")
    assert exporter.read_markers(tmp_path / "m.txt") == [(1.5, "Início")] and exporter.read_markers(None) == []


@needs_ffmpeg
def test_export_script(draft, tmp_path):
    """Mídia ausente bloqueia, a não ser com --allow-missing; --replace troca os caminhos."""
    output = tmp_path / "v.kdenlive"
    run_script("scripts/kdenlive/export_kdenlive.py", draft, "--output", output, "--replace", f"{draft}=/outro")
    assert "/outro/media/clipe.mp4" in output.read_text(encoding="utf8") and str(draft) not in output.read_text(encoding="utf8")
    run_script("scripts/kdenlive/export_kdenlive.py", draft, "--output", output, "--davinci", "--rates", "30,60")
    assert {path.name for path in tmp_path.glob("v_*")} == {"v_30.kdenlive", "v_30.fcpxml", "v_60.kdenlive", "v_60.fcpxml"} | {path.name for path in tmp_path.glob("v_*.srt")}
    exporter = load("scripts/kdenlive/export_kdenlive.py")
    assert exporter.replace_prefix("/a/b.mp4", ["/x=/y", "/a=/c"]) == "/c/b.mp4"
    project_writer.write_project(sample_timeline(tmp_path), "V", tmp_path / "w.kdenlive", lambda path: path.replace(str(tmp_path), "/fora"))
    assert "/fora/w.kdenlive.srt" in (tmp_path / "w.kdenlive").read_text(encoding="utf8")
    broken = tmp_path / "Quebrado"
    shutil.copytree(draft, broken, symlinks=True)
    (broken / "media" / "clipe.mp4").unlink()
    result = run_script("scripts/kdenlive/export_kdenlive.py", broken, check=False)
    assert result.returncode == 1 and not list(broken.glob("*.kdenlive"))
    run_script("scripts/kdenlive/export_kdenlive.py", broken, "--allow-missing")
    assert (broken / "Quebrado.kdenlive").exists()


def test_kdenlive_is_off_by_default():
    """O fluxo só exporta para o Kdenlive quando pedem."""
    assert channel_config.DEFAULTS["montagem"]["kdenlive"]["exportar"] is False
    assert 'if [ "$export_kdenlive" = 1 ]' in (ROOT / "template/webdoc_engine/assemble.sh").read_text(encoding="utf8")


@needs_ffmpeg
@pytest.mark.skipif(not shutil.which("melt") or not shutil.which("xvfb-run"), reason="precisa do melt e do xvfb")
def test_kdenlive_render_matches_the_draft(draft, tmp_path):
    """Renderizado de verdade: fundo azul, overlay só na metade esquerda (transparência certa) e clipe verde por cima no fim."""
    project_file = tmp_path / "v.kdenlive"
    run_script("scripts/kdenlive/export_kdenlive.py", draft, "--output", project_file)
    # O OpenCV, ao ser importado, aponta o Qt para os arquivos dele, e o melt não abre assim
    environment = {key: value for key, value in os.environ.items() if not key.startswith("QT_")}
    subprocess.run(["xvfb-run", "-a", "bash", str(ROOT / "scripts/kdenlive/render_preview.sh"), str(project_file), str(tmp_path / "v.mp4")], check=True, capture_output=True, env=environment)
    media = load("scripts/common/media.py")

    def color(seconds, x):
        """Componente mais forte de um ponto da tela.

        Args:
            seconds (float): Tempo, em segundos.
            x (int): Coluna do ponto.

        Returns:
            str: R, G ou B.
        """
        return "RGB"[int(np.argmax(media.grab_frame(tmp_path / "v.mp4", seconds, 192, 108).getpixel((x, 50))))]

    assert (color(0.5, 40), color(0.5, 150)) == ("B", "B")
    assert (color(2, 40), color(2, 150)) == ("R", "B")
    assert (color(5, 40), color(5, 150)) == ("G", "G")
    assert media.duration_of(tmp_path / "v.mp4") == pytest.approx(6, abs=0.15)


# ---------- catálogo e bancos ----------
@pytest.fixture
def library(tmp_path):
    """Biblioteca pública pequena, com o catálogo em ordem.

    Returns:
        Path: A pasta.
    """
    names = ["logos/ms/windows/10/icon_blue", "logos/ms/windows/10/icon_wordmark_right_blue", "logos/ms/windows/10/icon_black", "logos/ms/windows/icon_blue", "logos/linux_mint/icon_green"]
    images = []
    for name in names:
        path = tmp_path / f"{name}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (600, 500)).save(path)
        images.append({"path": f"{name}.png", "width": 600, "height": 500, "real_side": 600})
    write_json(tmp_path / "catalog.json", {"images": images, "aliases": {"win10": names[0]}})
    return tmp_path


def test_catalog_picks_by_use(library):
    """Bolha pede símbolo colorido; cabeçalho, símbolo com a escrita ao lado; a pasta não puxa as subpastas."""
    catalog = image_catalog.load_catalog(library)
    pick = lambda name, use="bubble": (image_catalog.resolve(catalog, name, use) or {}).get("path")
    assert pick("ms/windows/10") == "logos/ms/windows/10/icon_blue.png"
    assert pick("ms/windows/10", "header").endswith("icon_wordmark_right_blue.png")
    assert pick("ms/windows") == "logos/ms/windows/icon_blue.png"
    assert pick("win10") == pick("logos/ms/windows/10/icon_blue")
    assert pick("linux") is None
    with pytest.raises(image_catalog.CatalogError):
        image_catalog.resolve(catalog, "win10", "outro")
    assert len(image_catalog.find(catalog, ["WINDOWS", "10"])) == 3
    assert image_catalog.parse_variant("icon_wordmark_below_red_2") == ("icon_wordmark_below", "red")


def test_catalog_gate(library):
    """Pega imagem pequena, ausente, fora do índice e apelido quebrado."""
    assert image_catalog.check(library) == []
    Image.new("RGB", (400, 300)).save(library / "logos/linux_mint/icon_green.png")
    Image.new("RGB", (600, 600)).save(library / "logos/solta.png")
    (library / "logos/ms/windows/icon_blue.png").unlink()
    catalog = image_catalog.load_catalog(library)
    catalog["aliases"]["x"] = "logos/nada"
    for image in catalog["images"]:
        image.pop("real_side")
    image_catalog.save_catalog(catalog, library)
    problems = " | ".join(image_catalog.check(library))
    assert all(text in problems for text in ("pequena: 400 px", "fora do catálogo: logos/solta.png", "arquivo ausente", "apelido quebrado: x"))


def test_catalog_add(library, tmp_path):
    """Recusa pequena e destino inválido; a mesma identificação substitui."""
    Image.new("RGB", (499, 499)).save(tmp_path / "p.png")
    Image.new("RGB", (900, 900)).save(tmp_path / "g.png")
    with pytest.raises(image_catalog.CatalogError, match="mínimo"):
        image_catalog.add_image(tmp_path / "p.png", "logos/a/icon", library)
    with pytest.raises(image_catalog.CatalogError, match="inválido"):
        image_catalog.add_image(tmp_path / "g.png", "../fora", library)
    for _ in range(2):
        image_catalog.add_image(tmp_path / "g.png", "logos/a/icon_red", library, alias="a")
    catalog = image_catalog.load_catalog(library)
    assert [image["width"] for image in catalog["images"] if "logos/a/" in image["path"]] == [900]
    assert image_catalog.resolve(catalog, "a")["path"] == "logos/a/icon_red.png"


def test_real_side_unmasks_stretched_images():
    """Uma logo de 300 px esticada continua valendo 300; a original vale o tamanho dela."""
    import image_quality
    from PIL import ImageDraw

    original = Image.new("RGB", (1500, 1500), "white")
    draw = ImageDraw.Draw(original)
    for index in range(12):
        draw.ellipse((index * 90, index * 70, index * 90 + 400, index * 70 + 300), outline="green", width=9)
    stretched = original.resize((300, 300), Image.BICUBIC).resize((1500, 1500), Image.BICUBIC)
    assert image_quality.real_side(original, "logo") == 1500
    assert image_quality.real_side(stretched, "logo") < 500
    assert image_quality.real_side(Image.new("RGB", (800, 600), "red"), "foto") == 800


def test_screen_needs_full_hd():
    """Tela ocupa o quadro todo, então pede Full HD."""
    import image_quality

    small = {"width": 1280, "height": 720, "real_side": 1280}
    assert "Full HD" in image_quality.find_problems(small, "tela")[0] and not image_quality.find_problems(small, "foto")


@pytest.mark.parametrize("kind, options, message", [
    ("logo", {"reason": "rara", "approved_by": "ia", "year": 1962, "searched": "Commons"}, "usuário"),
    ("foto", {"reason": "rara", "approved_by": "ia", "year": 2015, "searched": "Commons"}, "histórica"),
    ("foto", {"reason": "rara", "approved_by": "ia", "year": 1962}, "procurada"),
    ("foto", {"reason": " ", "approved_by": "usuario"}, "motivo"),
])
def test_exception_rules(kind, options, message):
    """O que a IA não pode aprovar sozinha."""
    import image_quality

    with pytest.raises(ValueError, match=message):
        image_quality.make_exception(kind, **options)


def test_historical_photo_enters_as_exception(library, tmp_path_factory):
    """Foto rara e pequena entra com justificativa, passa no gate e perde para uma foto boa."""
    tmp_path = tmp_path_factory.mktemp("origem")
    Image.new("RGB", (400, 300)).save(tmp_path / "velha.png")
    Image.new("RGB", (900, 700)).save(tmp_path / "nova.png")
    reason = {"reason": "única foto do evento", "approved_by": "ia", "searched": "Commons e arquivo do museu"}
    with pytest.raises(image_catalog.CatalogError, match="pequena"):
        image_catalog.add_image(tmp_path / "velha.png", "photos/people/ana/1962_mesa", library, year=1962)
    image_catalog.add_image(tmp_path / "velha.png", "photos/people/ana/1962_mesa", library, year=1962, exception=reason)
    image_catalog.add_image(tmp_path / "nova.png", "photos/people/ana/2010_palco", library, year=2010, license="CC0")
    catalog = image_catalog.load_catalog(library)
    assert image_catalog.check(library) == []
    pick = lambda year=None: image_catalog.resolve(catalog, "people/ana", year=year)["path"].rsplit("/", 1)[1]
    assert (pick(), pick(1965), pick(2005)) == ("2010_palco.png", "1962_mesa.png", "2010_palco.png")
    sync = load("template/webdoc_engine/sync_images.py")
    fake = SimpleNamespace(load_catalog=lambda: catalog, resolve=image_catalog.resolve)
    assert list(sync.used_exceptions("bub('people/ana@1960')", fake)) == ["people/ana@1960"]


@pytest.mark.skipif(not (ROOT / "images/public/logos").is_dir(), reason="sem as imagens públicas")
def test_real_library_passes_the_gate():
    """A biblioteca de verdade passa no gate de qualidade e não tem furo no catálogo."""
    assert image_catalog.check() == []


def test_public_database(tmp_path):
    """Só as imagens públicas vão; o banco privado não muda."""
    build_public = load("scripts/build_public_db.py")
    private = tmp_path / "p.db"
    connection = sqlite3.connect(private)
    connection.executescript("CREATE TABLE assets (name TEXT, file TEXT); CREATE TABLE transcripts (x); CREATE TABLE list_variations (id)")
    connection.executemany("INSERT INTO assets VALUES (?, ?)", [("a", "images/public/a.png"), ("b", "images/private/b.png"), ("c", None)])
    connection.commit()
    before = private.read_bytes()
    assert build_public.build(str(private), str(tmp_path / "pub.db")) == 1
    tables = {row[0] for row in sqlite3.connect(tmp_path / "pub.db").execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert tables == {"assets", "list_variations"} and private.read_bytes() == before


@pytest.fixture
def assets(tmp_path, monkeypatch):
    """assets_db.py apontando para uma skill vazia e temporária.

    Returns:
        SimpleNamespace: As funções do banco.
    """
    from asset_store import images, store, transcripts

    monkeypatch.setattr(store, "ROOT", tmp_path)
    return SimpleNamespace(**{**vars(transcripts), **vars(store), **vars(images)})


def test_assets_sync_and_export(assets, tmp_path):
    """Imagem nova entra uma vez, vai para a pasta do assunto e pode ser exportada."""
    source = tmp_path / "img"
    source.mkdir()
    Image.new("RGB", (600, 600), "red").save(source / "logo_debian.png")
    assets.sync([str(source)])
    assets.sync([str(source)])
    rows = assets.connect().execute("SELECT name, category, width, file FROM assets").fetchall()
    assert rows == [("logo_debian", "logo", 600, "images/private/bank/logos/debian/logo_debian.png")]
    assert (tmp_path / rows[0][3]).exists()
    assets.export_assets("logo_%", str(tmp_path / "out"))
    assert (tmp_path / "out/logo_debian.png").exists()


def test_assets_helpers(assets, tmp_path):
    """Categoria, pasta do banco, medidas de SVG e o espelho da biblioteca pública."""
    assert [assets.category(name) for name in ("logo_a", "foto_b", "tela_c", "ic-d", "x")] == ["logo", "person", "screen", "icon", "object"]
    assert assets.bank_reference("obj_ram_2", "png", "object") == "images/private/bank/objects/ram/obj_ram_2.png"
    (tmp_path / "a.svg").write_text('<svg viewBox="0 0 30 20">')
    assert assets.dimensions(str(tmp_path / "a.svg"), "svg") == (30, 20)
    public = tmp_path / "images/public"
    (public / "icons").mkdir(parents=True)
    Image.new("RGB", (512, 512)).save(public / "icons/brain.png")
    write_json(public / "catalog.json", {"images": [{"path": "icons/brain.png", "width": 512, "height": 512}], "aliases": {}})
    connection = assets.connect()
    assert [assets.sync_public(connection) for _ in range(2)] == [1, 0]
    write_json(public / "catalog.json", {"images": [], "aliases": {}})
    assert assets.sync_public(connection) == 1


def test_assets_keep_reviewed_descriptions(assets, tmp_path):
    """O sync não apaga o que foi revisado, nem aplica dados de outro arquivo com o mesmo nome."""
    source = tmp_path / "img"
    source.mkdir()
    for name in ("logo_a", "logo_b"):
        Image.new("RGB", (600, 600), "red").save(source / f"{name}.png")
    entry = {"subject": "a", "kind": "logo", "aspect": 1.0, "description": "fraca", "description_by": "auto", "license": "MIT"}
    write_json(tmp_path / "database/image_catalog.json", {"images": {"logo_a": entry, "logo_b": {**entry, "aspect": 3.0}}})
    assets.sync([str(source)])
    connection = assets.connect()
    connection.execute("UPDATE assets SET description='boa', description_by='grok', license='' WHERE name='logo_a'")
    connection.commit()
    assets.sync([str(source)])
    rows = connection.execute("SELECT description, license FROM assets ORDER BY name").fetchall()
    assert rows == [("boa", "MIT"), (None, None)]


def test_assets_transcripts(assets, tmp_path):
    """A transcrição é reencontrada pelo conteúdo do áudio, não pelo nome."""
    (tmp_path / "a.wav").write_bytes(b"audio")
    (tmp_path / "b.wav").write_bytes(b"audio")
    (tmp_path / "c.wav").write_bytes(b"outro")
    source = write_json(tmp_path / "t.json", {"segments": [], "language": "pt", "duration": 1})
    assets.save_transcript(str(source), str(tmp_path / "a.wav"))
    # Devolve código de saída: 0 = achou
    assert assets.find_transcript(str(tmp_path / "b.wav"), str(tmp_path / "o.json")) == 0
    assert read_json(tmp_path / "o.json")["language"] == "pt"
    assert assets.find_transcript(str(tmp_path / "c.wav"), str(tmp_path / "x.json")) != 0


# ---------- News ----------
def test_news_offset_measure():
    """O atraso entre dois áudios é medido com precisão de 1 ms."""
    import news_lib

    noise = np.random.default_rng(0).normal(size=16000).astype(np.float32)
    delayed = np.concatenate([np.zeros(800, np.float32), noise])[:16000]
    assert news_lib.gcc_phat(noise, delayed)[0] == pytest.approx(50, abs=1)
    assert news_lib.mmss(65.5) == "1:05.50"
    assert len(news_lib.sync_points(100)) == 3


def test_news_metrics_and_draft_reading(tmp_path):
    """Leitura dos cortes de um projeto e cálculo de acerto."""
    reader = load("scripts/news/read_draft_cuts.py")
    span = lambda start, duration: {"start": start * MICRO, "duration": duration * MICRO}
    segments = [{"source_timerange": span(5, 5), "target_timerange": span(3, 5)}, {"source_timerange": span(1, 3), "target_timerange": span(0, 3)}]
    write_json(tmp_path / "draft_info.json", {"tracks": [{"type": "video", "segments": segments}]})
    kept, _ = reader.kept_segments(str(tmp_path))
    assert kept == [(1, 4), (5, 10)]
    assert reader.removed(kept, 12) == [(0.0, 1), (4, 5), (10, 12)]
    tune = load("scripts/news/tune.py")
    assert tune.point_metrics([(4, 5)], [(4.1, 5)], 12)[:2] == (1, 1)
    assert tune.point_metrics([(4, 5)], [(8, 9)], 12)[0] == 0
    words = [{"s": 1, "e": 2}, {"s": 4.2, "e": 4.8}]
    assert tune.word_metrics([(4, 5)], [(4, 5)], words)[:2] == (1, 1)


@needs_ffmpeg
def test_news_pipeline(tmp_path):
    """Funde áudio e vídeo, extrai as medidas, decide os cortes, faz a prévia e o relatório de um episódio sintético."""
    episode = tmp_path / "01 - Tema"
    # Ruído rosa em rajadas: fala de mentira com uma pausa longa no meio (4 s a 9 s)
    episode.mkdir()
    ffmpeg("-f", "lavfi", "-i", "anoisesrc=c=pink:d=14:r=48000:a=0.5", "-af", "volume='if(between(t,4,9),0,1)':eval=frame", episode / "voz.wav")
    ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=14", "-i", episode / "voz.wav", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "pcm_s16le", episode / "bruto.mov")
    assert run_script("scripts/news/fuse_audio.py", episode).stdout.count("RESULTADO: OK") == 1
    work = episode / "work"
    merged = read_json(work / "fuse_report.json")["out"]
    run_script("scripts/news/media_features.py", merged, work / "features.npz")
    words = [{"word": f"palavra{index}", "start": start, "end": start + 0.8, "prob": 1} for index, start in enumerate([0.2, 1.2, 2.2, 3.1, 9.1, 10.2, 11.2, 12.2])]
    write_json(work / "transcription.json", {"segments": [{"words": words}]})
    run_script("scripts/news/plan_cuts.py", episode)
    cuts = read_json(work / "cuts.json")
    pause = next(cut for cut in cuts["removed"] if cut["reason"] == "pausa")
    assert 3.9 < pause["start"] < 5 and 8 < pause["end"] < 9.1
    preview = episode / "previa.mp4"
    run_script("scripts/news/render_preview.py", merged, work / "cuts.json", preview, "--encoder", "libx265")
    assert load("scripts/common/media.py").duration_of(preview) == pytest.approx(cuts["stats"]["kept_s"], abs=0.15)
    run_script("scripts/news/report_cuts.py", episode)
    assert "| pausa |" in (episode / "cortes.md").read_text(encoding="utf8")


# ---------- testes antigos e painel ----------
@pytest.mark.parametrize("name", ["engine_geometry", "harvest_catalog", "rounds", "webpage", "news", "frame_rules"])
def test_standalone_suites(name):
    """As suítes que já existiam em scripts/tests continuam passando."""
    run_script(f"scripts/tests/test_{name}.py")


def test_admin_api():
    """Painel: login, permissões, travas de caminho e ciclo de uma imagem (precisa do FastAPI)."""
    python = os.environ.get("ADMIN_PY") or str(ROOT / "admin/backend/venv/bin/python")
    if not Path(python).exists():
        python = sys.executable
    if subprocess.run([python, "-c", "import fastapi, uvicorn, multipart, PIL"], capture_output=True).returncode:
        pytest.skip("precisa das dependências do painel (admin/setup.sh)")
    result = run_script("scripts/tests/test_admin_api.py", ADMIN_PY=python)
    assert "pulado" not in result.stdout


# ---------- fundo ----------
def test_old_background_is_refused():
    """O fundo aposentado não volta sem querer."""
    import background

    with pytest.raises(background.RetiredBackground):
        background.check_background("/x/background_filler_20min.mp4")
    assert background.check_background("/x/meu_fundo.mp4").name == "meu_fundo.mp4"
    assert background.IMAGE.exists()


@needs_ffmpeg
def test_background_video_has_the_asked_length(tmp_path):
    """O vídeo do fundo sai da imagem, com a duração pedida e sem sobras."""
    import background

    media = load("scripts/common/media.py")
    background.build_video(background.IMAGE, tmp_path / "fundo.mp4", 65)
    assert media.duration_of(tmp_path / "fundo.mp4") == pytest.approx(65, abs=0.1)
    assert [path.name for path in tmp_path.iterdir()] == ["fundo.mp4"]


def test_preferred_photo_only_without_year():
    """Sem época vale a foto preferida; com época, a mais próxima."""
    folder = "photos/people/fulano/"
    images = [{"path": folder + "2002_1.jpg", "year": 2002}, {"path": folder + "2014_1.jpg", "year": 2014, "preferred": True}]
    catalog = {"images": images, "aliases": {}}
    assert image_catalog.resolve(catalog, "people/fulano")["year"] == 2014
    assert image_catalog.resolve(catalog, "people/fulano", year=2003)["year"] == 2002


def test_brand_pieces_can_be_turned_off(tmp_path):
    """Vinheta, avatar e música entram ou não conforme as opções; sem vinheta o vídeo acaba com a narração; a música própria se repete."""
    brand = load("scripts/capcut/brand.py")
    second = 1_000_000
    span = lambda start, length: {"start": start * second, "duration": length * second}
    piece = lambda name, length, kind="videos": {
        "segment": {"id": name, "target_timerange": span(0, length), "source_timerange": span(0, length)}, "main": (kind, {"id": name, "path": name}), "extras": [],
    }
    for folder in ("subdraft", "Resources/combination"):
        (tmp_path / "pack" / folder).mkdir(parents=True)
    pack = {"folder": tmp_path / "pack", "roles": {"avatar_start": piece("a", 5), "avatar_continues": piece("b", 50), "final": piece("f", 8), "music": piece("m", 30, "audios")}}

    def names_and_total(**options):
        """Monta um rascunho de 40 s.

        Args:
            **options (Any): Opções da marca.

        Returns:
            tuple: Trilhas por nome e duração em segundos.
        """
        make = lambda name, kind: {"id": name, "type": kind, "name": name, "segments": [{"id": name, "material_id": name, "speed": 1, "target_timerange": span(0, 40), "source_timerange": span(0, 40)}]}
        tracks = [make("filler", "video"), make("clips", "video"), make("narration", "audio")]
        result, total = brand.apply(pack, tracks, {}, tmp_path / "draft", {"draft_materials": []}, 40 * second, None, options=options)
        return {track["name"]: track["segments"] for track in result}, total / second

    tracks, total = names_and_total()
    assert list(tracks) == ["filler", "clips", "avatar", "final", "narration", "music"] and round(total, 1) == 41.1
    own = lambda total: [{"target_timerange": span(0, 20)}, {"target_timerange": span(20, 20)}]
    tracks, total = names_and_total(ending=False, music_segments=own)
    assert "final" not in tracks and total == 40 and len(tracks["music"]) == 2
    assert brand.span_end(tracks["avatar"][-1]) == 40 * second
    assert list(names_and_total(avatar=False, music=False)[0]) == ["filler", "clips", "final", "narration"]
