"""Motor webdoc: linha do tempo, âncoras, propaganda, gates, receita e montagem do rascunho."""

import json
import os
import shutil
import types

import anchors
import channel_config
import numpy as np
import overlay_check as overlay
import page_camera
import project
import promo
import pytest
import timeline
from helpers import ENGINE, ROOT, load, make_tone, make_video, needs_ffmpeg, needs_tesseract, read_json, run_script, transcription, write_json
from PIL import Image, ImageDraw, ImageFont

build = load("template/webdoc_engine/build.py")
make_spec = load("template/webdoc_engine/make_spec.py")
sfx_mix = load("template/webdoc_engine/sfx_mix.py")
postprocess = load("template/webdoc_engine/postprocess_draft.py")
sync_images = load("template/webdoc_engine/sync_images.py")
transcribe = load("template/webdoc_engine/transcribe.py")
quality = load("template/webdoc_engine/gate_broll_quality.py")
burned = load("template/webdoc_engine/gate_burned_text.py")
static = load("template/webdoc_engine/gate_static_clips.py")
edges = load("template/webdoc_engine/gate_edge_strips.py")
resolution = load("template/webdoc_engine/gate_real_resolution.py")
brands = load("template/webdoc_engine/brand_names.py")
stock_use = load("template/webdoc_engine/gate_stock_use.py")
origins = load("template/webdoc_engine/origins.py")
credits = load("template/webdoc_engine/gate_credits.py")
subject = load("template/webdoc_engine/gate_subject.py")
draft_gate = load("template/webdoc_engine/gate_draft.py")
style = load("template/webdoc_engine/style.py")
sheets = load("template/webdoc_engine/broll_sheets.py")

MICRO = 1_000_000


# ---------- projeto ----------
def test_config_is_validated(tmp_path):
    """Sem arquivo ou sem os campos obrigatórios, o erro diz o que falta."""
    with pytest.raises(project.ProjectError, match="falta projeto.json"):
        project.load_config(tmp_path)
    write_json(tmp_path / "projeto.json", {"nome": "V"})
    with pytest.raises(project.ProjectError, match="slug"):
        project.load_config(tmp_path)
    write_json(tmp_path / "projeto.json", {"nome": "V", "slug": "v"})
    assert project.load_config(tmp_path)["slug"] == "v"


def test_find_source_by_video_id(tmp_path):
    """Casa pelo começo do nome e ignora o que não é vídeo."""
    (tmp_path / "abc - titulo.txt").touch()
    (tmp_path / "abc - titulo.mp4").touch()
    assert project.find_source("abc", tmp_path).suffix == ".mp4"
    with pytest.raises(project.ProjectError):
        project.find_source("zzz", tmp_path)


def test_drafts_dir(monkeypatch, tmp_path):
    """A variável manda; no Linux, sem ela, o erro sugere o Kdenlive."""
    monkeypatch.setenv("CAPCUT_DRAFTS_DIR", str(tmp_path))
    assert project.capcut_drafts_dir() == tmp_path
    monkeypatch.delenv("CAPCUT_DRAFTS_DIR")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(project.platform, "system", lambda: "Darwin")
    assert "CapCut" in str(project.capcut_drafts_dir())
    monkeypatch.setattr(project.platform, "system", lambda: "Linux")
    with pytest.raises(project.ProjectError, match="Kdenlive"):
        project.capcut_drafts_dir()


def test_json_and_cli(tmp_path, capsys):
    """Gravação sem sobra de arquivo provisório; erro de projeto vira mensagem e código 1."""
    project.write_json(tmp_path / "a.json", {"é": 1})
    assert project.read_json(tmp_path / "a.json") == {"é": 1}
    assert os.listdir(tmp_path) == ["a.json"]
    assert project.read_json(tmp_path / "b.json", 7) == 7

    def broken():
        """Falha como um script mal configurado."""
        raise project.ProjectError("falta X")

    with pytest.raises(SystemExit) as stopped:
        project.run_cli(broken)
    assert stopped.value.code == 1 and "falta X" in capsys.readouterr().out
    assert project.promo_files(None) == {}
    assert project.skill_root(ENGINE) == ROOT


# ---------- âncoras ----------
def test_anchor_search_never_goes_back():
    """Frase repetida casa com a ocorrência seguinte; acento e pontuação não importam."""
    words = transcription("Olá, mundo! Olá mundo — de novo")["segments"][0]["words"]
    times, missing = anchors.resolve_times([("a", "ola mundo"), ("b", "Olá mundo"), ("c", "não existe")], words)
    assert times == {"a": 0.0, "b": 0.8}
    assert missing == [("c", "não existe")]
    assert anchors.find_phrase(["a"], "—") is None


def test_parse_time():
    """Nome, nome com ajuste e número."""
    times = {"a_x": 10.0}
    assert anchors.parse_time("a_x-.5", times) == 9.5
    assert anchors.parse_time("a_x+1", times) == 11
    assert anchors.parse_time(3, times) == 3
    with pytest.raises(project.ProjectError):
        anchors.parse_time("b", times)


def test_load_anchors(tmp_path):
    """Comentário e linha vazia são ignorados."""
    (tmp_path / "a.txt").write_text("# nota\n\na=uma frase = estranha\n", encoding="utf8")
    assert anchors.load_anchors(tmp_path / "a.txt") == [("a", "uma frase = estranha")]


# ---------- propaganda ----------
def test_promo_cut_with_long_silence():
    """Silêncio longo: 0,7 s depois da última palavra e 0,28 s antes da próxima."""
    words = transcription("fim da frase")["segments"][0]["words"] + transcription("volta aqui", start=5)["segments"][0]["words"]
    cut = promo.compute_cut(words, "da frase", duration=30)
    assert (cut.stop, cut.resume) == (1.8, 4.72)
    assert promo.cut_problems(cut) == []
    assert cut.to_final(1.0) == 1.0
    assert cut.to_final(4.72) == pytest.approx(31.8)


def test_promo_cut_with_short_silence_does_not_touch_words():
    """Silêncio curto: o corte fica no meio, sem comer nenhuma das palavras."""
    words = transcription("um dois tres quatro", gap=0.1)["segments"][0]["words"]
    cut = promo.compute_cut(words, "dois")
    assert cut.last_word_end <= cut.stop <= cut.resume <= cut.next_word_start


def test_promo_errors_and_gate():
    """Frase inexistente e propaganda no fim são erros; sobra de silêncio é apontada."""
    words = transcription("um dois")["segments"][0]["words"]
    for phrase in ("dez", "dois"):
        with pytest.raises(project.ProjectError):
            promo.compute_cut(words, phrase)
    assert len(promo.cut_problems(promo.PromoCut(10, 20, 5, 25))) == 2
    assert promo.cut_problems(promo.NO_PROMO) == [] and promo.NO_PROMO.shift == 0


# ---------- linha do tempo ----------
def test_blocks_fill_the_whole_video():
    """Animação, prints e vãos cobrem o vídeo inteiro, sem sobreposição."""
    pages = [{"k": "P", "s": 20, "e": 25}]
    animation = timeline.animation_blocks([(2, 5), (6, 10), (18, 30)], pages, 60, 2.5)
    assert [(block["k"], block["s"], block["e"]) for block in animation] == [("A", 2, 10), ("A", 18, 20), ("P", 20, 25), ("A", 25, 30)]
    gaps = timeline.gaps_between(animation, 60)
    assert gaps == [[0, 2], [10, 18], [30, 60]]
    footage = timeline.footage_blocks(timeline.split_gaps(gaps, [40, 11], 2.5), 2.5, 12)
    assert footage[0]["k"] == "G"
    clips = [block for block in footage if block["k"] == "F"]
    assert max(block["e"] - block["s"] for block in clips) <= 12.01
    assert 40 in [block["s"] for block in clips] and 11 not in [block["s"] for block in clips]
    covered = sorted(animation + footage, key=lambda block: block["s"])
    assert all(before["e"] == pytest.approx(after["s"], abs=0.02) for before, after in zip(covered, covered[1:]))
    assert timeline.overlaps(covered) == []
    assert len(timeline.overlaps([{"k": "F", "s": 0, "e": 5}, {"k": "A", "s": 4, "e": 6}])) == 1


def test_allocator_never_repeats_nor_uses_forbidden():
    """Nenhum trecho repetido, nenhum proibido; sem espaço, erro."""
    allocator = timeline.FootageAllocator({"A": 60}, {"A": [(10, 20)]})
    taken = [(start, start + 8) for start in (allocator.take("A", 5, 8) for _ in range(4))]
    spans = sorted(taken + [(10, 20)])
    assert all(before[1] <= after[0] for before, after in zip(spans, spans[1:]))
    with pytest.raises(timeline.NoFreeFootage):
        for _ in range(5):
            allocator.take("A", 0, 8)


def test_allocate_clips_rules():
    """Velocidade por fonte, reserva quando acaba e escolha fixa do usuário."""
    rules = timeline.FootageRules({"A": "a", "B": "b"}, [(0, "A", 0), (20, "B", 5)], people={"B"}, fallback=["B"], fixed=[(40, "A", 3.5, 1.0)])
    blocks = [{"k": "F", "s": 0, "e": 10}, {"k": "F", "s": 10, "e": 20}, {"k": "F", "s": 20, "e": 24}, {"k": "F", "s": 40, "e": 42}]
    clips, warnings = timeline.allocate_clips(blocks, rules, timeline.FootageAllocator({"A": 25, "B": 300}, {}))
    assert [clip["src"] for clip in clips] == ["A", "B", "B", "A"]
    assert [clip["speed"] for clip in clips][2:] == [1.5, 1.0]
    assert clips[0]["out"] - clips[0]["in"] == 20
    assert clips[3]["in"] == 3.5 and clips[3]["fixo"] == 1
    assert "sem trecho livre" in warnings[0]


def test_plan_problems_show_up_before_rendering(monkeypatch):
    """Animação sobre o corte da propaganda e transição sem troca de cena reprovam já no plano."""
    import build

    plan = {"blocks": [{"k": "A", "s": 0, "e": 13}, {"k": "F", "s": 13, "e": 20}], "windows": [{"k": "A", "s": 0, "e": 13}]}
    monkeypatch.setattr(build.promo, "project_cut", lambda: promo.PromoCut(10, 12, 9.5, 12.2, 30))
    monkeypatch.setattr(build.anchors, "resolve_times", lambda *_: ({"a_x": 13.0, "a_y": 6.0}, []))
    monkeypatch.setattr(build.anchors, "load_anchors", dict)
    monkeypatch.setattr(build.anchors, "load_words", list)
    monkeypatch.setattr(build.config, "TRANSITIONS", [("a_x", "item"), ("a_y", "item")], raising=False)
    problems = build.check_before_rendering(plan)
    assert len(problems) == 2 and "propaganda" in problems[0] and "a_y" in problems[1] and "a_x" not in problems[1]
    monkeypatch.setattr(build.config, "TRANSITIONS", [], raising=False)
    monkeypatch.setattr(build.promo, "project_cut", lambda: promo.NO_PROMO)
    assert build.check_before_rendering(plan) == []


def test_windows_and_promo_cut():
    """Janela longa é dividida; clipe que atravessa o corte recomeça sem voltar no tempo da fonte."""
    windows = timeline.overlay_windows([{"k": "A", "s": 0, "e": 2 * timeline.MAX_WINDOW + 1}, {"k": "F", "s": 100, "e": 110}])
    assert len(windows) == 3 and windows[-1]["e"] == 2 * timeline.MAX_WINDOW + 1
    cut = promo.PromoCut(10, 12, 9.5, 12.2, 30)
    clip = {"t": 8, "dur": 8, "in": 0, "out": 16, "speed": 2}
    before, after = timeline.cut_clip(clip, cut)
    assert before == {"t": 8, "dur": 2, "in": 0, "out": 4, "speed": 2} and after == {"t": 12, "dur": 4, "in": 8, "out": 16, "speed": 2}
    assert timeline.cut_clip({**clip, "t": 10.2, "dur": 1}, cut) == []
    assert timeline.cut_clip({**clip, "t": 0}, cut)[0]["t"] == 0
    assert [piece["t"] for piece in timeline.cut_clip({**clip, "dur": 3.5, "out": 7}, cut)] == [8]
    assert timeline.crosses_cut({"s": 9, "e": 13}, cut) and not timeline.crosses_cut({"s": 12, "e": 13}, cut)
    assert not timeline.crosses_cut({"s": 9, "e": 13}, promo.NO_PROMO)


# ---------- receita ----------
def test_spec_clips_and_parts(tmp_path):
    """Fim da fonte, janela não renderizada e janela partida pela propaganda bloqueiam."""
    clips = [{"t": 0, "dur": 5, "src": "A", "in": 0, "out": 10, "speed": 2}]
    ready, errors = make_spec.spec_clips(clips, promo.NO_PROMO, {"A": "a.mp4"}, {"A": 60})
    assert ready[0]["t_start"] == 0 and not errors
    assert make_spec.spec_clips(clips, promo.NO_PROMO, {"A": "a.mp4"}, {"A": 10.2})[1]
    assert not make_spec.spec_clips([{**clips[0], "fixo": 1}], promo.NO_PROMO, {"A": "a.mp4"}, {"A": 10.2})[1]
    (tmp_path / "w000.mov").touch()
    windows = [{"k": "A", "s": 0, "e": 5}, {"k": "A", "s": 8, "e": 14}]
    parts, errors = make_spec.overlay_parts(windows, promo.PromoCut(10, 12, 9, 13), tmp_path)
    assert parts[0]["duration"] == 5 and len(errors) == 2


def test_empty_background_blocks_the_draft():
    """Trecho sem clipe nem janela é apontado; o silêncio trocado pela propaganda não conta."""
    clips = [{"t_start": 0, "in": 0, "out": 20, "speed": 2}]
    parts = [{"start": 12, "duration": 8}]
    cut = promo.PromoCut(10, 12, 9, 13, 30)
    assert make_spec.empty_stretches(clips, parts, cut, 20, 1) == []
    assert len(make_spec.empty_stretches(clips, parts, promo.NO_PROMO, 20, 1)) == 1
    assert len(make_spec.empty_stretches(clips, parts, cut, 25, 1)) == 1 and not make_spec.empty_stretches(clips, parts, cut, 25, 6)


def page_print(left, right):
    """Print de página com um bloco de texto e uma barra de ponta a ponta no topo.

    Args:
        left (int): Começo do texto, em pixels.
        right (int): Fim do texto, em pixels.

    Returns:
        PIL.Image.Image: O print.
    """
    image = Image.new("RGB", (1920, 1080), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1920, 60), fill=(40, 50, 70))
    for line in range(200, 900, 40):
        draw.rectangle((left, line, right, line + 18), fill="black")
    return image


def test_page_camera_never_cuts_text():
    """A aproximação mantém na tela o bloco inteiro de texto e todas as linhas do marca-texto."""
    marks = [[994, 496, 314, 23], [193, 528, 60, 23]]
    view = page_camera.camera(page_print(190, 1350), marks)
    assert view["z"] > 1
    for x in (190, 1350):
        assert 0 <= x * 2 / 3 * view["z"] + view["x"] <= 1280
    for _, y, _, height in marks:
        assert 0 <= y * 2 / 3 * view["z"] + view["y"] and (y + height) * 2 / 3 * view["z"] + view["y"] <= 720
    # O fundo nunca aparece em volta da página
    assert 1280 * (1 - view["z"]) - 0.1 <= view["x"] <= 0 and 720 * (1 - view["z"]) - 0.1 <= view["y"] <= 0


def test_page_camera_stays_still_on_a_full_page():
    """Texto de ponta a ponta, marca fora da tela ou página vazia: sem aproximação."""
    still = {"z": 1, "x": 0, "y": 0}
    assert page_camera.camera(page_print(20, 1900), [[100, 400, 200, 20]]) == still
    assert page_camera.camera(page_print(400, 1500), [[500, -300, 200, 20]]) == still


def test_stock_clips_do_not_repeat():
    """Repetição só em vídeo longo, do começo para o fim, uma vez."""
    def clips(*times):
        """Clipes da mesma fonte.

        Args:
            times (float): Instantes.

        Returns:
            list: Os clipes.
        """
        return [{"t": moment, "dur": 4, "src": "A"} for moment in times]

    assert not stock_use.repeated(clips(30, 700), 720)
    assert len(stock_use.repeated(clips(30, 400), 720)) == 1
    assert len(stock_use.repeated(clips(30, 500), 550)) == 1
    assert len(stock_use.repeated(clips(30, 650, 700), 720)) == 1


def test_stock_clips_in_sequence():
    """Três seguidos reprovam; duplas, só além da cota."""
    row = [{"t": moment, "dur": 4, "src": "A"} for moment in (0, 4, 8)]
    assert len(stock_use.in_sequence(row)) == 1 and not stock_use.in_sequence(row[:2])
    pairs = [{"t": start + step, "dur": 4, "src": "A"} for start in (0, 50, 100) for step in (0, 4)]
    assert [clip["t"] for clip, _ in stock_use.in_sequence(pairs)] == [104]


def test_stock_clips_need_a_reason():
    """Clipe sem motivo reprova e mostra a fala do trecho; motivo vazio não vale."""
    clips, words = [{"t": 10, "dur": 4, "src": "A"}, {"t": 30, "dur": 4, "src": "B"}], [{"w": "agiliza", "s": 31, "e": 32}, {"w": "fora", "s": 40, "e": 41}]
    problems = stock_use.without_reason(clips, [(10.4, "fala de cansaço"), (30, " ")], words)
    assert [clip["src"] for clip, _ in problems] == ["B"] and "«agiliza»" in problems[0][1]


def test_speed_follows_what_is_on_screen():
    """Banco e gente mais devagar; a velocidade escrita na dica manda."""
    rules = timeline.FootageRules({"T": "abcdefghijk", "B": "banco_de_luzes", "P": "lmnopqrstuv"}, [(0, "T", 5), (10, "B", 0), (20, "P", 0), (30, "T", 50, 1.2)], people={"P"})
    blocks = [{"k": "F", "s": start, "e": start + 4} for start in (0, 10, 20, 30)]
    clips, _ = timeline.allocate_clips(blocks, rules, timeline.FootageAllocator(dict.fromkeys("TBP", 100), {}))
    assert [clip["speed"] for clip in clips] == [2.0, 1.5, 1.5, 1.2]
    assert clips[3]["out"] - clips[3]["in"] == pytest.approx(4.8)


def test_quality_gate():
    """Só 1080p passa; abaixo, só com exceção declarada; acima, tem de converter."""
    assert quality.classify_height(1080)[0] == "ok"
    assert quality.classify_height(720)[0] == "bad" and quality.classify_height(720, "só existe assim")[0] == "exception"
    assert quality.classify_height(2160, "x")[0] == "bad"
    heights = {"a": 1080, "b": 720, "c": 480}
    failed, accepted = quality.check({"A": "a", "B": "b", "C": "c"}, {"A", "B", "C"}, {"b": "raro"}, heights.get)
    assert [item[0] for item in failed] == ["C"] and [item[0] for item in accepted] == ["B"]


# ---------- efeitos ----------
def test_sfx_events_respect_the_cut():
    """Efeito dentro do silêncio removido some; depois do corte, anda junto com a voz."""
    cut = promo.PromoCut(10, 12, 9.5, 12.2, 30)
    assert sfx_mix.placed_events([(5, "pop"), (11, "tick"), (12, "hit")], cut) == [(5, "pop"), (40, "hit")]
    graph = sfx_mix.filter_graph([(1.5, "pop")], 10, promo_start=2)
    assert "adelay=1500|1500" in graph and "[1:a]" in graph and "amix=inputs=2" in graph


# ---------- transcrição ----------
def test_transcription_helpers(tmp_path):
    """Pedaços, assinatura e maiores silêncios."""
    volumes = [100] * 700
    volumes[249:253] = [0] * 4
    chunks = transcribe.plan_chunks(volumes, 70)
    assert chunks[0][0] == 0 and 24.9 <= chunks[0][1] <= 25.3 and chunks[-1][1] == 70
    assert all(end - start <= transcribe.MAX_CHUNK for start, end in chunks) and all(before[1] == after[0] for before, after in zip(chunks, chunks[1:]))
    assert transcribe.plan_chunks([1] * 100, 10) == [(0, 10)]
    (tmp_path / "a.wav").write_bytes(b"1")
    assert transcribe.audio_signature(tmp_path / "a.wav", "small") != transcribe.audio_signature(tmp_path / "a.wav", "medium")
    words = [{"s": 0, "e": 1}, {"s": 3, "e": 4}, {"s": 4.5, "e": 5}]
    assert transcribe.longest_silences(words, 1) == [(2, 1, 3)]


@needs_ffmpeg
def test_new_audio_discards_old_chunks(tmp_path, monkeypatch):
    """Trocou o áudio, os pedaços antigos saem do caminho; mesmo áudio, ficam."""
    monkeypatch.setattr(transcribe, "CHUNKS_DIR", tmp_path / "chunks")
    monkeypatch.setattr(transcribe, "NARRATION", tmp_path / "pronto.wav")
    monkeypatch.setattr(transcribe, "MONO_AUDIO", tmp_path / "a16.wav")
    make_tone(tmp_path / "pronto.wav", 1)
    assert transcribe.prepare("small") == pytest.approx(1, abs=0.05)
    (tmp_path / "chunks/c00.json").write_text("{}")
    transcribe.prepare("small")
    assert (tmp_path / "chunks/c00.json").exists()
    make_tone(tmp_path / "pronto.wav", 2)
    transcribe.prepare("small")
    assert not (tmp_path / "chunks/c00.json").exists()


# ---------- imagens ----------
def test_measure_detects_what_a_circle_would_cut():
    """Círculo cabe (raio até 1); quadrado cheio passa de 1; vazio é 0."""
    circle = Image.new("RGBA", (600, 600))
    ImageDraw.Draw(circle).ellipse((0, 0, 599, 599), fill="red")
    assert sync_images.measure(circle)[0] <= 1.02
    assert sync_images.measure(Image.new("RGBA", (600, 600), "red"))[0] > 1.35
    assert sync_images.measure(Image.new("RGBA", (600, 600)))[0] == 0
    assert sync_images.measure(Image.new("RGBA", (300, 700), "red"))[2] == 700


def test_quoted_names_and_copy(tmp_path):
    """Só copia o que a cena cita e ainda não está no projeto."""
    assert sync_images.quoted_names("ph('debian'); t(\"microsoft/windows/10\", 'Texto')") == ["debian", "microsoft/windows/10"]
    public, target = tmp_path / "public", tmp_path / "logos"
    public.mkdir()
    target.mkdir()
    Image.new("RGB", (10, 10)).save(public / "foto.jpg")
    known = {"debian": {"path": "foto.jpg"}, "meu": {"path": "foto.jpg"}}
    (target / "meu.png").touch()
    catalog = types.SimpleNamespace(PUBLIC_DIR=public, load_catalog=dict, resolve=lambda _, name, year=None: known.get(name))
    assert sync_images.copy_used_images("'debian' 'meu' 'x'", catalog, target) == ["debian"]
    assert Image.open(target / "debian.png").format == "PNG"
    (target / "meu.png").unlink()
    (target / "v.svg").touch()
    assert set(sync_images.measure_folder(target)) == {"debian", "v"}


# ---------- texto queimado ----------
def word(text, x, y, width, height, confidence=90):
    """Palavra como o OCR devolve.

    Args:
        text (str): Texto.
        x (float): Posição horizontal.
        y (float): Posição vertical.
        width (float): Largura.
        height (float): Altura.
        confidence (float): Confiança, de 0 a 100.

    Returns:
        tuple: A palavra.
    """
    return (text, x, y, width, height, confidence)


def test_burned_text_word_rules():
    """Texto grande, palavra de canal e legenda centralizada reprovam; interface e ruído de OCR passam."""
    assert burned.word_findings([word("GRANDE", 100, 100, 300, 60)])
    assert not burned.word_findings([word("EAS", 100, 100, 120, 60, 76)])
    assert burned.word_findings([word("Subscribe", 10, 10, 90, 16)])
    assert not burned.word_findings([word("terminal", 10, 10, 60, 12)])
    line = [word("isto", 520, 600, 80, 30), word("aqui", 610, 600, 80, 30), word("fala", 700, 600, 80, 30)]
    assert burned.caption_findings(line)
    assert not burned.caption_findings([(text, x - 480, y, w, h, c) for text, x, y, w, h, c in line])
    assert not burned.caption_findings([(text, x, y - 500, w, h, c) for text, x, y, w, h, c in line])


def test_group_lines():
    """Mesma altura e perto: uma linha; longe: duas."""
    lines = burned.group_lines([word("b", 60, 10, 40, 20), word("a", 10, 11, 40, 20), word("c", 600, 10, 40, 20), word("d", 10, 200, 40, 20)])
    assert ["".join(item[0] for item in line) for line in lines] == ["ab", "c", "d"]


@needs_tesseract
def test_burned_text_on_real_frames():
    """Ponta a ponta com um quadro desenhado: legenda amarela sobre fundo escuro reprova; o fundo sozinho passa."""
    canvas = Image.new("RGB", (burned.WIDTH, burned.HEIGHT), (30, 60, 40))
    clean = np.asarray(canvas)[:, :, ::-1].copy()
    ImageDraw.Draw(canvas).text((640, 620), "isto foi queimado no video", fill=(255, 230, 0), anchor="mm", font=ImageFont.load_default(44))
    captioned = np.asarray(canvas)[:, :, ::-1].copy()
    assert burned.analyze_frame(captioned)
    assert not burned.analyze_frame(clean)
    assert burned.same_frame(clean, clean) and not burned.same_frame(clean, captioned)


# ---------- plano ----------
def test_page_blocks(monkeypatch, tmp_path):
    """Print vira bloco com as marcas no tempo da fala e a aproximação calculada pelo marca-texto."""
    monkeypatch.setattr(build.config, "PAGES", [("a_x", 5, "pagina", [(0, "a_x+1")])])
    monkeypatch.setattr(build.project, "ANIMATION_DIR", tmp_path)
    (tmp_path / "pages").mkdir()
    page_print(190, 1350).save(tmp_path / "pages" / "pagina.png")
    page = {"url": "x", "marks": [{"text": "y", "rects": [[994, 496, 314, 23]]}]}
    write_json(tmp_path / "pages" / "pagina.json", page)
    (block,), pages = build.page_blocks({"a_x": 10.0})
    assert (block["s"], block["e"], block["marks"]) == (10.0, 15.0, [{"i": 0, "t": 11.0}]) and block["cam"]["z"] > 1
    assert pages == {"pagina": page}


def test_footage_rules_sort_hints(monkeypatch):
    """As dicas ficam em ordem de tempo."""
    monkeypatch.setattr(build.config, "HINTS", [("b", "B", 3), ("a", "A", 1)])
    assert [hint[1] for hint in build.footage_rules({"a": 1, "b": 2}).hints] == ["A", "B"]


def test_sheet_times_and_layout():
    """Instantes no meio de cada fatia; a folha tem as linhas necessárias."""
    assert sheets.spread_times(10, 2) == [2.5, 7.5]
    cells = [("a", Image.new("RGB", (20, 10)))] * 3
    assert sheets.compose(cells, 2, (20, 10)).size == (40, 2 * (10 + sheets.LABEL_HEIGHT))


# ---------- rascunho ----------
def small_draft():
    """Rascunho mínimo com as trilhas que o pós-processamento espera.

    Returns:
        dict: O rascunho.
    """
    def segment(identifier, material, start, duration):
        """Segmento simples.

        Args:
            identifier (str): Identificador.
            material (str): Identificador do material.
            start (float): Início, em segundos.
            duration (float): Duração, em segundos.

        Returns:
            dict: O segmento.
        """
        span = {"start": start * MICRO, "duration": duration * MICRO}
        return {"id": identifier, "material_id": material, "extra_material_refs": ["speed"], "target_timerange": span, "source_timerange": {"start": 0, "duration": duration * MICRO}}

    def track(name, kind, *segments):
        """Trilha com nome.

        Args:
            name (str): Nome.
            kind (str): Tipo.
            *segments (Any): Segmentos.

        Returns:
            dict: A trilha.
        """
        return {"id": name, "name": name, "type": kind, "segments": list(segments)}

    return {
        "materials": {"videos": [{"id": "v", "path": "X/media/w000.mov"}, {"id": "a", "path": "X/media/avatar.mov"}], "audios": [{"id": "s", "path": "X/media/sfx.wav", "name": "sfx"}], "speeds": [{"id": "speed", "speed": 1}]},
        "tracks": [
            track("overlay", "video", segment("o1", "v", 0, 5), segment("o2", "v", 5, 5)), track("avatar", "video", segment("av", "a", 0, 10)),
            track("final", "video", segment("f", "v", 25, 7)), track("narration", "audio", segment("n", "s", 0, 25)), track("SFX", "audio", segment("x", "s", 0, 25)),
        ],
    }


@pytest.mark.parametrize("events,has_hits", [([(1, "pop"), (2, "hit"), (3, "zzz")], True), ([(1, "pop")], False)])
def test_postprocess_transform(events, has_hits):
    """Overlay separado, avatar contínuo, um segmento por efeito e legendas; sem "hit", não sobra trilha vazia."""
    captions = {"tracks": [{"id": "leg", "type": "text", "segments": []}], "materials": {"texts": [{"id": "t"}]}}
    draft = postprocess.transform(small_draft(), [{"k": "A"}, {"k": "P"}], events, {"pop": 100, "hit": 200}, captions)
    tracks = {track.get("name") or track["type"]: track for track in draft["tracks"]}
    assert len(tracks["animacao"]["segments"]) == len(tracks["prints"]["segments"]) == 1
    avatar = [segment["target_timerange"] for segment in tracks["avatar"]["segments"]]
    assert [(span["start"] // MICRO, span["duration"] // MICRO) for span in avatar] == [(0, 10), (10, 10), (20, 5)]
    assert len(tracks["SFX"]["segments"]) == 1 and ("SFX hits" in tracks) == has_hits
    assert all(track["segments"] for name, track in tracks.items() if name != "text")
    # Nenhum material auxiliar é dividido entre segmentos novos
    references = [reference for segment in tracks["avatar"]["segments"] for reference in segment["extra_material_refs"]]
    assert len(set(references)) == 3 and set(references) <= {item["id"] for item in draft["materials"]["speeds"]}


def test_postprocess_errors_and_captions():
    """Quantidade de janelas diferente do plano é erro; legendas andam com a propaganda."""
    with pytest.raises(project.ProjectError, match="janelas"):
        postprocess.transform(small_draft(), [{"k": "A"}], [], {}, {"tracks": [], "materials": {}})
    captions = {"tracks": [{"segments": [{"target_timerange": {"start": 1 * MICRO}}, {"target_timerange": {"start": 13 * MICRO}}]}]}
    moved = postprocess.shift_captions(captions, promo.PromoCut(10, 12, 9.5, 12.2, 30))
    assert [segment["target_timerange"]["start"] // MICRO for segment in moved["tracks"][0]["segments"]] == [1, 41]
    assert captions["tracks"][0]["segments"][1]["target_timerange"]["start"] == 13 * MICRO


def test_captions_only_when_asked(tmp_path, monkeypatch):
    """Vídeo sai sem legenda; ligando no config.json ela volta, e a feita à mão pelo usuário vale sempre."""
    monkeypatch.setattr(project, "ANIMATION_DIR", tmp_path)
    write_json(tmp_path / "transcription.json", {"segments": [{"words": [{"w": "oi", "s": 0, "e": 1}]}]})
    assert postprocess.load_captions()["tracks"] == []
    write_config(tmp_path, montagem__legendas__usar=True)
    assert len(postprocess.load_captions()["tracks"][0]["segments"]) == 1
    write_config(tmp_path, montagem__legendas__usar=False)
    write_json(tmp_path / "legendas_usuario.json", {"tracks": ["dele"], "materials": {}})
    assert postprocess.load_captions()["tracks"] == ["dele"]


def test_missing_media(tmp_path):
    """Aponta mídia do rascunho que não existe e ignora recursos do próprio aplicativo."""
    (tmp_path / "ok.wav").touch()
    paths = [f"{postprocess.PLACEHOLDER}/ok.wav", f"{postprocess.PLACEHOLDER}/falta.wav", "/Applications/CapCut.app/x"]
    for name in ("draft_info.json", "draft_content.json"):
        (tmp_path / name).write_text(",".join(f'"path":"{path}"' for path in paths))
    assert postprocess.missing_media(tmp_path) == [f"{tmp_path}/falta.wav"]


# ---------- shell ----------
def test_env_functions(tmp_path):
    """`digest_of` muda com o conteúdo; `first_existing` devolve o primeiro que existe."""
    import subprocess

    (tmp_path / "a").write_text("1")
    script = f'cd "{ENGINE}"; source ./env.sh >/dev/null 2>&1; digest_of "{tmp_path}/a"; echo; first_existing "{tmp_path}/nada" "{tmp_path}/a"'
    outputs = []
    for content in ("1", "2"):
        (tmp_path / "a").write_text(content)
        outputs.append(subprocess.run(["bash", "-c", script], capture_output=True, text=True).stdout.split())
    assert outputs[0][-1] == str(tmp_path / "a")
    assert outputs[0][0] != outputs[1][0]


@needs_ffmpeg
def test_new_project(tmp_path):
    """Cria a pasta com o motor completo e a configuração; não sobrescreve um projeto existente."""
    make_tone(tmp_path / "Video/pronto.wav", 1)
    run_script("template/webdoc_engine/new_project.sh", tmp_path / "Video", "Slug", SKILL_ROOT=ROOT)
    animation = tmp_path / "Video/animacao"
    assert read_json(animation / "projeto.json")["slug"] == "Slug"
    assert read_json(animation / "config.json") == read_json(ROOT / "config.json") and (animation / "engine/estilo.css").exists()
    assert (animation / "engine/scene_body.js").exists() and (animation / "assemble.sh").exists()
    assert not list(animation.rglob("__pycache__"))
    (animation / "blocks.py").write_text("# meu trabalho")
    run_script("template/webdoc_engine/new_project.sh", tmp_path / "Video", "Slug", check=False, SKILL_ROOT=ROOT)
    assert (animation / "blocks.py").read_text() == "# meu trabalho"


# Quadros da cena de teste, passo da câmera entre eles (pixels) e caixa do texto (x, y, largura, altura)
SHOT_FRAMES, CAMERA_STEP, TEXT_BOX = 9, 5, (420, 300, 300, 46)


def filmed_shot(moving, attached, seen=range(SHOT_FRAMES)):
    """Plano sintético em cinza, com um texto que anda com a cena ou fica parado na tela.

    Args:
        moving (bool): True se a câmera anda.
        attached (bool): True se o texto faz parte da cena.
        seen (Iterable[int]): Quadros em que o texto aparece.

    Returns:
        list: Quadros em cinza.
    """
    noise = np.random.default_rng(4).integers(60, 200, (60, 133), np.uint8)
    scene = Image.fromarray(noise).resize((1600, 720), Image.BICUBIC)
    font = ImageFont.load_default(40)
    frames = []
    center = SHOT_FRAMES // 2
    for index in range(SHOT_FRAMES):
        shift = 100 + (index - center) * CAMERA_STEP if moving else 100
        frame = scene.crop((shift, 0, shift + 1280, 720))
        if index in seen:
            left = TEXT_BOX[0] - (shift - 100 if attached else 0)
            draw = ImageDraw.Draw(frame)
            draw.rectangle((left, TEXT_BOX[1], left + TEXT_BOX[2], TEXT_BOX[1] + TEXT_BOX[3]), fill=20)
            draw.text((left + 8, TEXT_BOX[1]), "PORTA 8080 WAN", fill=240, font=font)
        frames.append(np.asarray(frame))
    return frames


def test_text_of_the_scene_follows_the_camera():
    """Etiqueta anda com a cena; crédito colado na edição fica parado."""
    center = SHOT_FRAMES // 2
    assert overlay.judge(filmed_shot(True, True), center, TEXT_BOX) == overlay.SCENE
    assert overlay.judge(filmed_shot(True, False), center, TEXT_BOX) == overlay.OVERLAY
    assert overlay.judge(filmed_shot(False, True), center, TEXT_BOX) == overlay.UNKNOWN
    assert overlay.camera_moves(filmed_shot(True, True), center) and not overlay.camera_moves(filmed_shot(False, True), center)


def test_caption_over_a_still_shot_is_not_steady():
    """Com a câmera parada, a etiqueta está em todos os quadros; a legenda entra e sai."""
    center = SHOT_FRAMES // 2
    assert overlay.is_steady(filmed_shot(False, True), center, TEXT_BOX)
    assert not overlay.is_steady(filmed_shot(False, False, seen=range(3, 6)), center, TEXT_BOX)


def test_rejection_rules():
    """Reprova o que se repete na mesma linha; passa leitura solta, o que anda com a cena e o que já estava ali."""
    caption = [(1.0, "LEGENDA a", (400, 600, 300, 40), overlay.UNKNOWN), (2.0, "LEGENDA b", (380, 604, 340, 40), overlay.UNKNOWN)]
    assert len(overlay.rejected(caption)) == 2
    assert not overlay.rejected(caption[:1])
    assert not overlay.rejected(caption + [(3.0, "LEGENDA c", (100, 90, 80, 40), overlay.SCENE)])
    credit = [(moment, "SOBREPOSTO canal", (1000, 660, 160, 20), overlay.OVERLAY) for moment in (1.0, 2.0)]
    assert len(overlay.rejected(credit)) == 2
    assert not overlay.rejected([(moment, "SOBREPOSTO x", (10, 10, 60, 14), overlay.UNKNOWN) for moment in (1.0, 2.0)])
    label = [(0.5, "GRANDE wan", (200, 200, 90, 50), overlay.STEADY), (1.0, "GRANDE wan", (200, 200, 90, 50), overlay.UNKNOWN), (1.5, "GRANDE wan", (200, 200, 90, 50), overlay.UNKNOWN)]
    assert not overlay.rejected(label)


def test_screen_is_told_from_footage():
    """Página ou terminal tem poucas cores; filmagem, muitas."""
    screen = np.full((720, 1280, 3), 245, np.uint8)
    screen[100:140, 200:700] = 30
    footage = np.random.default_rng(1).integers(0, 255, (720, 1280, 3), np.uint8)
    assert overlay.is_screen(screen) and not overlay.is_screen(footage)


@needs_ffmpeg
def test_burned_gate_reads_or_fails(tmp_path):
    """Vídeo ilegível bloqueia: falha de leitura nunca vira aprovação."""
    video = make_video(tmp_path / "v.mp4", seconds=2)
    assert len(list(burned.read_frames(video, 0, 2, 2))) == 4
    with pytest.raises(project.ProjectError):
        list(burned.read_frames(tmp_path / "nada.mp4", 0, 2, 2))
    assert shutil.which("ffprobe")


def test_faded_logo_gets_a_light_disc():
    """Logo sem contraste com o disco azul é medida como apagada."""
    from PIL import Image

    assert sync_images.measure(Image.new("RGBA", (600, 600), (0, 0, 0, 255)))[4] == 1
    assert sync_images.measure(Image.new("RGBA", (600, 600), (255, 255, 255, 255)))[4] == 0


def test_skipped_speech_is_found_and_filled():
    """Trecho falado que ficou sem palavras é transcrito de novo e encaixado na ordem."""
    transcribe = load("template/webdoc_engine/transcribe.py")
    words = [{"w": "antes", "s": 1.0, "e": 2.0}, {"w": "depois", "s": 8.0, "e": 9.0}, {"w": "fim", "s": 14.0, "e": 15.0}]
    segments = [{"s": 1.0, "e": 15.0, "text": "antes depois fim", "words": words}]
    # Som alto até 9 s e silêncio de verdade entre 9 e 14 s
    volumes = [100] * 90 + [0] * 50 + [100] * 60
    assert transcribe.spoken_holes(words, volumes) == [(2.0, 8.0)]
    answer = [{"s": 1.0, "e": 9.0, "text": "", "words": [{"w": "antes", "s": 1.0, "e": 2.0}, {"w": "meio", "s": 4.0, "e": 5.0}, {"w": "depois", "s": 8.0, "e": 9.0}]}]
    filled = transcribe.fill_holes(segments, volumes, lambda offset, length: answer)
    assert [word["w"] for segment in filled for word in segment["words"]] == ["antes", "meio", "depois", "fim"]


def test_segments_never_overlap_in_a_track():
    """Segmento que invade o seguinte é encurtado."""
    postprocess = load("template/webdoc_engine/postprocess_draft.py")
    pieces = [{"target_timerange": {"start": start, "duration": 10}, "source_timerange": {"start": 0, "duration": 10}} for start in (0, 6, 30)]
    assert [piece["target_timerange"]["duration"] for piece in postprocess.trim_overlaps(pieces)] == [6, 10, 10]


def test_mention_piece_uses_its_own_audio():
    """A menção curta usa o áudio com o próprio nome."""
    assert project.promo_files("mencao_vps", "/x")["audio"].name == "audio_mencao_vps.wav"
    assert project.promo_files("vps", "/x")["audio"].name == "audio_promo_vps.wav"


# ---------- clipe parado, borda e fala nas folhas ----------
def test_longest_still_ignores_the_cursor():
    """Só o cursor andando é tela parada; uma janela nova é movimento."""
    still = [np.full((180, 320), 60, np.uint8) for _ in range(9)]
    for position, frame in enumerate(still):
        frame[position * 5 : position * 5 + 6, 10:16] = 255
    assert static.longest_still(still, 0.5) == 4.0
    still[4][20:120, 40:200] = 200
    assert static.longest_still(still, 0.5) < 4.0


def test_static_limit_and_exceptions():
    """Clipe curto tem limite menor, e a exceção vale só para o trecho inteiro."""
    assert static.is_static(3.5, 10) and not static.is_static(3.0, 10)
    assert static.is_static(1.9, 2.4)
    clip = {"src": "K", "in": 57, "out": 65}
    assert static.is_accepted(clip, {"K": [(56, 66)]})
    assert not static.is_accepted(clip, {"K": [(60, 66)]}) and not static.is_accepted(clip, {})


def test_strip_height_finds_the_virtual_machine_bar():
    """Barra curta na borda acusa; painel de ponta a ponta e imagem limpa, não."""
    frame = np.full((edges.HEIGHT, edges.WIDTH), 60)
    assert edges.strip_height(frame) == 0
    panel = frame.copy()
    panel[:8] = 230
    assert edges.strip_height(panel) == 0
    bar = frame.copy()
    bar[:7, 300:1500] = 230
    assert abs(edges.strip_height(bar) - 7) <= 1
    assert edges.strip_height(bar[::-1]) == 0


def test_longest_run_tolerates_small_gaps():
    """Falha pequena não quebra a sequência; falha grande quebra."""
    marks = np.zeros(100, bool)
    marks[10:30] = marks[35:50] = marks[80:90] = True
    assert edges.longest_run(marks, 12) == 40
    assert edges.longest_run(marks, 2) == 20
    assert edges.longest_run(np.zeros(5, bool), 2) == 0


@needs_ffmpeg
def test_edges_are_found_and_trimmed(tmp_path, monkeypatch):
    """O --fix grava uma fonte Full HD sem a faixa."""
    source = tmp_path / "Assets" / "videos" / "abc.mp4"
    source.parent.mkdir(parents=True)
    bar = "color=c=0x303060:s=1920x1080:r=5:d=2,drawbox=x=300:y=0:w=1200:h=7:color=white:t=fill"
    edges.subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", bar, "-pix_fmt", "yuv420p", str(source)], check=True)
    monkeypatch.setattr(edges.project, "VIDEO_DIR", tmp_path)
    assert "topo" in edges.find_strips(source, 0, 1.8)
    edges.trim_edges(source, 0, 1.8, "limpo")
    clean = source.with_name("limpo.mp4")
    assert edges.find_strips(clean, 0, 1.6) == {}
    assert project.video_height(clean) == 1080


def test_sheet_rows_carry_the_narration(tmp_path, monkeypatch):
    """A faixa mostra as palavras ditas durante o clipe, com o instante."""
    write_json(tmp_path / "plan.json", {"clips": [{"t": 61.0, "dur": 2.0}]})
    monkeypatch.setattr(burned.project, "ANIMATION_DIR", tmp_path)
    words = [{"w": "antes", "s": 50.0}, {"w": "Fedora", "s": 61.2}, {"w": "KDE", "s": 62.0}, {"w": "depois", "s": 63.5}]
    monkeypatch.setattr(burned.anchors, "load_words", lambda: words)
    assert burned.spoken_phrases() == {1: "1:01  Fedora KDE"}
    strip = burned.caption_strip(600, "1:01  Olá, configuração")
    assert strip.shape == (40, 600, 3) and strip.max() > 200


# ---------- resolução real ----------
def screen_frame():
    """Quadro Full HD com texto miúdo, como uma tela gravada.

    Returns:
        ndarray: O quadro, em cinza.
    """
    image = Image.new("L", (1920, 1080), 30)
    draw = ImageDraw.Draw(image)
    for row in range(0, 1080, 18):
        draw.text((20, row), "sudo dnf upgrade --refresh | kernel 7.1 " * 8, fill=220, font=ImageFont.load_default(size=13))
    return np.asarray(image)


def enlarge(frame, height):
    """O mesmo quadro reduzido a uma altura e ampliado para Full HD.

    Args:
        frame (ndarray): Quadro em cinza.
        height (int): Altura intermediária, em pixels.

    Returns:
        ndarray: O quadro ampliado.
    """
    small = Image.fromarray(frame).resize((round(height * 16 / 9), height), Image.BOX)
    return np.asarray(small.resize((1920, 1080), Image.BICUBIC))


def test_real_resolution_tells_an_enlarged_frame():
    """Tela gravada em 1080p passa; a mesma ampliada de 720p ou 480p é apontada; tela lisa não prova nada."""
    frame = screen_frame()
    assert resolution.upscaled_from(resolution.measure([frame])) is None
    assert resolution.upscaled_from(resolution.measure([enlarge(frame, 720)])) == 720
    assert resolution.upscaled_from(resolution.measure([enlarge(frame, 480)])) == 480
    flat = resolution.measure([np.full((1080, 1920), 40, np.uint8)])
    assert flat is None and "a olho" in resolution.describe(flat)


@needs_ffmpeg
def test_real_resolution_of_files_and_cache(tmp_path, monkeypatch, capsys):
    """Num arquivo comprimido o resultado se mantém; a medida guardada não é refeita, e sem tempo o clipe fica pendente."""
    frame = screen_frame()
    for name, picture in (("real", frame), ("falso", enlarge(frame, 720))):
        Image.fromarray(picture).save(tmp_path / f"{name}.png")
        command = ["ffmpeg", "-v", "error", "-loop", "1", "-i", str(tmp_path / f"{name}.png"), "-t", "2", "-r", "5", "-pix_fmt", "yuv420p", str(tmp_path / f"{name}.mp4")]
        edges.subprocess.run(command, check=True)
    assert resolution.check_files([tmp_path / "real.mp4"]) == 0
    assert resolution.check_files([tmp_path / "falso.mp4"]) == 1
    assert "na verdade 720p" in capsys.readouterr().out
    monkeypatch.setattr(resolution, "CACHE_FILE", tmp_path / "medidas.json")
    monkeypatch.setattr(resolution.project, "find_source", lambda name: tmp_path / f"{name}.mp4")
    clips = [{"src": "F", "in": 0, "out": 1.5}]
    assert resolution.measure_clips(clips, {"F": "falso"}, 0) == [False]
    measured = resolution.measure_clips(clips, {"F": "falso"}, float("inf"))
    assert resolution.upscaled_from(measured[0]) == 720
    assert resolution.measure_clips(clips, {"F": "falso"}, 0) == [list(measured[0])]


# ---------- nomes com logo na base ----------
NAMES = dict.fromkeys(("fedora", "bazzite", "steamos", "kde", "kdelinux", "arch", "meta"), "logos/x")


def test_brand_names_from_folders():
    """Produto vale sozinho e com a marca; palavra comum e versão só valem com a marca."""
    assert brands.names_of_folder("meta/whatsapp") == {"metawhatsapp", "whatsapp"}
    assert brands.names_of_folder("google/photos") == {"googlephotos"}
    assert brands.names_of_folder("microsoft/windows/10") == {"microsoftwindows10", "windows10"}
    assert "pipewire" in brands.load_names(ROOT)


def test_brand_names_in_text():
    """Junta palavras, ignora genéricos e, na fala, exige maiúscula."""
    assert brands.find_names("o KDE Linux chegou".split(), NAMES) == {"kde", "kdelinux"}
    assert brands.find_names("a meta do Fedora".split(), NAMES, capitalized=True) == {"fedora"}
    assert brands.find_versions("Fedora 45, e Fedora 44.1".split(), NAMES) == {"fedora": {"45", "44"}}


@pytest.mark.parametrize(
    ("speech", "title", "screen", "expected"),
    [
        ("O Bazzite é assim", "SteamOS vs Bazzite on a PC", "Steam Library", "COMPARA"),
        ("O Bazzite é assim", "SteamOS vs Bazzite on a PC", "Welcome to Bazzite", None),
        ("O Fedora 45 chegou", "Fedora 43 Kinoite review", "", "VERSÃO"),
        ("O Fedora 45 chegou", "Fedora 43 Kinoite review", "Fedora 45", None),
        ("O Arch é difícil", "Bazzite 44 Review", "Files", "NOME"),
        ("e assim por diante", "Bazzite 44 Review", "", None),
    ],
)
def test_subject_warning(speech, title, screen, expected):
    """Avisa de sistema errado, versão errada e comparação que a tela não confirma."""
    words = subject.split_words(speech)
    spoken, versions = brands.find_names(words, NAMES, capitalized=True), brands.find_versions(words, NAMES)
    found = subject.judge(spoken, versions, subject.split_words(title), subject.split_words(screen), NAMES)
    assert found is None if expected is None else found.startswith(expected)


def test_title_can_settle_the_subject():
    """O OCR só é dispensado quando o título cita o nome, sem comparar e com a versão certa."""
    settles = lambda title, versions: subject.title_settles({"fedora"}, versions, subject.split_words(title), NAMES)
    assert settles("Fedora 45 Review", {"fedora": {"45"}})
    assert not settles("Fedora 43 Review", {"fedora": {"45"}})
    assert not settles("Fedora vs Arch", {}) and not settles("Arch Review", {})


# ---------- créditos ----------
def test_credits_follow_the_plan(tmp_path, monkeypatch, capsys):
    """Acusa o que falta e o que sobra; --write corrige; recorte leva o crédito do vídeo original; canal desconhecido para."""
    first, second, third = "aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"
    blocks = types.ModuleType("blocks")
    blocks.SRC = {"A": first, "B": "recorte", "S": "video_proprio"}
    monkeypatch.setitem(credits.sys.modules, "blocks", blocks)
    monkeypatch.setattr(credits.project, "ANIMATION_DIR", tmp_path)
    monkeypatch.setattr(credits, "CREDITS_FILE", tmp_path / "links.txt")
    monkeypatch.setattr(credits, "SOURCES_FILE", tmp_path / "fontes.tsv")
    monkeypatch.setattr(credits.origins, "ORIGINS_FILE", tmp_path / "origens.json")
    credits.origins.register("recorte", second)
    write_json(tmp_path / "plan.json", {"clips": [{"src": letter} for letter in "ABSA"]})
    (tmp_path / "links.txt").write_text(credits.render({first: "Canal A", third: "Canal C"}), encoding="utf8")
    monkeypatch.setattr(credits.sys, "argv", ["gate", "--write"])
    assert credits.main() == 1 and "canal desconhecido" in capsys.readouterr().out
    (tmp_path / "fontes.tsv").write_text(f"{second}\tTítulo\tCanal B\t5:00\n", encoding="utf8")
    monkeypatch.setattr(credits.sys, "argv", ["gate"])
    assert credits.main() == 1
    monkeypatch.setattr(credits.sys, "argv", ["gate", "--write"])
    assert credits.main() == 0
    assert credits.read_credits((tmp_path / "links.txt").read_text(encoding="utf8")) == {first: "Canal A", second: "Canal B"}


# ---------- rascunho montado ----------
def planned_draft():
    """Rascunho mínimo, com propaganda de 10 s no meio, que passa em tudo.

    Returns:
        tuple: Rascunho, receita, palavras e corte.
    """
    cut = promo.PromoCut(stop=10, resume=12, last_word_end=9.9, next_word_start=12.1, duration=10)
    span = lambda start, duration: {"start": int(start * MICRO), "duration": int(duration * MICRO)}
    make = lambda material, start, duration, source=0, speed=1: {
        "material_id": material, "target_timerange": span(start, duration), "source_timerange": span(source, duration * speed), "speed": speed,
    }
    videos = [{"id": name, "path": f"/x/{name}.mp4"} for name in ("fonte", "w000", "avatar", "final")]
    tracks = [
        {"type": "video", "name": "clips", "segments": [make("fonte", 2, 4, 30, 2), make("fonte", 21, 4, 50, 2)]},
        {"type": "video", "name": "animacao", "segments": [make("w000", 6, 3)]},
        {"type": "video", "name": "avatar", "segments": [make("avatar", 0, 20), make("avatar", 20, 8)]},
        {"type": "video", "name": "final", "segments": [make("final", 28, 5)]},
        {"type": "text", "name": "", "segments": [make("nada", 0, 9.9), make("nada", 20, 8)]},
    ]
    clips = [{"item": "f01", "file": "/y/fonte.mp4", "in": 30, "speed": 2, "t_start": 2}, {"item": "f02", "file": "/y/fonte.mp4", "in": 50, "speed": 2, "t_start": 13}]
    words = [{"w": "a", "s": time, "e": time + 0.4} for time in (1, 5, 9, 11, 13, 18)]
    return {"materials": {"videos": videos}, "tracks": tracks}, {"clips": clips, "overlay_parts": [{"file": "/y/w000.mp4", "start": 6}]}, words, cut


def test_draft_that_matches_the_plan():
    """Rascunho certo passa, com o que vem depois da propaganda já deslocado."""
    assert draft_gate.check_draft(*planned_draft()) == []


@pytest.mark.parametrize(
    ("track", "segment", "span", "expected"),
    [(0, 1, (22, 4), "CLIPE f02"), (0, 0, (2, 25), "TRILHA clips"), (1, 0, (7, 3), "CLIPE animação"), (2, 0, (0, 12), "AVATAR"), (4, 1, (25, 3), "LEGENDA")],
)
def test_draft_problems(track, segment, span, expected):
    """Cada defeito é apontado pelo nome."""
    draft, *others = planned_draft()
    draft["tracks"][track]["segments"][segment]["target_timerange"] = {"start": span[0] * MICRO, "duration": span[1] * MICRO}
    assert any(problem.startswith(expected) for problem in draft_gate.check_draft(draft, *others))


def test_draft_with_another_excerpt():
    """Trecho ou velocidade diferente do plano também é problema."""
    draft, *others = planned_draft()
    draft["tracks"][0]["segments"][0]["speed"] = 1
    assert "velocidade" in draft_gate.check_draft(draft, *others)[0]


# ---------- configuração do canal ----------
def write_config(folder, **changes):
    """Grava um config.json só com as opções dadas.

    Args:
        folder (Path): Pasta do projeto.
        **changes (Any): Valor por caminho, com __ no lugar do ponto (broll__velocidade=3).

    Returns:
        Path: A pasta.
    """
    values = {}
    for name, value in changes.items():
        *groups, option = name.split("__")
        level = values
        for group in groups:
            level = level.setdefault(group, {})
        level[option] = value
    write_json(folder / "config.json", values)
    return folder


def test_shipped_config_is_complete():
    """O config.json da skill passa na conferência, traz todas as opções e só cita arquivos que existem."""
    shipped = read_json(ROOT / "config.json")
    config, problems = channel_config.merge(shipped, channel_config.DEFAULTS)
    assert problems == [] and channel_config.cross_problems(config) == [] and channel_config.missing_files(config) == []

    def options(level, prefix=""):
        """Caminhos de todas as opções.

        Args:
            level (dict): Grupo.
            prefix (str): Caminho até ele.

        Returns:
            set: Os caminhos.
        """
        found = set()
        for key, value in level.items():
            if not key.startswith("_"):
                found |= options(value, f"{prefix}{key}.") if isinstance(value, dict) else {prefix + key}
        return found

    assert options(channel_config.DEFAULTS) - options(shipped) <= {"visual.fontes.titulos.arquivo_negrito"}


def test_config_defaults_and_copy(tmp_path):
    """Sem arquivo valem os padrões; a cópia do vídeo muda só o que diz e ignora os comentários."""
    assert channel_config.load(tmp_path) == channel_config.DEFAULTS
    config = channel_config.load(write_config(tmp_path, broll__velocidade=3, _leia="nota"))
    assert config["broll"]["velocidade"] == 3 and config["broll"]["clipe_minimo"] == 2.5


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"broll__velocidad": 2}, "seria 'velocidade'"),
        ({"broll__velocidade": "2x"}, "número"),
        ({"broll__velocidade": 99}, "fora do limite"),
        ({"broll__velocidade": None}, "precisa de um valor"),
        ({"broll__clipe_maximo": 3}, "dobro"),
        ({"visual__cores__destaque": "amarelo"}, "#rrggbb"),
        ({"visual__avatar__canto": "meio"}, "opções"),
        ({"visual__avatar__mostrar": 1}, "true ou false"),
        ({"visual__avatar": "foto.png"}, "grupo"),
        ({"visual__fundo__tipo": "imagem"}, "precisa do caminho"),
        ({"visual__fontes__textos__arquivo": "/x/nova.ttf", "visual__fontes__textos__arquivo_negrito": channel_config.DEFAULTS["visual"]["fontes"]["textos"]["arquivo_negrito"]}, "ainda é o da Inter"),
        ({"montagem__creditos__linha": "{canal}"}, "{link}"),
        ({"montagem__propaganda__silencio_antes": 2}, "maior que maximo_antes"),
    ],
)
def test_config_problems(tmp_path, change, message):
    """Engano no arquivo vira mensagem com o caminho da opção."""
    with pytest.raises(channel_config.ConfigError, match="config.json") as error:
        channel_config.load(write_config(tmp_path, **change))
    assert message in str(error.value)


def test_config_with_broken_json(tmp_path):
    """Vírgula faltando: diz a linha."""
    (tmp_path / "config.json").write_text('{\n "broll": {}\n "visual": {}\n}', encoding="utf8")
    with pytest.raises(channel_config.ConfigError, match="linha 3"):
        channel_config.load(tmp_path)


def test_system_font_only_needs_the_name(tmp_path):
    """Trocar só a família usa a fonte do sistema, sem sobrar o negrito da antiga."""
    font = channel_config.load(write_config(tmp_path, visual__fontes__textos__familia="Roboto"))["visual"]["fontes"]["textos"]
    assert font == {"familia": "Roboto", "arquivo": None, "arquivo_negrito": None}


@pytest.fixture
def styled(tmp_path, monkeypatch):
    """Função que aplica opções a um projeto vazio e devolve o CSS e o window.ESTILO."""
    monkeypatch.setattr(style.project, "ANIMATION_DIR", tmp_path)
    monkeypatch.setattr(style, "ENGINE_DIR", tmp_path / "engine")
    (tmp_path / "engine").mkdir()

    def apply(**changes):
        """Aplica as opções.

        Args:
            **changes (Any): O mesmo que write_config.

        Returns:
            tuple: CSS, opções da cena, resumo da cena e resumo do kit.
        """
        write_config(tmp_path, **changes)
        assert style.main() == 0
        read = lambda name: (tmp_path / "engine" / name).read_text(encoding="utf8")
        return read("estilo.css"), json.loads(read("estilo.js").split("=", 1)[1].rstrip(";\n")), read("estilo_cena.txt"), read("estilo_kit.txt")

    return apply


def test_style_colors_and_digests(styled):
    """Cor de destaque refaz a animação; mudança só de fundo ou avatar não refaz."""
    css, scene, first_scene, first_kit = styled()
    assert "--c1:#ffb000;--c1rgb:255,176,0" in css and scene["avatar"]["caixa"] == [1134, 576, 1262, 710]
    _, _, same_scene, other_kit = styled(visual__cores__grade="#0000ff", visual__avatar__canto="superior_esquerdo")
    assert same_scene == first_scene and other_kit != first_kit
    css, scene, other_scene, _ = styled(visual__cores__destaque="#102030")
    assert other_scene != first_scene and scene["destaque"] == "#102030"
    assert "background:#102030;color:#fff" in css


def test_style_avatar_options(styled):
    """Canto, forma, anel e etiqueta chegam ao CSS; desligado some e não reserva espaço."""
    css, scene, *_ = styled(visual__avatar__canto="superior_esquerdo", visual__avatar__forma="quadrado", visual__avatar__anel="nenhum", visual__avatar__nome="")
    assert "bottom:auto;top:24px;right:auto;left:26px" in css and "border-radius:14%" in css and ".ring{border-radius:14%;display:none}" in css
    assert scene["avatar"]["caixa"] == [18, 16, 146, 144] and "color:#000;display:none" in css
    css, scene, *_ = styled(visual__avatar__mostrar=False)
    assert "#av{display:none}" in css and scene["avatar"]["caixa"] is None


def test_style_background_image(styled, tmp_path):
    """Imagem de fundo é copiada; menor que Full HD ou inexistente é erro."""
    Image.new("RGB", (1920, 1080), "navy").save(tmp_path / "arte.jpg")
    css, *_ = styled(visual__fundo__tipo="imagem", visual__fundo__imagem="arte.jpg", visual__fundo__logo=None)
    assert "fundo.png" in css and "#tux{display:none}" in css and (tmp_path / "engine/assets/img/fundo.png").exists()
    Image.new("RGB", (1280, 720)).save(tmp_path / "arte.jpg")
    with pytest.raises(project.ProjectError, match="1280x720"):
        styled(visual__fundo__tipo="imagem", visual__fundo__imagem="arte.jpg")
    with pytest.raises(project.ProjectError, match="arquivo não encontrado"):
        styled(visual__fundo__tipo="imagem", visual__fundo__imagem="sumiu.jpg")


def test_style_fonts(styled, tmp_path):
    """Arquivo próprio é copiado; nome sozinho procura a fonte instalada, e o título procura primeiro o peso forte."""
    (tmp_path / "Minha.ttf").write_bytes(b"fonte")
    css, scene, *_ = styled(visual__fontes__textos__arquivo="Minha.ttf", visual__fontes__textos__familia="Minha", visual__fontes__titulos__familia="Open Sans")
    assert css.count("config_textos") == 2 and (tmp_path / "engine/assets/fonts/config_textos_negrito.ttf").read_bytes() == b"fonte"
    assert 'src:local("Open Sans ExtraBold"),local("OpenSans-ExtraBold")' in css and scene["fontes"]["Anton"] == "titulos (Open Sans)"
    (tmp_path / "Minha.zip").touch()
    with pytest.raises(project.ProjectError, match="woff2"):
        styled(visual__fontes__titulos__arquivo="Minha.zip")


def test_avatar_can_leave_during_the_promo(monkeypatch):
    """Com avatar_visivel desligado, o buraco da propaganda é aceito; outro buraco, não. Avatar desligado não pode aparecer."""
    draft, spec, words, cut = planned_draft()
    preferences = json.loads(json.dumps(channel_config.DEFAULTS))
    preferences["montagem"]["propaganda"]["avatar_visivel"] = False
    monkeypatch.setattr(draft_gate.project, "channel_config", lambda: preferences)
    span = lambda start, stop: {"start": start * MICRO, "duration": (stop - start) * MICRO}
    pieces = draft["tracks"][2]["segments"]
    pieces[0]["target_timerange"], pieces[1]["target_timerange"] = span(0, 10), span(20, 28)
    assert draft_gate.check_draft(draft, spec, words, cut) == []
    pieces[1]["target_timerange"] = span(23, 28)
    assert "AVATAR" in draft_gate.check_draft(draft, spec, words, cut)[0]
    preferences["visual"]["avatar"]["mostrar"] = False
    assert "desligado" in draft_gate.check_draft(draft, spec, words, cut)[0]


def test_credits_in_another_format(monkeypatch):
    """A lista escrita no formato antigo é lida e regravada no novo."""
    old = "Vídeos\n\nCanal A — https://youtu.be/aaaaaaaaaaa\n"
    monkeypatch.setattr(credits, "FORMAT", {"arquivo": "x", "titulo": "Créditos", "linha": "• {canal}: {link}"})
    assert credits.read_credits(old) == {"aaaaaaaaaaa": "Canal A"} and credits.read_credits(old, ("• {canal}: {link}",)) == {}
    text = credits.render({"aaaaaaaaaaa": "Canal A"})
    assert text == "Créditos\n\n• Canal A: https://youtu.be/aaaaaaaaaaa\n" and credits.read_credits(text) == {"aaaaaaaaaaa": "Canal A"}
