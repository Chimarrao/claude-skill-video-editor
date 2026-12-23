"""Plano da animação antiga: plan.py, gates e spec, num projeto de mentira completo."""

import json
import sys

import pytest
from helpers import ROOT, load, make_video, needs_ffmpeg, read_json, run_script, write_json
from PIL import Image

gate = load("scripts/quality/gate_plan.py")
frames = load("scripts/quality/gate_frames.py")
clips = load("scripts/quality/gate_clips.py")
make_spec = load("scripts/capcut/spec_from_plan.py")
edits = load("scripts/capcut/analyze_user_edits.py")
summary = load("scripts/webdoc_broll_summary.py")
classify = load("scripts/broll/classify_frames.py")

PLAN_DATA = '''
from plan import *

VIDEO_KIND = "webdoc_broll"
COVERAGE = (0, 101)
SCENES = [
    GraphScene("abre", 0.0, [Item("logo_a", "Um", id="a", h=130, at=("p002", 1.0)), Item("logo_a", "Dois", parent="a", h=130, at=("p008", 4.0))]),
    BrollWindow("video", Phrase("p030"), label="Rótulo"),
    Block("bloco", Phrase("p060"), [Center(Graph([Item("logo_a", "Tres", id="a", h=130), Item("logo_a", "Quatro", parent="a", h=130, at=("p068", 34.0))], at=("p062", 31.0)))]),
    Empty("fim", Phrase("p090")),
]
BROLL = [("video", "../Assets/v.mp4", 0.0, 14.0, 1.0, 14.9)]
'''


@pytest.fixture
def project(tmp_path, monkeypatch):
    """Pasta animacao/ com o plano já gerado.

    Returns:
        Path: A pasta.
    """
    folder = tmp_path / "animacao"
    for name in ("src/images", "src/scenes", "icons_base"):
        (folder / name).mkdir(parents=True)
    for icon in ("files", "search", "git-branch", "user"):
        (folder / f"icons_base/{icon}.svg").write_text('<svg viewBox="0 0 24 24" stroke="currentColor"/>')
    Image.new("RGBA", (400, 400), (255, 90, 30, 255)).save(folder / "src/images/logo_a.png")
    words = [{"word": f" p{index:03d}", "start": round(index * 0.5, 2), "end": round(index * 0.5 + 0.4, 2)} for index in range(100)]
    write_json(folder / "transcription.json", {"duration": 50.0, "segments": [{"words": words}]})
    (folder / "plan_data.py").write_text(PLAN_DATA, encoding="utf8")
    # sem cache: dois plan_data.py do mesmo tamanho, gravados no mesmo segundo, seriam confundidos
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    monkeypatch.setenv("PYTHONPATH", str(ROOT / "template"))
    run_script("template/plan.py", cwd=folder)
    monkeypatch.chdir(folder)
    return folder


def rules(project, **options):
    """Regras reprovadas pelo gate do plano.

    Args:
        project (Path): Pasta do projeto.
        **options (Any): Constantes trocadas no plan_data.py.

    Returns:
        set: Códigos das regras.
    """
    report = gate.inspect(gate.Project(project, **options))
    return {line.split()[0] for line in report.errors + report.warnings}


def edit(project, name, change):
    """Altera um dos JSONs do projeto.

    Args:
        project (Path): Pasta do projeto.
        name (str): Nome do JSON.
        change (Callable): Função que altera o conteúdo.
    """
    data = read_json(project / name)
    change(data)
    write_json(project / name, data)


# ---------- plano ----------
def test_plan_output(project):
    """O plano sai com as janelas em sequência, o clipe no lugar e a animação centrada."""
    plan, scenes = read_json(project / "plan.json"), read_json(project / "src/scenes/scenes.json")
    assert [window[2] for window in plan["windows"].values()] == ["graph", "broll", "section", "empty"]
    assert plan["overlay_light"] and read_json(project / "src/scenes/broll.json")[0]["t_end"] == 28.9
    graph = scenes[0]
    assert graph["edges"][0]["style"] == "straight" and graph["items"][0]["y"] == graph["items"][1]["y"]
    assert "| `video` | broll |" in (project / "PLAN.md").read_text(encoding="utf8")


@pytest.mark.parametrize("old, new, message", [
    ('("video", "../Assets/v.mp4", 0.0, 14.0, 1.0, 14.9)', '("bloco", "../Assets/v.mp4", 0.0, 4.0, 1.0, 38.0)', "nao e uma janela"),
    ("14.0, 1.0, 14.9", "14.0, 3.0, 14.9", "velocidade"),
    ("0.0, 14.0, 1.0", "0.0, 30.0, 1.0", "passa do fim"),
    ('Phrase("p030")', 'Phrase("naoexiste")', "frase nao encontrada"),
    ("COVERAGE = (0, 101)", "COVERAGE = (0, 10)", "cobertura"),
    ('"Um"', '"Um", bezel=False, plate=True, circular=False', ""),
])
def test_plan_refuses_mistakes(project, old, new, message):
    """Cada erro no plan_data.py aparece com a causa."""
    source = (project / "plan_data.py").read_text(encoding="utf8")
    assert old in source
    (project / "plan_data.py").write_text(source.replace(old, new), encoding="utf8")
    result = run_script("template/plan.py", cwd=project, check=not message)
    assert message in result.stderr


# ---------- gate do plano ----------
def test_gate_accepts_a_good_plan(project):
    """Plano bom passa; sem o clipe, sobra um trecho vazio (P6), que só passa se for declarado."""
    assert rules(project) == set()
    edit(project, "src/scenes/broll.json", list.clear)
    assert rules(project) == {"P6"} and rules(project, allowed_empty={"video", "bloco"}) == set()


GRAPH = ("src/scenes/scenes.json", 0)
DEFECTS = {
    "P1": ("src/scenes/scene1.meta", lambda data: data["timeEvents"][1].update(targetTime=data["timeEvents"][2]["targetTime"] - 0.2)),
    "P2": ("src/scenes/scenes.json", lambda data: data[0]["edges"][0].update(style="elbow")),
    "P3": ("src/scenes/scenes.json", lambda data: data[0].update(edges=[], items=[{**data[0]["items"][0], "y": 100 * index, "label": None} for index in range(3)])),
    "P4": ("src/scenes/scenes.json", lambda data: data[0].update(kind="timeline")),
    "P7": ("src/scenes/scenes.json", lambda data: data[0]["items"][0].update(label="x" * 30)),
    "P8": ("src/scenes/broll.json", lambda data: data.append({**data[0], "t_start": 20.0})),
    "P9": ("src/scenes/scenes.json", lambda data: data[2]["pieces"].append({"slot": "overlay", "kind": "title", "beat": data[2]["pieces"][0]["beat"], "props": {"lines": ["UM TÍTULO"], "dur": 6}})),
    "P10": ("src/scenes/scenes.json", lambda data: data[0]["items"][0].update(x=930)),
    "P11": ("plan.json", lambda data: data["overlay_light"].append([data["life"]["abre"][0][1] + 0.5, 19.0])),
    "P12": ("src/scenes/scenes.json", lambda data: data[1].update(label="Abre no `X11`")),
    "P14": ("plan.json", lambda data: data["events"].append(["novo-in", 48.0])),
}


@pytest.mark.parametrize("rule", DEFECTS)
def test_gate_catches_each_defect(project, rule):
    """Cada regra pega o defeito para o qual foi feita."""
    edit(project, *DEFECTS[rule])
    assert rule in rules(project)


def test_gate_suggests_real_images(project, monkeypatch):
    """P5: ícone genérico com nome de marca é trocado pela logo do catálogo."""
    subjects = {"windows_xp": ["foto_windows_xp_2", "logo_windows_xp"], "windows": ["logo_windows"], "c": ["logo_c"]}
    assert gate.suggest_image("Windows XP", subjects) == "logo_windows_xp"
    assert gate.suggest_image("Letra C", subjects) is None
    monkeypatch.setattr(gate, "catalog_subjects", lambda: subjects)
    edit(project, "src/scenes/scenes.json", lambda data: data[0]["items"][0].update(img="ic-lock", label="Windows"))
    assert "P5" in rules(project)


def test_gate_sync(project):
    """P13: item com nome próprio longe da fala dele gera aviso."""
    edit(project, "src/scenes/scenes.json", lambda data: data[2]["pieces"][0]["props"]["items"][1].update(label="Zorin"))
    edit(project, "transcription.json", lambda data: data["segments"][0]["words"][76].update(word="Zorin"))
    assert "P13" in rules(project)


def test_gate_command_line(project):
    """O gate grava o relatório e o código de saída acompanha o resultado."""
    assert run_script("scripts/quality/gate_plan.py", cwd=project).returncode == 0
    edit(project, "src/scenes/broll.json", list.clear)
    assert run_script("scripts/quality/gate_plan.py", cwd=project, check=False).returncode == 1
    assert read_json(project / "qa/gate_plan.json")["errors"]


# ---------- gate dos quadros ----------
class FakeRender(frames.Render):
    """Animação desenhada na hora, sem vídeo."""

    drawing = staticmethod(lambda moment: [])

    def visible(self, moment):
        """Retângulos visíveis neste instante.

        Args:
            moment (float): Instante, em segundos.

        Returns:
            numpy.ndarray: A máscara.
        """
        import numpy as np

        mask = np.zeros((frames.HEIGHT, frames.WIDTH), bool)
        for left, top, right, bottom in self.drawing(moment):
            mask[top:bottom, left:right] = True
        return mask


def fake_render(drawing, **changes):
    """Projeto de uma cena só, com a animação dada.

    Args:
        drawing (Callable): Retângulos por instante.
        **changes (Any): Outros dados do projeto.

    Returns:
        FakeRender: O render.
    """
    plan = {"duration": 20, "windows": {"a": [0, 20, "graph"]}, "life": {"a": [[0, 20]]}}
    scenes = [{"id": "a", "kind": "graph", "items": [{"beat": "g0_a"}, {"beat": "g1_a"}]}]
    render = FakeRender("x.mov", plan, scenes, {"a-g0_a": 2.0, "a-g1_a": 5.0}, changes.get("clips", []))
    render.drawing = drawing
    return render


@pytest.mark.parametrize("box, rule", [((0, 300, 200, 500), "F1"), ((300, 100, 1500, 900), "F2"), ((1690, 850, 1750, 1000), "F3"), ((300, 300, 500, 500), None)])
def test_frame_placement(box, rule):
    """F1, F2 e F3 olham a posição do que aparece."""
    render = fake_render(lambda moment: [box])
    mask = render.visible(3)
    frames.check_placement(render, 3, mask, float(mask.mean()))
    assert {error.split()[1] for error in render.errors} == ({rule} if rule else set())


def test_frame_presence():
    """F4: animação sobre o clipe; F5: janela prometida e vazia."""
    clip = {"file": "v.mp4", "in": 0, "out": 5, "speed": 1, "t_start": 10}
    render = fake_render(lambda moment: [], clips=[clip])
    frames.check_presence(render, 12, 0.1, clip)
    frames.check_presence(render, 3, 0.0, None)
    assert [error.split()[1] for error in render.errors] == ["F4", "F5"]


def test_frame_entries():
    """F7: item que nasce pronto; F8: último item que não aparece."""
    render = fake_render(lambda moment: [(100, 100, 300, 300)] if moment >= 2 else [])
    frames.check_pops(render)
    frames.check_last_items(render)
    assert "F7" in render.warnings[0] and "F8" in render.errors[0]


def test_frame_samples():
    """As amostras respeitam o espaço mínimo e o máximo de quadros."""
    render = fake_render(lambda moment: [])
    moments = list(frames.sample_moments(render, 5, 1.3, 400))
    assert 3.3 in moments and all(after - before >= frames.MIN_SPACING for before, after in zip(moments, moments[1:]))
    assert len(frames.sample_moments(render, 1, 1.3, 4)) == 4


@needs_ffmpeg
def test_frame_gate_runs(project):
    """O gate roda num vídeo de verdade e monta as folhas."""
    make_video(project / "output/project.mov", seconds=2)
    write_json(project / "capcut_spec.json", {"clips": []})
    run_script("scripts/quality/gate_frames.py", "--step", "50", "--max-frames", "2", cwd=project, check=False)
    assert (project / "qa/sheet_00.png").exists()


# ---------- clipes ----------
def test_clip_sequence():
    """C4: volta no tempo e repetição; C5: salto grande."""
    ranges = [clips.Range("a", "v.mp4", 0, 5), clips.Range("a", "v.mp4", 4, 9), clips.Range("a", "v.mp4", 50, 55)]
    errors, warnings = clips.check_sequence(ranges)
    assert len(errors) == 2 and all("C4" in error for error in errors) and "C5" in warnings[0]


@needs_ffmpeg
def test_clip_cuts(tmp_path):
    """C3: quadro preto dentro do trecho."""
    video = make_video(tmp_path / "v.mp4", 3, source="color=black")
    assert any(error.startswith("C3") for error in clips.check_cuts(clips.Range("a", str(video), 0, 3)))


def test_clip_words_and_bars():
    """C1 e C6: palavra grande e barras pretas."""
    import numpy as np

    row = lambda height, confidence, text: "\t".join(["0"] * 9 + [str(height), str(confidence), text])
    assert clips.big_words("\n".join(["cabeçalho", row(60, 95, "LEGENDA"), row(10, 95, "pequena"), row(60, 30, "ruido")]), 720) == ["LEGENDA"]
    picture = np.full((90, 100), 128)
    picture[:, :20] = 0
    assert clips.side_bars(picture) == (20, 0)


# ---------- spec, resumo e edição do usuário ----------
def test_spec_from_plan(project):
    """A animação fica fora do clipe, e os rótulos leves continuam."""
    run_script("scripts/capcut/spec_from_plan.py", "--name", "X", "--voice", "v.wav", "--no-sfx", cwd=project)
    spec = read_json(project / "capcut_spec.json")
    assert spec["clips"][0]["t_start"] == 14.9 and spec["brand"]["promo_t"] is None
    assert not any(start < 26 and end > 24 for start, end in spec["overlay_segments"])


def test_overlay_segments_drop_flashes():
    """Sobra curta entre dois clipes não vira animação piscando."""
    footage = [{"file": "v", "in": 0, "out": 5, "speed": 1, "t_start": start, "item": "a"} for start in (5, 11)]
    assert make_spec.overlay_segments(footage, 20, []) == [[0.0, 5], [16, 20]]
    assert make_spec.merge([[0, 2], [2.01, 3], [5, 6]]) == [[0, 3], [5, 6]]


def test_alternatives_extend_the_previous_clip(monkeypatch):
    """A alternativa diz até onde esticar o clipe anterior."""
    monkeypatch.setattr(make_spec, "media_duration", lambda path: 12)
    footage = [{"file": "v.mp4", "in": 0, "out": 6, "speed": 2, "t_start": 4, "item": "a"}]
    row = make_spec.find_alternatives(footage, [[0, 4], [7, 10]], {"a": (0, 10, "item")}, 3.7)[0]
    assert (row["window"], row["src_until"], row["fits"]) == ([7, 10], 12, True)


def test_webdoc_summary(project):
    """O resumo aponta o que não foi usado e o que falta completar."""
    assets = project.parent / "Assets"
    assets.mkdir()
    (assets / "v.mp4").write_bytes(b"")
    (assets / "sobrou.png").write_bytes(b"")
    run_script("scripts/webdoc_broll_summary.py", cwd=project)
    text = (project / "SUMMARY_WEBDOC.md").read_text(encoding="utf8")
    assert "- sobrou.png" in text and "- v.mp4" not in text and "COMPLETAR À MÃO" in text


def test_user_edits(tmp_path):
    """Clipe esticado, animação apagada e vídeo novo aparecem no relatório."""
    second = 1_000_000
    span = lambda start, length: {"start": int(start * second), "duration": int(length * second)}
    names = {"n": "voice_narration.wav", "c": "a.mp4", "o": "project.mov", "x": "novo.mp4"}
    segment = lambda material, start, length, source=0, speed=1: {"material_id": material, "target_timerange": span(start, length), "source_timerange": span(source, length * speed), "speed": speed}
    draft = {
        "name": "T", "duration": 20 * second,
        "materials": {"videos": [{"id": key, "path": f"/m/{name}"} for key, name in names.items()], "audios": []},
        "tracks": [
            {"type": "video", "name": "clips", "segments": [segment("c", 0, 8), segment("x", 9, 3)]},
            {"type": "video", "name": "overlay", "segments": [segment("o", 12, 4, 12)]},
            {"type": "audio", "name": "narration", "segments": [segment("n", 0, 20)]},
        ],
    }
    write_json(tmp_path / "draft_info.json", draft)
    spec = {"clips": [{"file": "a.mp4", "in": 0, "out": 5, "speed": 1, "t_start": 0}], "overlay_segments": [[8, 16]]}
    report = edits.compare(draft, spec)
    assert report["clips"][0]["change"] == "ESTICADO/ENCURTADO" and report["videos_new"][0]["file"] == "novo.mp4"
    assert report["overlay_removed_vs_plan"] == [[8, 12]]
    assert "novo.mp4" in run_script("scripts/capcut/analyze_user_edits.py", tmp_path).stdout


# ---------- filtro visual ----------
def test_classifier_rules(tmp_path):
    """Rosto e texto grande mudam a categoria, e o plano pode liberar jogos."""
    scores = dict.fromkeys(classify.PROMPTS, 0.0) | {"desktop": 1.0}
    assert classify.decide(scores, 0, False)[0] == "desktop"
    assert classify.decide(scores, 3, False)[0] == "text_edited"
    assert classify.decide(scores, 3, True)[0] == "person"
    game = dict.fromkeys(classify.PROMPTS, 0.0) | {"game": 0.5}
    assert classify.should_reject(game, 0) and not classify.should_reject(game, 0, {"game"}) and classify.should_reject(game, 20, {"game"})
    (tmp_path / "p.py").write_text('BROLL_ALLOW = ("game", "person")')
    assert classify.allowed_categories(tmp_path / "p.py") == {"game"}


def test_clean_stretches():
    """Só entram os trechos limpos longos o bastante."""
    kinds = ["desktop"] * 4 + ["person"] + ["desktop"] * 2
    found = [classify.Frame(index * 10, kind, 0, {}) for index, kind in enumerate(kinds)]
    assert classify.clean_stretches(found, 30) == [(0, 40)]


def test_plan_data_template_matches_the_engine(project):
    """O modelo de plan_data.py importa só o que existe."""
    sys.path.insert(0, str(ROOT / "template"))
    from planner import dsl, speech

    names = (ROOT / "template/plan_data.py").read_text(encoding="utf8").split("(", 1)[1].split(")")[0]
    assert all(hasattr(dsl, name) or hasattr(speech, name) for name in names.replace("\n", "").replace(" ", "").split(",") if name)
    assert json.dumps(dsl.Empty("a", 0.0))
