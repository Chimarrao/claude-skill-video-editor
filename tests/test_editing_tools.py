"""Ferramentas de edição: prévia, troca de um pedaço, aprendizado, Shorts, busca de B-roll, marca d'água, repetidos, zoom e limpeza."""

import argparse
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import draft_reader
import numpy as np
import pytest
from helpers import ROOT, ffmpeg, load, make_tone, make_video, needs_ffmpeg, read_json, run_script, transcription, write_json

import blocks  # noqa: F401  (o motor importa este módulo pelo nome)
import clean_narration
import draft_edit
import draft_format
import gate_reused_broll as reused
import gate_watermark as watermark
import keyframes
import learn_from_edits as learn
import make_short
import mix_level
import narration_clock
import postprocess_draft
import project
import project_writer
import render_draft
import replace_piece
import search_broll
import standard_media
import suggest_shorts
import transitions

MICRO = 1_000_000


# ---------- rascunho para os testes ----------
@pytest.fixture(scope="module")
def draft(tmp_path_factory):
    """Rascunho de 8 s: fundo azul, B-roll verde de 1 a 3 s e vermelho de 4 a 6 s, animação com alpha de 6 a 8 s."""
    folder = tmp_path_factory.mktemp("rascunho")
    overlay = folder / "janela.mov"
    # Metade esquerda amarela, metade direita transparente
    ffmpeg("-f", "lavfi", "-i", "color=black@0:s=1920x1080:r=30:d=2,format=rgba,drawbox=0:0:960:1080:yellow@1:fill:replace=1", "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le", overlay)
    clips = [("verde", 1.0, 1.0, 5.0, 2.0), ("vermelho", 4.0, 0.0, 2.0, 1.0)]
    colors = {"verde": "color=green", "vermelho": "color=red"}
    spec = {
        "name": "Longo", "voice": str(make_tone(folder / "voz.wav", 8)), "filler": str(make_video(folder / "fundo.mp4", 10, "1920x1080", "color=blue")),
        "overlay_parts": [{"file": str(overlay), "start": 6.0, "duration": 2.0}],
        "clips": [{"file": str(make_video(folder / f"{name}.mp4", 6, "1920x1080", colors[name])), "in": first, "out": last, "speed": speed, "t_start": start} for name, start, first, last, speed in clips],
    }
    drafts = folder / "drafts"
    drafts.mkdir()
    run_script("scripts/capcut/build_draft.py", write_json(folder / "spec.json", spec), "--force", CAPCUT_DRAFTS_DIR=drafts, CAPCUT_TEST=1)
    return drafts / "Longo"


@pytest.fixture
def editable(draft, tmp_path):
    """Cópia do rascunho, com data de gravação antiga, como a de um projeto já fechado."""
    copy = tmp_path / "Longo"
    shutil.copytree(draft, copy, symlinks=True)
    long_ago = time.time() - 3600
    os.utime(copy / "draft_info.json", (long_ago, long_ago))
    return copy


def color_at(video, seconds, x, y=50):
    """Cor de um ponto de um vídeo, reduzido a 192 por 108 ou proporcional.

    Args:
        video (Path): O vídeo.
        seconds (float): Instante.
        x (int): Coluna, de 0 a 100.
        y (int): Linha, de 0 a 100.

    Returns:
        str: Letras dos componentes fortes, como RG para amarelo.
    """
    frame = load("scripts/common/media.py").grab_frame(video, seconds, 100, 100)
    return "".join(letter for letter, value in zip("RGB", frame.getpixel((x, y))) if value > 90)


# ---------- prévia ----------
@needs_ffmpeg
def test_preview_shows_the_draft(draft, tmp_path):
    """Cada instante mostra a camada certa, com transparência, e o som sai no tempo e na altura certos."""
    output = tmp_path / "previa.mp4"
    assert render_draft.render(draft, output, tmp_path / "pedacos", 270) == 0
    media = load("scripts/common/media.py")
    assert media.duration_of(output) == pytest.approx(8, abs=0.1)
    assert [color_at(output, moment, 50) for moment in (0.5, 2, 3.5, 5)] == ["B", "G", "B", "R"]
    assert (color_at(output, 7, 20), color_at(output, 7, 80)) == ("RG", "B")
    sound = render_draft.mix_audio(draft_reader.read_draft(draft), 0, 8)
    assert len(sound) == 8 * render_draft.RATE and 0.05 < np.abs(sound).max() < 0.3


@needs_ffmpeg
def test_preview_reuses_what_did_not_change(draft, editable, tmp_path):
    """Sem mudança nada é refeito; mudando um clipe, só o pedaço dele; sem tempo, para e continua depois."""
    work, output = tmp_path / "pedacos", tmp_path / "previa.mp4"
    assert render_draft.render(editable, output, work, 180, budget=0) > 0 and not output.exists()
    assert render_draft.render(editable, output, work, 180) == 0
    before = {path.name: path.stat().st_mtime_ns for path in work.glob("*.mp4")}
    assert render_draft.render(editable, output, work, 180) == 0
    assert {path.name: path.stat().st_mtime_ns for path in work.glob("*.mp4")} == before
    data = read_json(editable / "draft_info.json")
    segment = next(track for track in data["tracks"] if track["name"] == "clips")["segments"][0]
    segment["source_timerange"]["start"] += MICRO // 2
    write_json(editable / "draft_info.json", data)
    assert render_draft.render(editable, output, work, 180) == 0
    after = {path.name: path.stat().st_mtime_ns for path in work.glob("*.mp4")}
    assert len(set(after.items()) - set(before.items())) == 1 and len(after) == len(before)


@needs_ffmpeg
def test_preview_missing_media_and_errors(editable, tmp_path, capsys):
    """Arquivo que falta é avisado e fica de fora; pasta errada é erro."""
    (editable / "media" / "verde.mp4").unlink()
    assert render_draft.main([str(editable), str(tmp_path / "p.mp4"), "--height", "180", "--work", str(tmp_path / "w"), "--to", "3"]) == 0
    assert "verde.mp4" in capsys.readouterr().out and color_at(tmp_path / "p.mp4", 2, 50) == "B"
    assert render_draft.main([str(tmp_path)]) == 1


def test_preview_finds_media_by_name(tmp_path):
    """Mídia fora do lugar é achada pelo nome nas pastas dadas."""
    (tmp_path / "pacote/fundo").mkdir(parents=True)
    (tmp_path / "pacote/fundo/musica.mp3").touch()
    clips = [draft_reader.Clip("/longe/musica.mp3", 0, 1, 0), draft_reader.Clip("/longe/nada.mp3", 0, 1, 0)]
    timeline = draft_reader.Timeline(1920, 1080, 30, 1, [draft_reader.Track("music", "audio", clips)], [], {})
    assert render_draft.settle_media(timeline, [tmp_path / "pacote", tmp_path / "nao_existe"]) == ["/longe/nada.mp3"]
    assert [clip.path for clip in timeline.tracks[0].clips] == [str(tmp_path / "pacote/fundo/musica.mp3")]


def test_preview_geometry():
    """Cortes, tamanho na tela, legenda no lugar e zoom em função do tempo."""
    clips = [draft_reader.Clip("a", MICRO, MICRO, 0), draft_reader.Clip("b", 2 * MICRO, 2 * MICRO, 0)]
    assert render_draft.cut_points(clips, 0, 150, 30) == [(0, 30), (30, 60), (60, 120), (120, 150)]
    assert max(end - start for start, end in render_draft.cut_points([], 0, 3000, 30)) == render_draft.MAX_SLICE * 30
    assert render_draft.placed_size((1920, 1080), (540, 960), 2) == (1080, 607.5)
    vertical = draft_reader.Timeline(1080, 1920, 30, 1, [], [], {})
    assert render_draft.preview_canvas(vertical, 540) == (540, 960)
    caption = draft_reader.Caption("oi {x}", 2 * MICRO, MICRO, {"size": 7, "color": "#112233", "offset_y": -0.5})
    text = render_draft.ass_document([caption], 1.5, (960, 540))
    assert r"\pos(480,405)" in text and "&H332211&" in text and "0:00:00.50,0:00:01.50" in text and "(x)" in text
    zoom = render_draft.zoom_expression(draft_reader.Clip("a", 0, 4 * MICRO, 0, zoom=[(0, 1.0), (4 * MICRO, 1.4)]), 1)
    value = eval(re.sub(r"\bif\(", "pick(", zoom), {"pick": lambda test, yes, no: yes if test else no, "lt": lambda a, b: a < b, "t": 1})
    assert value == pytest.approx(1.2)


# ---------- leitura do rascunho ----------
def test_reader_prefers_the_edited_file(draft, tmp_path):
    """O draft_content.json fica como a skill deixou: vale o draft_info.json, que o CapCut regrava."""
    data = read_json(draft / "draft_info.json")
    write_json(tmp_path / "draft_content.json", {**data, "duration": 1})
    assert draft_reader.read_draft(tmp_path).duration == 1
    write_json(tmp_path / "draft_info.json", {**data, "duration": 2})
    assert draft_reader.read_draft(tmp_path).duration == 2


# ---------- zoom ----------
def test_zoom_goes_through_every_tool():
    """O keyframe entra uma vez só, é lido de volta e vai para o Kdenlive crescendo a partir do centro."""
    segment = {"material_id": "v", "target_timerange": {"start": 0, "duration": 2 * MICRO}, "source_timerange": {"start": 0, "duration": 2 * MICRO}, "clip": {"scale": {"x": 1.0, "y": 1.0}}}
    assert keyframes.add_zoom(segment, 0.1) and not keyframes.add_zoom(segment, 0.5)
    assert draft_reader.scale_keyframes(segment) == [(0, 1.0), (2 * MICRO, 1.1)]
    clip = draft_reader.segment_clip(segment, {"path": "/x.mov"}, {}, "/")
    assert project_writer.zoom_rectangles(clip, 1000, 500, 30) == "0=0 0 1000 500 1;60=-50.000 -25.000 1100.000 550.000 1.000"
    assert draft_reader.scale_keyframes({"common_keyframes": [{"property_type": "KFTypePositionX", "keyframe_list": []}]}) == []


def test_zoom_only_on_photos():
    """Só foto ganha zoom: gravação, nem parada, e print, que já se move na cena, não."""
    materials = {"p": ("videos", {"path": "/w001.mov"}), "f": ("videos", {"path": "/a.png", "type": "photo"}), "v": ("videos", {"path": "/a.mp4"})}

    def segment(material, start):
        """Segmento de um segundo.

        Args:
            material (str): Identificador do material.
            start (float): Começo na fonte, em segundos.

        Returns:
            dict: O segmento.
        """
        return {"id": f"{material}{start}", "material_id": material, "source_timerange": {"start": start * MICRO, "duration": MICRO}}

    tracks = [{"name": "prints", "segments": [segment("p", 0)]}, {"name": "clips", "segments": [segment("f", 0), segment("v", 3), segment("v", 9)]}, {"name": "animacao", "segments": [segment("p", 5)]}]
    assert [item["id"] for item in postprocess_draft.photo_segments(tracks, materials)] == ["f0"]


# ---------- transições ----------
OPTIONS = {"usar": True, "maximo": 3, "intervalo_minimo": 10, **{use: {"tipo": kind, "duracao": 0.5} for use, kind in (("bloco", "diagonal"), ("comparacao", "diagonal"), ("terminal", "terminal"), ("item", "empurrar"), ("print", "empurrar"))}}
BLOCKS = [
    {"k": "A", "s": 0, "e": 20}, {"k": "F", "s": 20, "e": 40}, {"k": "P", "s": 40, "e": 45, "page": "x"}, {"k": "P", "s": 45, "e": 50, "page": "x"},
    {"k": "F", "s": 50, "e": 70}, {"k": "A", "s": 71, "e": 90}, {"k": "F", "s": 90, "e": 100},
]


def test_transitions_are_planned():
    """Print entra sozinho, marca vai para a troca de cena mais perto, e o resto é corte seco."""
    plan, cut = {"blocks": BLOCKS, "end": 100}, transitions.promo.NO_PROMO
    items, left = transitions.plan_transitions(plan, [("a_dois", "bloco"), ("a_tres", "terminal")], {"a_dois": 18.8, "a_tres": 71.2}, cut, OPTIONS)
    assert [(item["t"], item["use"], item["kind"]) for item in items] == [(20, "bloco", "diagonal"), (40, "print", "empurrar"), (71, "terminal", "terminal")] and left == []
    assert transitions.scene_cuts(BLOCKS) == [0, 20, 40, 45, 50, 70, 71, 90]
    none = {**OPTIONS, "print": {"tipo": "nenhuma", "duracao": 0.5}}
    assert transitions.plan_transitions(plan, [], {}, cut, none) == ([], [])


def test_transitions_respect_the_limits():
    """Passou do máximo ou ficou perto demais: saem as menos importantes; ponta do vídeo e propaganda ficam livres."""
    chosen, left = transitions.choose([(10, "print"), (15, "bloco"), (40, "item"), (60, "print"), (80, "terminal"), (15, "item")], 3, 10)
    assert chosen == [(15, "bloco"), (40, "item"), (80, "terminal")] and left == [(10, "print"), (60, "print")]
    cut = transitions.promo.PromoCut(39.5, 40.2, 39, 40.5, 30)
    items, _ = transitions.plan_transitions({"blocks": BLOCKS, "end": 90.5}, [("a", "bloco"), (90, "bloco"), (0.5, "bloco")], {"a": 71}, cut, OPTIONS)
    assert [item["t"] for item in items] == [pytest.approx(71 + 30 - 0.7)]


def test_transition_marks_are_checked():
    """Situação inventada, ou marca longe de qualquer troca de cena, é erro com a explicação."""
    with pytest.raises(project.ProjectError, match="não existe"):
        transitions.snap_marks([("a", "explosao")], {"a": 1}, [1])
    with pytest.raises(project.ProjectError, match="CUTS"):
        transitions.snap_marks([("a", "item")], {"a": 30}, [20, 40])


@needs_ffmpeg
def test_transition_track_on_a_draft(draft):
    """A trilha entra abaixo do avatar, a 1x, com o corte no meio, e o avatar continua por cima."""
    data = read_json(draft / "draft_info.json")
    data["tracks"].insert(3, {**data["tracks"][0], "id": "av", "name": "avatar", "segments": [dict(data["tracks"][0]["segments"][0], id="s")]})
    items = [{"t": 4.0, "use": "bloco", "kind": "diagonal", "duration": 0.5}]
    transitions.add_track(data, items, [draft / "transicao_diagonal_x.mp4"], 30)
    names = [track["name"] for track in data["tracks"]]
    assert names.index("transicoes") == names.index("avatar") - 1
    segment, = data["tracks"][names.index("transicoes")]["segments"]
    assert segment["target_timerange"] == {"start": round(113 * MICRO / 30), "duration": pytest.approx(0.5 * MICRO, abs=1)}
    assert segment["speed"] == 1 and segment["render_index"] < data["tracks"][names.index("avatar")]["segments"][0]["render_index"]
    material = next(item for item in data["materials"]["videos"] if item["id"] == segment["material_id"])
    assert material["path"].endswith("/media/transicao_diagonal_x.mp4")


@needs_ffmpeg
def test_stills_have_the_exact_color(draft, tmp_path):
    """O quadro tirado do rascunho é o que está na tela, sem o que foi deixado de fora."""
    stills = render_draft.StillMaker(draft, ("overlay",))
    seen = []
    for frame in (15, 60, 210):
        stills.save(frame, tmp_path / "q.png")
        seen.append(cv2.imread(str(tmp_path / "q.png"))[540, 480].tolist())
    assert [max(range(3), key=pixel.__getitem__) for pixel in seen] == [0, 1, 0]


@needs_ffmpeg
def test_transition_seam_keeps_the_brightness(draft, tmp_path):
    """Tirar o quadro e gravar de volta, do jeito que a transição faz, não escurece a imagem: a emenda não pisca."""
    render_draft.StillMaker(draft, ("overlay",)).save(15, tmp_path / "q.png")
    script = (ROOT / "template/webdoc_engine/engine/rtrans.mjs").read_text(encoding="utf8")
    back = re.search(r"'(scale=out_color_matrix[^']+)'", script).group(1)

    def luma(source, *filters):
        """Média do brilho de um quadro.

        Args:
            source (Path): Imagem ou vídeo.
            *filters (str): Opções do ffmpeg.

        Returns:
            float: De 0 a 255.
        """
        raw = REAL_RUN(["ffmpeg", "-v", "error", "-i", str(source), *filters, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], capture_output=True, check=True).stdout
        return float(np.frombuffer(raw, np.uint8)[: 1920 * 1080].mean())

    assert luma(tmp_path / "q.png", "-vf", back) == pytest.approx(luma(draft / "media/fundo.mp4"), abs=0.3)


# ---------- troca de um pedaço ----------
@needs_ffmpeg
def test_replace_changes_one_piece_only(editable, tmp_path, monkeypatch):
    """O pedaço novo entra no lugar do antigo e o resto do projeto fica igual, byte a byte; desfazer volta ao que era."""
    monkeypatch.setattr(draft_edit.subprocess, "run", lambda *a, **k: argparse.Namespace(returncode=1) if a[0][0] == "pgrep" else REAL_RUN(*a, **k))
    original = (editable / "draft_info.json").read_bytes()
    new_file = make_video(tmp_path / "novo.mp4", 10, "1280x720", "color=white")
    assert replace_piece.main([str(editable), "--at", "2", "--file", str(new_file), "--in", "2"]) == 0
    before, after = json.loads(original), read_json(editable / "draft_info.json")
    pairs = [(old, new) for track_a, track_b in zip(before["tracks"], after["tracks"]) for old, new in zip(track_a["segments"], track_b["segments"])]
    changed = [(old, new) for old, new in pairs if old != new]
    assert len(changed) == 1
    old, new = changed[0]
    assert {key for key in new if new[key] != old[key]} == {"material_id", "source_timerange"}
    assert new["source_timerange"] == {"start": 2 * MICRO, "duration": 4 * MICRO} and (editable / "media/novo.mp4").exists()
    timeline_copy = next((editable / "Timelines").glob("*/draft_info.json"))
    assert timeline_copy.read_bytes() == (editable / "draft_info.json").read_bytes()
    assert draft_reader.missing_files(draft_reader.read_draft(editable)) == []
    assert replace_piece.main([str(editable), "--undo"]) == 1, "acabou de gravar: precisa esperar"
    long_ago = time.time() - 3600
    os.utime(editable / "draft_info.json", (long_ago, long_ago))
    assert replace_piece.main([str(editable), "--undo"]) == 0
    assert (editable / "draft_info.json").read_bytes() == original
    assert replace_piece.main([str(editable), "--undo"]) == 1


# O run de verdade, para o teste acima só desviar o pgrep
REAL_RUN = draft_edit.subprocess.run


@needs_ffmpeg
def test_replace_refuses_what_is_not_safe(editable, tmp_path, monkeypatch, capsys):
    """Trecho curto demais, pedaço inexistente, CapCut aberto ou recém-gravado: recusa e não toca em nada."""
    monkeypatch.setattr(draft_edit.subprocess, "run", lambda *a, **k: argparse.Namespace(returncode=1) if a[0][0] == "pgrep" else REAL_RUN(*a, **k))
    original = (editable / "draft_info.json").read_bytes()
    short = make_video(tmp_path / "curto.mp4", 1, "640x360")
    for arguments, message in (
        (["--at", "2", "--file", str(short)], "o trecho pede"),
        (["--at", "3.5", "--file", str(short)], "não há pedaço"),
        (["--number", "9", "--file", str(short)], "não existe"),
        (["--track", "nada", "--number", "1", "--file", str(short)], "não encontrada"),
        (["--number", "1", "--file", str(tmp_path / "x.mp4")], "arquivo não encontrado"),
    ):
        assert replace_piece.main([str(editable), *arguments]) == 1
        assert message in capsys.readouterr().out
    os.utime(editable / "draft_info.json")
    assert replace_piece.main([str(editable), "--at", "2", "--file", str(short)]) == 1
    assert "feche o CapCut" in capsys.readouterr().out
    assert (editable / "draft_info.json").read_bytes() == original and not (editable / "media/curto.mp4").exists()
    monkeypatch.setattr(draft_edit.subprocess, "run", lambda *a, **k: argparse.Namespace(returncode=0))
    with pytest.raises(draft_edit.EditError, match="está aberto"):
        draft_edit.DraftEditor(editable, tmp_path / "b").check_closed()


def test_editor_catches_extra_changes_and_late_edits(editable, tmp_path):
    """Mudança além do combinado é barrada; edição do usuário no meio do caminho ou depois da troca nunca é apagada."""
    editor = draft_edit.DraftEditor(editable, tmp_path / "copias")
    first, second = (segment for track in editor.draft["tracks"] if track["name"] == "clips" for segment in track["segments"])
    first["volume"] = second["volume"] = 0.5
    with pytest.raises(draft_edit.EditError, match="mais do que foi pedido"):
        editor.verify({first["id"]: ("volume",)})
    second["volume"] = 0.0
    editor.verify({first["id"]: ("volume",)})
    editor.draft["duration"] += 1
    with pytest.raises(draft_edit.EditError, match="opções do projeto"):
        editor.verify({first["id"]: ("volume",)})
    editor.draft["duration"] -= 1
    os.utime(editable / "draft_info.json")
    with pytest.raises(draft_edit.EditError, match="mudou enquanto"):
        editor.save()
    fresh = draft_edit.DraftEditor(editable, tmp_path / "copias")
    fresh.save()
    write_json(editable / "draft_info.json", {**fresh.draft, "name": "editado"})
    with pytest.raises(draft_edit.EditError, match="editado depois"):
        draft_edit.undo(editable, tmp_path / "copias")


def test_failed_write_goes_back(editable, tmp_path, monkeypatch):
    """Falha no meio da gravação: todos os arquivos voltam ao que eram."""
    editor = draft_edit.DraftEditor(editable, tmp_path / "copias")
    original, calls = (editable / "draft_info.json").read_bytes(), []

    def failing(source, target):
        """Grava o primeiro arquivo e falha no segundo.

        Args:
            source (Path): Arquivo provisório.
            target (Path): Destino.
        """
        calls.append(target)
        if len(calls) > 1:
            raise OSError("disco cheio")
        REAL_REPLACE(source, target)

    monkeypatch.setattr(draft_edit.os, "replace", failing)
    editor.draft["name"] = "outro"
    with pytest.raises(draft_edit.EditError, match="voltou ao que era"):
        editor.save()
    assert len(calls) == 2 and (editable / "draft_info.json").read_bytes() == original


# O replace de verdade, usado pelo teste acima
REAL_REPLACE = os.replace


@needs_ffmpeg
def test_replace_list_and_new_speed(editable, tmp_path):
    """A listagem numera os pedaços; velocidade nova vale no segmento e no material auxiliar."""
    lines = replace_piece.list_pieces(read_json(editable / "draft_info.json"), "clips")
    assert len(lines) == 3 and "verde.mp4" in lines[1] and "2x" in lines[1]
    editor = draft_edit.DraftEditor(editable, tmp_path / "c")
    segment = replace_piece.pick_segment(replace_piece.find_track(editor.draft, "clips"), number=2)
    replace_piece.replace(editor, segment, make_video(tmp_path / "n.mp4", 7, "1920x800"), 0, 3)
    speeds = [item["speed"] for item in editor.draft["materials"]["speeds"] if item["id"] in segment["extra_material_refs"]]
    assert segment["speed"] == 3 and speeds == [3] and segment["source_timerange"]["duration"] == 6 * MICRO
    assert segment["clip"]["scale"]["x"] == draft_format.cover_scale(1920, 800)


# ---------- aprender com a edição ----------
def edited_draft(**changes):
    """Rascunho com as trilhas de um vídeo pronto, com alguns números trocados.

    Args:
        **changes (Any): speed, captions, music, ending, ending_speed, avatar, pop e pop_volume.

    Returns:
        dict: O rascunho.
    """
    values = {"speed": 2.0, "captions": 10, "music": 0.47, "ending": 93.0, "ending_speed": 1.0, "avatar": 9, "pop": 8, "pop_volume": 0.11, **changes}
    materials = {
        "videos": [{"id": "b", "path": "m/broll.mp4"}, {"id": "a", "path": "m/avatar_loop.mov"}, {"id": "v", "path": ""}, {"id": "w", "path": "m/w001.mov"}],
        "audios": [{"id": "n", "path": "m/voice_narration.wav"}, {"id": "p", "path": "m/sfx_pop.wav"}, {"id": "m", "path": "x.mp3"}], "texts": [{"id": "t"}], "drafts": [{"id": "d"}],
    }

    def track(name, kind, material, count, length, first=0.0, speed=1.0, volume=1.0, extras=()):
        """Trilha com segmentos iguais, um atrás do outro.

        Args:
            name (str): Nome.
            kind (str): Tipo.
            material (str): Identificador do material.
            count (int): Quantidade.
            length (float): Duração de cada um, em segundos.
            first (float): Começo do primeiro.
            speed (float): Velocidade.
            volume (float): Volume.
            extras (tuple): Materiais auxiliares.

        Returns:
            dict: A trilha.
        """
        spans = [{"start": int((first + index * length) * MICRO), "duration": int(length * MICRO)} for index in range(count)]
        return {"name": name, "type": kind, "segments": [{"material_id": material, "target_timerange": span, "speed": speed, "volume": volume, "extra_material_refs": list(extras)} for span in spans]}

    return {"materials": materials, "tracks": [
        track("clips", "video", "b", 10, 6, speed=values["speed"]), track("animacao", "video", "w", 6, 5), track("avatar", "video", "a", values["avatar"], 10),
        track("final", "video", "v", 1 if values["ending"] else 0, 8, values["ending"] or 0, values["ending_speed"], extras=("d",)), track("", "text", "t", values["captions"], 2),
        track("narration", "audio", "n", 1, 100), track("music", "audio", "m", 1, 100, volume=values["music"]), track("SFX", "audio", "p", values["pop"], 1, volume=values["pop_volume"]),
    ]}


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, {}),
        ({"captions": 0}, {"legendas": False}),
        ({"speed": 1.5}, {"velocidade": 1.5}),
        ({"music": 0.3}, {"musica_volume": 0.3}),
        ({"music": 0.48}, {}),
        ({"ending": 90.0, "ending_speed": 0.8}, {"vinheta_antes": 10.0, "vinheta_velocidade": None}),
        ({"ending": 0}, {"vinheta_fora": False}),
        ({"avatar": 1}, {"avatar_fora": False}),
        ({"pop": 2}, {"som_fora:sfx_pop.wav": None}),
        ({"pop_volume": 0.2}, {"som_volume:sfx_pop.wav": None}),
    ],
)
def test_learning_reads_the_taste(changes, expected):
    """Cada mudança vira a sugestão certa; ajuste pequeno não vira nada."""
    found = learn.suggestions(learn.summarize(edited_draft()), learn.summarize(edited_draft(**changes)))
    assert {item["id"]: item["value"] for item in found} == expected


def test_learning_sees_stock_clips():
    """Clipe de banco mais lento e repetição tirada aparecem na lista."""
    def summary(speed, names, screens=0):
        """Medidas de um rascunho com clipes de banco e telas gravadas a 2x.

        Args:
            speed (float): Velocidade dos clipes de banco.
            names (str): Uma letra por clipe de banco.
            screens (int): Telas gravadas, depois deles.

        Returns:
            dict: As medidas.
        """
        materials = [{"id": name, "path": f"/x/banco_de_{name} - cena.mp4"} for name in set(names)] + [{"id": "tela", "path": "/x/gravacao_de_tela.mp4"}]
        pieces = [(name, speed) for name in names] + [("tela", 2.0)] * screens
        segments = [{"material_id": name, "speed": rate, "target_timerange": {"start": index * 5 * MICRO, "duration": 4 * MICRO}} for index, (name, rate) in enumerate(pieces)]
        return learn.summarize({"materials": {"videos": materials}, "tracks": [{"type": "video", "name": "clips", "segments": segments}]})

    found = {item["id"]: item for item in learn.suggestions(summary(2.0, "abcda"), summary(1.5, "abcd"))}
    assert found["velocidade_de_banco"]["value"] == 1.5 and found["velocidade_de_banco"]["option"] == "broll.velocidade_de_banco"
    assert "tirou 1 de 1" in found["bancos_repetidos"]["text"]
    listed = {item["id"]: item for item in learn.suggestions(summary(2.0, "abc", 5), summary(1.5, "abc", 5))}
    assert "deixou 3 clipes" in listed["clipes_mais_lentos"]["text"] and "velocidade" not in listed


def test_learning_history_and_apply(tmp_path, capsys):
    """Duas vezes a mesma coisa vira sugestão firme; aplicar muda só aquela opção e mantém os comentários."""
    config = tmp_path / "config.json"
    shutil.copy(ROOT / "config.json", config)
    base = ["--history", str(tmp_path / "h.json"), "--config", str(config)]
    for name in ("um", "dois"):
        folder = tmp_path / name
        write_json(folder / "draft_content.json", edited_draft())
        write_json(folder / "draft_info.json", edited_draft(speed=1.5, ending_speed=0.8))
        assert learn.main([str(folder), *base]) == 0
    output = capsys.readouterr().out
    assert "[de olho, 1 vídeo(s)]" in output and "[firme, 2 vídeo(s)] B-roll de 2x para 1.5x · broll.velocidade: 2.0 -> 1.5" in output
    before = config.read_text(encoding="utf8")
    assert learn.main(["--apply", "2", *base]) == 1, "a velocidade da vinheta não é opção do config.json"
    assert config.read_text(encoding="utf8") == before
    assert learn.main(["--apply", "1", *base]) == 0
    assert config.read_text(encoding="utf8") == before.replace('"velocidade": 2.0', '"velocidade": 1.5')
    assert learn.main([str(tmp_path / "nada"), *base]) == 1


# ---------- Shorts ----------
def narrated_draft(*pieces, promo=None):
    """Rascunho só com a narração, em pedaços.

    Args:
        *pieces (tuple): Trios (começo no vídeo, duração, começo na narração), em segundos.
        promo (Optional[tuple]): Começo e duração da propaganda.

    Returns:
        dict: O rascunho.
    """
    segments = [{"material_id": "n", "target_timerange": {"start": start * MICRO, "duration": length * MICRO}, "source_timerange": {"start": source * MICRO}} for start, length, source in pieces]
    segments += [{"material_id": "p", "target_timerange": {"start": promo[0] * MICRO, "duration": promo[1] * MICRO}}] if promo else []
    return {"materials": {"audios": [{"id": "n", "path": "m/voice_narration.wav"}, {"id": "p", "path": "m/anuncio.wav"}]}, "tracks": [{"type": "audio", "name": "narration", "segments": segments}]}


def test_narration_clock_follows_the_user_cuts():
    """Trecho cortado some, trecho deslocado anda, e a propaganda é reconhecida como outra voz."""
    clock = narration_clock.NarrationClock(narrated_draft((0, 10, 0), (22, 10, 15), promo=(10, 12)))
    assert [clock.to_video(moment) for moment in (5, 12, 16, 30)] == [5, None, 23, None]
    assert clock.has_foreign_voice(5, 11) and not clock.has_foreign_voice(22, 30)
    words = clock.words(transcription("um dois três quatro", start=9.2, word_length=0.3, gap=2))
    assert [word["w"] for word in words] == ["um", "três"] or [word["w"] for word in words][0] == "um"


def test_short_suggestions():
    """Começo e fim em frase completa, dentro do tempo, fora da propaganda, e sem repetir o mesmo trecho."""
    speech = "Você sabia que o Mint perdeu 3 recursos? Ele mudou bastante nesse ano que passou. O kernel novo traz melhorias grandes para todos. Isso ajuda quem tem computador antigo em casa."
    words = transcription(speech, word_length=0.5, gap=0.1)["segments"][0]["words"]
    clock = narration_clock.NarrationClock(narrated_draft((0, 60, 0)))
    found = suggest_shorts.candidates(words, clock, 8, 15)
    assert found and all(8 <= item["end"] - item["start"] <= 15 and item["text"][-1] in ".?" for item in found)
    top = suggest_shorts.best(found, 3)
    assert top[0]["text"].startswith("Você sabia") and "abre com pergunta" in top[0]["reasons"]
    dependent = next(item for item in found if item["text"].startswith("Ele"))
    assert dependent["score"] < top[0]["score"] and "começo depende do que veio antes" in dependent["reasons"]
    blocked = narration_clock.NarrationClock(narrated_draft((0, 60, 0), promo=(0, 60)))
    assert suggest_shorts.candidates(words, blocked, 8, 15) == []


def test_title_is_balanced():
    """Título em poucas linhas, sem palavra sozinha no fim."""
    assert make_short.wrap_title("O que muda no Mint 27") == "O QUE MUDA\nNO MINT 27"
    assert make_short.wrap_title("CachyOS") == "CACHYOS"
    assert make_short.wrap_title("Supercalifragilisticoespialidoso é bom").split("\n")[0].startswith("SUPER")


@needs_ffmpeg
def test_make_short(draft, tmp_path, monkeypatch):
    """Projeto em pé com fundo próprio, B-roll ampliado, título, legendas e som; o vídeo longo não muda."""
    monkeypatch.setenv("CAPCUT_TEST", "1")
    monkeypatch.setenv("CAPCUT_DRAFTS_DIR", str(tmp_path))
    monkeypatch.setattr(make_short.draft_project, "DRAFTS", tmp_path)
    monkeypatch.setattr(make_short, "vertical_background", lambda folder, seconds, output: make_video(output, seconds + 1, "1080x1920", "color=blue"))
    write_json(tmp_path / "animacao/transcription.json", transcription("olha só que coisa boa. acabou aqui agora", start=1.0, word_length=0.4, gap=0.1))
    before = (draft / "draft_info.json").read_bytes()
    result = make_short.make(draft, tmp_path / "animacao", 1.0, 5.0, "Título de teste", "Curto")
    data = read_json(result / "draft_info.json")
    assert (draft / "draft_info.json").read_bytes() == before
    assert (data["canvas_config"]["width"], data["canvas_config"]["height"], data["canvas_config"]["ratio"]) == (1080, 1920, "9:16")
    tracks = {track["name"] or "legenda": track["segments"] for track in data["tracks"]}
    assert [segment["clip"]["scale"]["x"] for segment in tracks["clips"]] == [1.4, 1.4]
    assert tracks["clips"][0]["target_timerange"]["start"] == pytest.approx(0.1 * MICRO, abs=MICRO / 25)
    assert len(tracks["titulo"]) == 1 and tracks["legenda"] and tracks["narration"]
    ends = [segment["target_timerange"]["start"] + segment["target_timerange"]["duration"] for segments in tracks.values() for segment in segments]
    assert max(ends) <= data["duration"] + 1
    assert render_draft.render(result, tmp_path / "s.mp4", tmp_path / "w", 270) == 0
    assert (color_at(tmp_path / "s.mp4", 1, 50, 50), color_at(tmp_path / "s.mp4", 1, 50, 90)) == ("G", "B")
    with pytest.raises(make_short.ShortError, match="já existe"):
        make_short.make(draft, tmp_path / "animacao", 1.0, 5.0, "x", "Curto")
    with pytest.raises(make_short.ShortError, match="já é em pé"):
        make_short.make(result, tmp_path / "animacao", 0, 2, "x", "Outro")


# ---------- busca de B-roll ----------
NAMES = {"linuxmint": "logos/linux_mint", "mint": "logos/linux_mint", "fedora": "logos/fedora", "kde": "logos/kde"}


def test_topics_from_the_narration():
    """Conta citações, junta apelidos, guarda a versão e ignora nome comum em minúscula."""
    text = "O Linux Mint 27 saiu. O Mint mudou, e o Fedora 45 também. O fedora do chapéu não conta. Fedora de novo. KDE uma vez."
    topics = search_broll.find_topics(text, NAMES)
    assert [(topic["name"], topic["mentions"], topic["versions"]) for topic in topics] == [("Linux Mint", 2, ["27"]), ("Fedora", 2, ["45"])]


def test_candidates_are_rated():
    """Assunto certo e versão certa sobem; live, vídeo fora do assunto e repetido caem."""
    topic = {"name": "Fedora", "key": "fedora", "versions": ["45"]}
    now = 10 * search_broll.YEAR

    def points(title, **fields):
        """Nota de um resultado.

        Args:
            title (str): Título do vídeo.
            **fields (Any): Outros campos.

        Returns:
            Optional[int]: A nota.
        """
        return search_broll.score({"id": "x", "title": title, "duration": 300, **fields}, topic, {"usado": "Vídeo"}, now)[0]

    assert points("Fedora 45 overview") > points("Fedora overview") > points("Fedora podcast")
    assert points("Fedora 45 overview") > points("Fedora 40 overview")
    assert points("Ubuntu tour") is None and points("Fedora tour", duration=20) is None and points("Fedora tour", live_status="is_live") is None
    assert points("Fedora tour", timestamp=now - 1) > points("Fedora tour", timestamp=0)
    assert points("Fedora tour", id="usado") < points("Fedora tour")


def test_search_flow(tmp_path, monkeypatch, capsys):
    """Da narração à lista numerada, sem repetir o que já está na pasta nem aceitar menos de 1080p."""
    (tmp_path / "Teste - narração.txt").write_text("O Fedora é bom. Use Fedora. Fedora!", encoding="utf8")
    (tmp_path / "Assets/videos").mkdir(parents=True)
    (tmp_path / "Assets/videos/AAAAAAAAAAA - Fedora antigo.mp4").touch()
    entries = [{"id": letter * 11, "title": f"Fedora tour {letter}", "duration": 200, "channel": "C"} for letter in "ABCD"]

    def answer(*arguments):
        """Resposta falsa do yt-dlp.

        Args:
            *arguments (str): Opções.

        Returns:
            dict: Busca ou página de um vídeo.
        """
        if arguments[0] == "--flat-playlist":
            return {"entries": entries}
        return {"formats": [{"height": 720 if "BBB" in arguments[0] else 1080}]}

    monkeypatch.setattr(search_broll, "run_downloader", answer)
    monkeypatch.setattr(search_broll, "used_sources", dict)
    monkeypatch.setattr(search_broll, "PAGE_PAUSE", 0)
    monkeypatch.setattr(search_broll, "stock_titles", lambda topic: [])
    assert search_broll.main([str(tmp_path)]) == 0
    assert [item["id"][0] for item in read_json(tmp_path / "Assets/candidatos.json")] == ["C", "D"]
    output = capsys.readouterr().out
    assert "já tem 1" in output and "1. [Fedora tour C]" in output and "sem nenhum vídeo ainda: nenhum" in output
    monkeypatch.setattr(search_broll, "run_downloader", lambda *arguments: None)
    assert search_broll.main([str(tmp_path)]) == 1 and "busca falhou" in capsys.readouterr().out
    # a busca funciona, mas a página de cada vídeo está bloqueada: o candidato aparece com o aviso
    monkeypatch.setattr(search_broll, "run_downloader", lambda *arguments: answer(*arguments) if "--flat-playlist" in arguments else None)
    assert search_broll.main([str(tmp_path)]) == 0 and "resolução não conferida" in capsys.readouterr().out
    assert search_broll.download(tmp_path, [9]) == 1


# ---------- marca d'água ----------
def moving_scene(count=24):
    """Quadros em que tudo muda: ruído suave diferente a cada um.

    Args:
        count (int): Quantidade.

    Returns:
        ndarray: Os quadros.
    """
    random = np.random.default_rng(3)
    small = random.integers(20, 200, (count, 12, 20), dtype=np.uint8)
    return np.stack([cv2.resize(frame, (watermark.WIDTH, watermark.HEIGHT), interpolation=cv2.INTER_CUBIC) for frame in small])


def test_watermark_is_found():
    """Desenho semitransparente parado no canto, com a cena mudando atrás."""
    frames = moving_scene()
    assert watermark.find_marks(frames) == []
    for frame in frames:
        layer = frame.copy()
        cv2.circle(layer, (580, 50), 16, 255, 4)
        frame[:] = cv2.addWeighted(layer, 0.6, frame, 0.4, 0)
    (x, y, width, height), = watermark.find_marks(frames)
    assert abs(x + width / 2 - 580) < 6 and abs(y + height / 2 - 50) < 6


def test_watermark_ignores_the_system():
    """Ícone na barra do sistema, desenho no meio da tela e cena toda parada não são marca."""
    panel = moving_scene()
    panel[:, -18:] = 30
    panel[:, -14:-4, 20:30] = 250
    middle = moving_scene()
    for frame in middle:
        cv2.rectangle(frame, (300, 160), (340, 200), 255, 4)
    still = np.repeat(moving_scene(1), 24, axis=0)
    assert [watermark.find_marks(frames) for frames in (panel, middle, still)] == [[], [], []]


@needs_ffmpeg
def test_watermark_command(tmp_path, monkeypatch, capsys):
    """Pela linha de comando: reprova o vídeo marcado, mostra a folha, e aprova o limpo."""
    monkeypatch.setattr(watermark.project, "ANIMATION_DIR", tmp_path)
    scene = ["-f", "lavfi", "-i", "mandelbrot=s=640x360:r=10:end_pts=200:end_scale=0.01", "-t", 20, "-g", 5, "-pix_fmt", "yuv420p"]
    ffmpeg(*scene, tmp_path / "limpo.mp4")
    mark = "drawbox=x=560:y=40:w=30:h=30:color=white:t=4,drawbox=x=570:y=50:w=10:h=10:color=black:t=fill"
    ffmpeg("-f", "lavfi", "-i", f"testsrc2=s=640x360:r=10,rotate=t:c=gray,{mark}", "-t", 20, "-g", 5, "-pix_fmt", "yuv420p", tmp_path / "marcado.mp4")
    monkeypatch.setattr("sys.argv", ["x", "--files", str(tmp_path / "limpo.mp4")])
    assert watermark.main() == 0
    monkeypatch.setattr("sys.argv", ["x", "--files", str(tmp_path / "marcado.mp4")])
    assert watermark.main() == 1 and (tmp_path / "sheets/marcas.jpg").exists()
    assert "topo direito" in capsys.readouterr().out


def test_watermark_resumes_where_it_stopped(tmp_path, monkeypatch):
    """Sem tempo, diz quanto falta; a fonte limpa não é lida de novo, a não ser que o arquivo mude."""
    monkeypatch.setattr(watermark, "CLEAN_FILE", tmp_path / "limpas.json")
    read = []
    monkeypatch.setattr(watermark, "inspect", lambda path: (read.append(path.name), (None, []))[1])
    targets = {name: tmp_path / f"{name}.mp4" for name in ("a", "b")}
    for path in targets.values():
        path.write_bytes(b"x")
    assert watermark.check_targets(targets, 0) == ([], 2) and not read
    assert watermark.check_targets(targets, 60) == ([], 0) and len(read) == 2
    targets["a"].write_bytes(b"outro")
    assert watermark.check_targets(targets, 60) == ([], 0) and read[2:] == ["a.mp4"]


# ---------- B-roll repetido ----------
def test_repeated_excerpts():
    """Mesmo trecho e mesma imagem são avisados; outro ponto da fonte, arquivo recortado e o próprio vídeo, não."""
    one, other = "0" * 64, "f" * 64

    def excerpt(identifier, first, last, prints=(), cut=False):
        """Trecho no formato da lista.

        Args:
            identifier (str): ID da fonte.
            first (float): Começo.
            last (float): Fim.
            prints (tuple): Impressões digitais.
            cut (bool): É arquivo recortado.

        Returns:
            dict: O trecho.
        """
        return {"id": identifier, "in": first, "out": last, "t": 0, "cut": cut, "prints": list(prints)}

    registry = {"Antigo": [excerpt("a", 10, 20, (one, one, one))], "Este": [excerpt("b", 0, 9)]}
    plan = [excerpt("a", 18, 30), excerpt("a", 40, 50), excerpt("c", 0, 5, (one, one, other)), excerpt("c", 0, 5, (one, other, None)), excerpt("a", 10, 20, cut=True), excerpt("b", 0, 9)]
    found = reused.find_repeats(plan, registry, "Este")
    assert [(number, kind) for number, kind, _, _ in found] == [(1, "MESMO TRECHO"), (3, "MESMA IMAGEM")]
    assert reused.distance(one, other) == 256


@needs_ffmpeg
def test_fingerprint_survives_another_download(tmp_path):
    """O mesmo quadro em outra resolução e compressão combina; outro quadro não; tela lisa não gera impressão."""
    big = tmp_path / "a.mp4"
    ffmpeg("-f", "lavfi", "-i", "mandelbrot=s=1280x720:r=10:end_pts=100:end_scale=0.005", "-t", 10, "-pix_fmt", "yuv420p", big)
    ffmpeg("-i", big, "-vf", "scale=640:360", "-crf", 34, tmp_path / "b.mp4")
    first, again, later = reused.fingerprint(big, 2), reused.fingerprint(tmp_path / "b.mp4", 2), reused.fingerprint(big, 9)
    assert reused.distance(first, again) <= reused.MAX_DISTANCE < reused.distance(first, later)
    assert reused.fingerprint(make_video(tmp_path / "c.mp4", 1, source="color=black"), 0) is None


@needs_ffmpeg
def test_registry_import(tmp_path, monkeypatch, capsys):
    """Vídeo antigo entra na lista a partir da pasta dele, sem executar o blocks.py."""
    monkeypatch.setenv("BROLL_REGISTRY", str(tmp_path / "lista.json"))
    folder = tmp_path / "Antigo/animacao"
    make_video(tmp_path / "Antigo/Assets/videos/corte.mp4", 4)
    write_json(tmp_path / "Antigo/Assets/origens.json", {"corte": "ABCDEFGHIJK"})
    write_json(folder / "plan.json", {"clips": [{"src": "A", "in": 0, "out": 2, "t": 5}]})
    (folder / "blocks.py").write_text("SRC={'A':'corte'}\nraise SystemExit('não executar')\n", encoding="utf8")
    monkeypatch.setattr("sys.argv", ["x", "--import", str(folder)])
    assert reused.main() == 0
    (excerpt,), = read_json(tmp_path / "lista.json").values()
    assert excerpt["id"] == "ABCDEFGHIJK" and excerpt["cut"] and len(excerpt["prints"]) == 3
    assert project.ANIMATION_DIR.exists()


# ---------- limpeza da narração ----------
def test_pause_rules():
    """A pontuação decide quanto fica, a primeira pausa longa é mantida e o corte é só no miolo."""
    words = [{"word": word, "start": start, "end": end} for word, start, end in (("um,", 0, 1), ("dois.", 2, 3), ("três?", 5, 6), ("quatro", 7, 8), ("cinco", 9, 10))]
    silences = [(1, 2), (3, 5), (6, 7), (8, 9)]
    preserved = clean_narration.structural_pause(silences, 10, 1.5)
    assert preserved == [(3, 5)]
    cuts = clean_narration.decide_cuts(silences, words, preserved)
    assert [(cut["kind"], cut["kept"]) for cut in cuts] == [("virgula", 0.2), ("enfase", 0.36), ("interna", 0.2)]
    spans = clean_narration.kept_spans(cuts, 10)
    assert spans[0] == (0.0, 1.045) and spans[1][0] == pytest.approx(1.845) and spans[-1][1] == 10
    assert clean_narration.parse_span("0:54.5-1:02") == (54.5, 62.0)
    with pytest.raises(argparse.ArgumentTypeError):
        clean_narration.parse_span("cinco")


@needs_ffmpeg
def test_cleaning_copies_the_samples(tmp_path, capsys):
    """Sem perda: o que fica é igual ao original, amostra por amostra; não grava por cima sem ordem."""
    source = tmp_path / "sem-título.wav"
    ffmpeg("-f", "lavfi", "-i", "sine=f=300:r=44100:d=4", "-af", "volume=0:enable='between(t,1,2.5)'", "-c:a", "pcm_s24le", source)
    before = source.read_bytes()
    assert clean_narration.main([str(source), "--sem-stt", "--sem-estrutural"]) == 0
    result = tmp_path / "pronto.wav"
    header, cleaned = clean_narration.read_wav_header(source), clean_narration.read_wav_header(result)
    assert source.read_bytes() == before and cleaned["format"] == header["format"]
    seconds = cleaned["size"] / cleaned["block"] / cleaned["rate"]
    assert seconds == pytest.approx(2.7, abs=0.02)
    start = header["offset"]
    assert result.read_bytes()[cleaned["offset"] : cleaned["offset"] + 100000] == before[start : start + 100000]
    assert read_json(tmp_path / "pronto_limpeza/cortes.json")["cuts"][0]["kind"] == "interna"
    capsys.readouterr()
    assert clean_narration.main([str(source), "--sem-stt"]) == 1 and "--forcar" in capsys.readouterr().out
    assert clean_narration.main([str(source), "--saida", str(source)]) == 1


def test_cleaning_is_never_called_by_the_pipeline():
    """O usuário roda a limpeza antes e edita o áudio: nenhum outro script pode chamá-la."""
    callers = [path for folder in ("scripts", "template") for suffix in ("*.py", "*.sh", "*.mjs") for path in (ROOT / folder).rglob(suffix) if "node_modules" not in str(path) and "clean_narration" in path.read_text(encoding="utf8", errors="ignore")]
    assert [path.name for path in callers] == ["clean_narration.py"]


# ---------- nível do áudio ----------
def speech_like(path, peak=0.75, seconds=12):
    """Voz de mentira, em mono: tom modulado, com um pico alto e curto a cada seis segundos.

    Args:
        path (Path): Arquivo de saída.
        peak (float): Altura dos picos.
        seconds (int): Duração.

    Returns:
        numpy.ndarray: As amostras.
    """
    clock = np.arange(44100 * seconds) / 44100
    level = np.where(clock % 6 < 0.004, peak, 0.12 * (1 + np.sin(2 * np.pi * 3 * clock)) / 2)
    samples = (level * np.sin(2 * np.pi * 440 * clock)).astype("f4")[:, None]
    mix_level.encode(samples, 44100, path)
    return samples


@needs_ffmpeg
def test_voice_gets_louder_and_nothing_else(tmp_path):
    """Sai mais alta, em estéreo, com os picos contidos e o resto idêntico; já nivelada, não passa de novo."""
    speech_like(tmp_path / "voz.wav")
    renamed, gain, report = mix_level.level_sources([tmp_path / "voz.wav"], tmp_path / "n")
    result, target = report["voz.wav"], renamed[str(tmp_path / "voz.wav")]
    assert gain > 3 and result["peak"] <= mix_level.VOICE_CEILING + 0.2 and 0 < result["limited"] < 0.1
    assert mix_level.audio_format(target) == (44100, 2) and Path(target).name == "voz_nivelada.wav"
    before, after = mix_level.decode(tmp_path / "voz.wav", 44100, 2), mix_level.decode(target, 44100, 2)
    assert np.abs(after[3 * 44100:5 * 44100] - before[3 * 44100:5 * 44100] * 10 ** (gain / 20)).max() < mix_level.SAME_SAMPLE
    assert mix_level.level_sources([Path(target)], tmp_path / "n")[:2] == ({}, 0.0)


def test_audio_gate_catches_damage():
    """Voz forçada para antes do volume desejado; amostra trocada, duração diferente e som estourado reprovam."""
    assert mix_level.safe_gain(np.full(1000, -3.0), 8) <= 1.5 and mix_level.safe_gain(np.full(1000, -20.0), 8) == 8
    assert mix_level.safe_gain(np.full(1000, -3.0), -2) == -2
    curve = mix_level.reduction_curve(np.where(np.arange(1000) == 500, -1.0, -30.0), 6)
    assert curve[500] >= 6.5 - 1e-9 and curve[:480].max() == 0 and np.abs(np.diff(curve)).max() < 1.2
    voice = np.full((100, 2), 0.1, "f4")
    assert mix_level.voice_problems(voice, voice, 0, np.zeros(100)) == []
    assert len(mix_level.voice_problems(voice, voice * 1.001, 0, np.zeros(100))) == 1
    assert "duração" in mix_level.voice_problems(voice, voice[1:], 0, np.zeros(100))[0]
    assert "estourado" in mix_level.voice_problems(voice, voice * 11, 0, np.ones(100))[0]


@needs_ffmpeg
def test_whole_mix_is_leveled(tmp_path):
    """Música sobe junto com a voz, som de peça de vídeo vira trilha e a soma é conferida."""
    speech_like(tmp_path / "voz.wav")
    speech_like(tmp_path / "fim.wav", 0.2, 2)
    mix_level.encode(np.full((44100 * 12, 2), 0.01, "f4"), 44100, tmp_path / "musica.wav")
    clip = lambda name, start, length, volume=1.0: draft_reader.Clip(str(tmp_path / name), start * MICRO, length * MICRO, 0, volume=volume)
    ending = draft_reader.Track("final", "video", [clip("fim.wav", 10, 2)])
    tracks = [ending, draft_reader.Track("narration", "audio", [clip("voz.wav", 0, 10)]), draft_reader.Track("music 1", "audio", [clip("musica.wav", 0, 12, 0.5)])]
    timeline = draft_reader.Timeline(1920, 1080, 30, 12 * MICRO, tracks, [], {})
    report = mix_level.level_timeline(timeline, tmp_path / "n")
    assert timeline.tracks[2].clips[0].volume == pytest.approx(0.5 * 10 ** (report["voz.wav"]["gain"] / 20))
    assert ending.clips[0].volume == 0 and timeline.tracks[3].name == "som das peças" and "fim_som.wav" in report
    assert report["mistura"]["peak"] <= mix_level.MIX_CEILING and "mistura" in mix_level.describe(report)
    timeline.tracks[2].clips[0].volume = 90
    with pytest.raises(mix_level.AudioLevelError):
        mix_level.check_mix(timeline, tmp_path / "x.wav")


@needs_ffmpeg
def test_draft_audio_is_leveled(tmp_path):
    """No CapCut a voz é trocada pela nivelada e os outros sons sobem na mesma medida."""
    speech_like(tmp_path / "voice_narration.wav")
    draft = {"materials": {"audios": [{"id": "n", "path": "##p##/media/voice_narration.wav"}, {"id": "p", "path": "m/sfx_pop.wav"}]},
             "tracks": [{"type": "audio", "segments": [{"material_id": "n", "volume": 1.0}, {"material_id": "p", "volume": 0.1}]}, {"type": "video", "segments": [{"material_id": "v", "volume": 0.0}]}]}
    mix_level.level_draft(draft, {"voz": tmp_path / "voice_narration.wav"}, tmp_path)
    voice, effect = draft["tracks"][0]["segments"]
    assert draft["materials"]["audios"][0]["path"] == "##p##/media/voice_narration_nivelada.wav"
    assert voice["volume"] == 1 and effect["volume"] == pytest.approx(0.1 * draft["ganho_audio"]) and draft["ganho_audio"] > 1.3


# ---------- mídia padronizada ----------
@needs_ffmpeg
def test_media_goes_to_the_project_rate(tmp_path):
    """30 vira 60 repetindo quadros, animação sem recodificar, 25 vira 30, som vira WAV estéreo; pronto não é refeito."""
    make = lambda name, rate, *codec: subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=64x64:r={rate}:d=1", *codec, str(tmp_path / name)], check=True)
    make("tela.mp4", 30, "-pix_fmt", "yuv420p")
    make("banco.mp4", 25, "-pix_fmt", "yuv420p")
    make("anim.mov", 30, "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le")
    speech_like(tmp_path / "voz.wav", seconds=1)
    (tmp_path / "foto.png").write_bytes(b"x")
    names = ["tela.mp4", "banco.mp4", "anim.mov", "voz.wav", "foto.png"]

    def standardized(fps):
        """Padroniza as cinco mídias.

        Args:
            fps (int): Quadros por segundo.

        Returns:
            list: Caminho novo de cada uma.
        """
        clips = [draft_reader.Clip(str(tmp_path / name), 0, MICRO, 0) for name in names]
        assert standard_media.standardize(draft_reader.Timeline(64, 64, fps, MICRO, [draft_reader.Track("t", "video", clips)], [], {}), tmp_path / f"{fps}fps", fps) == 5
        return [Path(clip.path) for clip in clips]

    for fps in (30, 60):
        made = standardized(fps)
        assert [path.name for path in made] == [f"tela_{fps}.mp4", f"banco_{fps}.mp4", f"anim_{fps}.mov", f"voz_{fps}.wav", f"foto_{fps}.png"]
        for path in made[:3]:
            info = standard_media.describe(path)
            assert info["rate"] == info["average"] == info["frames"] == fps
        assert mix_level.audio_format(made[3]) == (48000, 2) and mix_level.measure(made[3])[0] == pytest.approx(mix_level.measure(tmp_path / "voz.wav")[0], abs=0.15)
    digest = lambda path: subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "framemd5", "-"], capture_output=True, text=True, check=True).stdout.split("\n")
    hashes = lambda path: [line.split()[-1] for line in digest(path) if line and not line.startswith("#")]
    assert hashes(made[2]) == [value for value in hashes(tmp_path / "anim.mov") for _ in range(2)]
    stamp = made[0].stat().st_mtime_ns
    assert standardized(60)[0].stat().st_mtime_ns == stamp
