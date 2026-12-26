"""Folhas de contato, imagens e B-roll: módulos de scripts/common, quality, broll, logos e images."""

import json
import shutil
import sys

import numpy as np
import pytest
from helpers import ROOT, ffmpeg, load, make_video, needs_ffmpeg, read_json, run_script, write_json
from PIL import Image, ImageDraw

media = load("scripts/common/media.py")


# ---------- common/media ----------
def test_grid_sheet_places_cells_in_rows():
    """As células seguem da esquerda para a direita; célula vazia deixa só o fundo."""
    red = Image.new("RGB", (40, 30), (255, 0, 0))
    sheet = media.grid_sheet([(red, "a"), (None, "b"), (red, "c")], 2, 40, 30, caption_height=10)
    assert sheet.size == (80, 80)
    assert sheet.getpixel((5, 5)) == (255, 0, 0)
    assert sheet.getpixel((45, 5)) == media.SHEET_BACKGROUND
    assert sheet.getpixel((5, 45)) == (255, 0, 0)


def test_on_background_centers_and_keeps_proportion():
    """Imagem larga cabe inteira e fica no meio."""
    result = media.on_background(Image.new("RGBA", (200, 100), (0, 0, 255, 255)), 100, (255, 255, 255))
    assert result.size == (100, 100)
    assert result.getpixel((50, 50)) == (0, 0, 255)
    assert result.getpixel((50, 5)) == (255, 255, 255)


@needs_ffmpeg
def test_probe_and_frame(tmp_path):
    """Duração e quadro de um vídeo real; fora do vídeo, None; arquivo ausente, 0."""
    video = make_video(tmp_path / "a.mp4", seconds=2, source="color=red")
    assert media.duration_of(video) == pytest.approx(2, abs=0.1)
    assert media.duration_of(tmp_path / "nada.mp4") == 0
    red, green, _ = media.grab_frame(video, 1, 32, 18).getpixel((5, 5))
    assert red > 200 > 60 > green
    assert media.grab_frame(video, 50, 32, 18) is None


# ---------- quality ----------
def test_range_sheet_times():
    """O fim do trecho não entra; vários trechos se somam."""
    sheet = load("scripts/quality/range_sheet.py")
    assert sheet.sample_times(["0:3", "10:11"], 1) == [0, 1, 2, 10]
    assert sheet.sample_times(["0:0.3"], 0.1) == [0, 0.1, 0.2]


def test_segment_sheet_times_never_pass_the_limit():
    """Trecho longo aumenta o passo em vez de passar de 36 quadros."""
    sheet = load("scripts/broll/segment_sheet.py")
    assert sheet.sheet_times(5, 8, 1) == [5, 6, 7]
    assert len(sheet.sheet_times(0, 600, 1)) == sheet.MAX_FRAMES


@needs_ffmpeg
def test_sheet_scripts(tmp_path):
    """Os dois scripts de folha geram a imagem."""
    video = make_video(tmp_path / "a.mp4", seconds=3)
    run_script("scripts/quality/range_sheet.py", video, tmp_path / "r.png", "0:2", "--cols", "2")
    run_script("scripts/broll/segment_sheet.py", video, 0, 2, "--output", tmp_path / "s.png")
    assert Image.open(tmp_path / "r.png").width == 640
    assert (tmp_path / "s.png").exists()


@needs_ffmpeg
def test_clip_sheets(tmp_path):
    """Uma folha para cada 6 clipes; folhas antigas somem; clipe sem vídeo reduzido não derruba."""
    clips = [{"file": f"/x/{index}.mp4", "in": 0, "out": 4, "speed": 2, "t_start": index} for index in range(7)]
    write_json(tmp_path / "src/scenes/broll.json", clips)
    make_video(tmp_path / "src/videos/clip_01.mp4", seconds=1)
    (tmp_path / "qa").mkdir()
    (tmp_path / "qa/clips_sheet_09.png").touch()
    load("scripts/quality/clip_sheets.py").main(tmp_path)
    assert sorted(path.name for path in (tmp_path / "qa").iterdir()) == ["clips_sheet_00.png", "clips_sheet_01.png"]


def test_slow_clip_motion():
    """Quadros iguais têm movimento 0; opostos, 255; um quadro só não dá para medir."""
    gate = load("scripts/quality/gate_slow_clips.py")
    assert gate.mean_motion(bytes(8), 4) == 0
    assert gate.mean_motion(bytes(4) + bytes([255] * 4), 4) == 255
    assert gate.mean_motion(bytes(4), 4) == gate.UNKNOWN_MOTION


@needs_ffmpeg
def test_slow_clip_gate(tmp_path):
    """Clipe parado a 1x reprova com --strict; a 2x não é avaliado."""
    video = make_video(tmp_path / "still.mp4", seconds=8, source="color=gray")
    clip = {"file": str(video), "in": 0, "out": 8, "speed": 1}
    spec = write_json(tmp_path / "spec.json", {"clips": [clip]})
    assert run_script("scripts/quality/gate_slow_clips.py", spec, "--strict", check=False).returncode == 1
    assert run_script("scripts/quality/gate_slow_clips.py", spec).returncode == 0
    write_json(spec, {"clips": [{**clip, "speed": 2}]})
    run_script("scripts/quality/gate_slow_clips.py", spec, "--strict")


@needs_ffmpeg
def test_slow_clip_exceptions(tmp_path):
    """Clipe liberado pelo nome passa; vídeo que não existe nunca vira aprovação."""
    video = make_video(tmp_path / "still.mp4", seconds=8, source="color=gray")
    clip = {"file": str(video), "in": 0, "out": 8, "speed": 1, "item": "abertura"}
    spec = write_json(tmp_path / "spec.json", {"clips": [clip]})
    run_script("scripts/quality/gate_slow_clips.py", spec, "--strict", "--allow", "abertura")
    assert run_script("scripts/quality/gate_slow_clips.py", spec, "--strict", "--allow", "outro", check=False).returncode == 1
    write_json(spec, {"clips": [{**clip, "file": str(tmp_path / "sumiu.mp4")}]})
    assert run_script("scripts/quality/gate_slow_clips.py", spec, "--strict", check=False).returncode == 1


def test_every_gate_is_called():
    """Gate que ninguém chama não protege nada: cada um tem que estar no comando que roda todos do seu motor."""
    runners = {
        "scripts/quality": ["scripts/quality/run_gates.sh"],
        "template/webdoc_engine": ["template/webdoc_engine/assemble.sh", "template/webdoc_engine/build.py", "template/webdoc_engine/make_spec.py"],
    }
    for folder, files in runners.items():
        calls = "".join((ROOT / file).read_text(encoding="utf8") for file in files)
        gates = [path.stem for path in (ROOT / folder).glob("gate_*.py")]
        assert gates and [gate for gate in gates if gate not in calls] == []



def test_frame_rules():
    """Preto e liso reprovam; terminal escuro com texto passa."""
    rules = load("scripts/quality/frame_rules.py")
    assert rules.is_empty_footage(np.zeros((90, 160)))
    assert rules.is_empty_footage(np.full((90, 160), 128))
    terminal = np.zeros((90, 160))
    terminal[::10, ::3] = 220
    assert not rules.is_empty_footage(terminal)
    assert rules.is_item_card(11, (10, 40), "item")
    assert not rules.is_item_card(20, (10, 40), "item")
    assert not rules.is_item_card(11, (10, 40), "graph")


# ---------- broll ----------
@pytest.mark.parametrize("size,transparent,use", [((1920, 1080), False, "screen"), ((500, 450), False, "low_screen"), ((300, 300), True, "discard"), ((2500, 500), False, "discard"), ((800, 800), True, "logo")])
def test_suggest_use(size, transparent, use):
    """Uso sugerido pelas dimensões."""
    assert load("scripts/broll/analyze_images.py").suggest_use(*size, transparent) == use


def test_analyze_images(tmp_path):
    """Ficha e folha; canal alfa opaco não conta como transparência; arquivo quebrado é descartado."""
    Image.new("RGBA", (800, 600), (0, 0, 0, 255)).save(tmp_path / "opaca.png")
    Image.new("RGBA", (600, 600), (0, 0, 0, 0)).save(tmp_path / "vazada.png")
    (tmp_path / "quebrada.png").write_bytes(b"nada")
    run_script("scripts/broll/analyze_images.py", tmp_path, "--output", tmp_path / "o.json", "--contact-sheet", tmp_path / "folha.jpg")
    uses = {item["file"]: item["use"] for item in read_json(tmp_path / "o.json")}
    assert uses == {"opaca.png": "screen", "vazada.png": "logo", "quebrada.png": "discard"}


@needs_ffmpeg
def test_placeholder(tmp_path):
    """O vídeo de aviso sai no tamanho e na duração pedidos, sem deixar sobras."""
    output = tmp_path / "novo" / "ph.mp4"
    run_script("scripts/broll/generate_placeholder.py", "Assunto", "--output", output, "--duration", 1, "--detail", "algo")
    assert media.probe(output, "stream=width,height") == "1920,1080"
    assert [path.name for path in output.parent.iterdir()] == ["ph.mp4"]


def test_fit_broll_window_span():
    """A janela avança sobre as transições; entre vizinhas de B-roll, cada uma fica com metade do vão."""
    fit = load("scripts/broll/fit_broll.py")
    windows = {"a": (10, 20, "broll"), "b": (20.4, 30, "broll"), "c": (40, 50, "graph")}
    assert fit.window_span("a", windows, 0.3) == pytest.approx((9.7, 20.2))
    assert fit.window_span("b", windows, 0.3) == pytest.approx((20.2, 30.3))
    assert fit.window_span("a", {"a": (0, 5, "broll")}, 0.3)[0] == 0


def test_fit_broll_covers_the_window():
    """O último clipe cobre a sobra; passar do fim do arquivo gera aviso e apara."""
    fit = load("scripts/broll/fit_broll.py")
    clips, warnings = fit.fit_window("w", [("A", 0, 4), ("B", 10, 12)], {"A": "a.mp4", "B": "b.mp4"}, (0, 10), lambda _: 100)
    assert [(clip[1], clip[2], clip[3], clip[5]) for clip in clips] == [("a.mp4", 0, 4, 0), ("b.mp4", 10, 16, 4)]
    assert not warnings
    clips, warnings = fit.fit_window("w", [("A", 0)], {"A": "a.mp4"}, (0, 10), lambda _: 6)
    assert clips[0][3] == 6 and "passa do fim" in warnings[0]


@needs_ffmpeg
def test_fit_broll_script(tmp_path):
    """Roda no projeto e avisa de janela que não existe."""
    make_video(tmp_path / "x.mp4", seconds=6)
    write_json(tmp_path / "plan.json", {"windows": {"b1": [1, 4, "broll"]}})
    (tmp_path / "broll_spec.py").write_text("FILES = {'X': 'x.mp4'}\nCLIPS = {'b1': [('X', 0)], 'zz': [('X', 0)]}\n")
    result = run_script("scripts/broll/fit_broll.py", cwd=tmp_path)
    assert "'zz' não existe" in result.stdout
    assert read_json(tmp_path / "broll_fit.json") == [["b1", "x.mp4", 0, 3.6, 1.0, 0.7]]


@needs_ffmpeg
def test_proxies_are_reused_only_for_the_same_span(tmp_path, monkeypatch):
    """Mudou o trecho, a versão leve é refeita."""
    proxies = load("scripts/broll/generate_proxies.py")
    monkeypatch.chdir(tmp_path)
    proxies.VIDEOS.mkdir(parents=True)
    clip = {"file": str(make_video(tmp_path / "x.mp4", seconds=3)), "in": 0, "out": 1}
    output = proxies.build_proxy(1, clip)
    assert media.probe(output, "stream=width,height") == "640,360"
    first = output.stat().st_mtime_ns
    assert proxies.build_proxy(1, clip).stat().st_mtime_ns == first
    assert proxies.build_proxy(1, {**clip, "out": 2}).stat().st_mtime_ns != first


@needs_ffmpeg
def test_convert_to_1080(tmp_path):
    """4K vira 1080p e o original fica guardado; 720p é recusado, nunca ampliado."""
    big = make_video(tmp_path / "big.mp4", seconds=1, size="2560x1440")
    small = make_video(tmp_path / "small.mp4", seconds=1, size="1280x720")
    result = run_script("scripts/broll/convert_to_1080.sh", big, small, check=False)
    assert result.returncode == 1 and "RECUSADO" in result.stdout
    assert media.probe(big, "stream=height", "-select_streams", "v:0") == "1080"
    assert media.probe(small, "stream=height", "-select_streams", "v:0") == "720"
    assert (tmp_path / "_lixo_original_4k" / "big.mp4").exists()


@needs_ffmpeg
def test_download_1080_with_a_fake_downloader(tmp_path):
    """Pula o que já tem 1080p, troca o que está abaixo, e conta o que faltou."""
    binaries = tmp_path / "bin"
    source = make_video(tmp_path / "source.mp4", seconds=1, size="1920x1080")
    fake = binaries / "yt-dlp"
    fake.parent.mkdir()
    # Baixa sempre o mesmo vídeo, menos para o id "ruim"
    fake.write_text(f'#!/usr/bin/env bash\nfor url in "$@"; do :; done\nid="${{url##*=}}"\n[ "$id" = ruim ] && exit 1\ncp "{source}" "$WORK_DIR/$id - titulo.mp4"\n')
    fake.chmod(0o755)
    videos = tmp_path / "videos"
    make_video(videos / "velho - x.mp4", seconds=1, size="1280x720")
    path = f"{binaries}:{__import__('os').environ['PATH']}"
    result = run_script("scripts/broll/download_1080.sh", videos, IDS="velho novo ruim", WORK_DIR=tmp_path / "work", PATH=path)
    assert "faltam 1" in result.stdout
    assert (videos / "_lixo_720" / "velho - x.mp4").exists()
    assert (videos / "velho - titulo.mp4").exists() and (videos / "novo - titulo.mp4").exists()


# ---------- logos ----------
def test_logo_sheet_shows_both_backgrounds(tmp_path):
    """A mesma logo aparece no fundo claro e no escuro."""
    Image.new("RGBA", (50, 50), (0, 0, 0, 0)).save(tmp_path / "a.png")
    sheet = load("scripts/logos/logo_sheet.py")
    pair, caption = sheet.logo_cell(tmp_path / "a.png")
    assert pair.getpixel((10, 10)) == (255, 255, 255) and pair.getpixel((sheet.SIZE + 10, 10)) == (14, 24, 40)
    assert caption == "a.png 50x50"
    run_script("scripts/logos/logo_sheet.py", tmp_path / "s.png", tmp_path / "a.png")
    assert (tmp_path / "s.png").exists()


def test_commons_search_parsing(tmp_path, monkeypatch):
    """Os resultados saem na ordem de relevância; uma falha não interrompe as outras."""
    search = load("scripts/logos/search_commons_logo.py")
    page = {"title": "File:B.svg", "index": 2, "imageinfo": [{"url": "u", "descriptionurl": "d"}]}
    first = {"title": "File:A.svg", "index": 1, "imageinfo": [{"url": "u", "thumburl": "t", "descriptionurl": "d1"}]}
    response = {"query": {"pages": {"9": page, "3": first}}}
    assert list(search.candidates(response)) == [("File:A.svg", "t", "d1"), ("File:B.svg", "u", "d")]
    assert list(search.candidates({})) == []
    assert search.slug_of("Debian  logo!") == "debian_logo"
    assert "gsrlimit=5" in search.search_url("x", 5)

    def fake_fetch(url):
        """Responde à busca e a uma das imagens.

        Args:
            url (str): Endereço.

        Returns:
            bytes: A resposta.
        """
        if "api.php" in url:
            return json.dumps(response).encode()
        if url == "t":
            return b"png"
        raise OSError("fora do ar")

    monkeypatch.setattr(search, "fetch", fake_fetch)
    monkeypatch.setattr(search.time, "sleep", lambda _: None)
    search.main([str(tmp_path), "Debian"])
    assert (tmp_path / "debian_0.png").read_bytes() == b"png"
    assert not (tmp_path / "debian_1.png").exists()


# ---------- images ----------
def test_describe_auto_texts():
    """Descrição por tipo e origem."""
    auto = load("scripts/images/describe_auto.py")
    titles = auto.wiki_titles('    ("beos", "BeOS (sistema)", "tag"),\n')
    assert titles == {"beos": "BeOS (sistema)"}
    assert auto.clean_title("en:File:Foo_Bar%20baz.png") == "Foo Bar baz"
    assert auto.clean_title("outro") == ""
    entry = {"kind": "logo", "subject": "beos", "source_key": "c:File:BeOS_logo.svg"}
    assert auto.describe(entry, titles) == "Logo/ícone de BeOS (sistema) (arquivo: BeOS logo)."
    assert auto.describe({"kind": "tela", "subject": "a_b", "tags": ["frame"]}, {}) == "Quadro extraído de vídeo sobre a b."
    assert auto.describe({"kind": "foto", "subject": "x"}, {}) == "Foto (assunto: x)."
    assert "Simple Icons" in auto.describe({"source_key": "simpleicons.org:rust"}, {})
    assert "Brain" in auto.describe({"source_key": "github.com/microsoft/fluentui-emoji: Brain"}, {})
    assert auto.describe({"subject": "z"}, {}) == "Imagem de z."


def test_describe_never_overwrites_reviewed():
    """Descrição visual ou manual é intocável, mesmo com --force-auto."""
    auto = load("scripts/images/describe_auto.py")
    assert auto.needs_description({}, False)
    assert not auto.needs_description({"description": "a", "description_by": "auto"}, False)
    assert auto.needs_description({"description": "a", "description_by": "auto"}, True)
    assert not auto.needs_description({"description": "a", "description_by": "visual"}, True)


def test_describe_sync_creates_columns(tmp_path):
    """O banco ganha as colunas e os textos."""
    import sqlite3

    auto = load("scripts/images/describe_auto.py")
    database = tmp_path / "a.db"
    connection = sqlite3.connect(database)
    connection.execute("CREATE TABLE assets (name TEXT)")
    connection.execute("INSERT INTO assets VALUES ('x')")
    connection.commit()
    auto.sync_db({"images": {"x": {"description": "d", "description_by": "auto"}, "y": {}}}, database)
    assert connection.execute("SELECT description, description_by FROM assets").fetchall() == [("d", "auto")]
    auto.sync_db({"images": {}}, tmp_path / "nao_existe.db")


def test_describe_apply_batch():
    """Os dois formatos de lote; número vira nome; o sinal de alerta marca fora do assunto."""
    apply = load("scripts/images/describe_apply.py")
    assert apply.parse_batch('{"1": "a"}', {"1": "nome"}) == {"nome": "a"}
    assert apply.parse_batch("n1\tum\nlixo\nn2\tdois") == {"n1": "um", "n2": "dois"}
    images = {"a": {"quality": "ok"}, "b": {"quality": "low:x"}}
    assert apply.apply_batch(images, {"a": "⚠ outra coisa", "b": "⚠ x", "c": "?"}, "visual") == (2, 1)
    assert images["a"]["quality"] == apply.OFF_TOPIC and images["b"]["quality"] == "low:x"


def test_describe_sheet_picks_only_pending():
    """Sem --all, só as descritas automaticamente."""
    pick = load("scripts/images/describe_sheet.py").pick_names
    images = {"c": {"kind": "logo", "description_by": "auto"}, "a": {"kind": "foto", "description_by": "auto"}, "b": {"kind": "foto", "description_by": "visual"}}
    assert pick(images, "", False, 0, 10) == ["a", "c"]
    assert pick(images, "foto", True, 0, 10) == ["a", "b"]
    assert pick(images, "", True, 1, 1) == ["b"]


def test_image_sheet(tmp_path):
    """Vários padrões; nada encontrado é erro."""
    Image.new("RGB", (20, 20)).save(tmp_path / "logo_a.png")
    Image.new("RGB", (20, 20)).save(tmp_path / "foto_b.png")
    run_script("scripts/images/sheet.py", "logo_*,foto_*", tmp_path / "out" / ".." / "s.jpg", "--dir", tmp_path, check=False)
    assert len(load("scripts/images/sheet.py").matching_files(tmp_path, "logo_*,foto_*")) == 2
    assert run_script("scripts/images/sheet.py", "zzz*", tmp_path / "s2.png", "--dir", tmp_path, check=False).returncode == 1


@needs_ffmpeg
def test_frame_crop(tmp_path, monkeypatch):
    """Recorta por frações, reduz e registra como não livre."""
    crop = load("scripts/images/frame_crop.py")
    assert crop.crop_fraction(Image.new("RGB", (1000, 500)), (0, 0, 0.5, 1), 250).size == (250, 250)
    monkeypatch.setattr(crop, "CATALOG", write_json(tmp_path / "c.json", {"images": {}}))
    monkeypatch.setattr(crop, "ORIGINALS", tmp_path)
    crop.main([str(make_video(tmp_path / "v.mp4")), "0.5", "obj_x", "--crop", "0,0,0.25,1", "--slug", "x"])
    entry = read_json(tmp_path / "c.json")["images"]["obj_x"]
    assert (entry["width"], entry["height"], entry["aspect_class"], entry["nonfree"]) == (80, 180, "tall", True)


def test_find_image_filters():
    """Todas as palavras têm de casar; as descartadas ficam de fora."""
    finder = load("scripts/images/find_image.py")
    base = {"kind": "logo", "aspect_class": "square", "width": 600, "height": 600, "nonfree": False, "license": "x"}
    images = {name: {**base, "name": name, "subject": subject, "quality": quality} for name, subject, quality in (("a", "windows_xp", "ok"), ("b", "windows_7", "check:x"), ("c", "windows_xp", "low:x"))}
    names = lambda *words, **filters: [entry["name"] for entry in finder.search(images, words, **filters)]
    assert names("Windows") == ["b", "a"]
    assert names("windows", "xp") == ["a"]
    assert names("windows", strict=True) == ["a"]
    assert names("xp", include_low=True) == ["a", "c"]
    assert names("windows", min_width=700) == [] == names("windows", kind="foto") == names("windows", aspect="wide")
    assert finder.subject_counts(images) == {"windows_xp": 1, "windows_7": 1}
    assert "CONFIRA" in finder.describe(images["b"])


def test_curate(tmp_path):
    """Lisa, minúscula, faixa e transparente reprovam; imagem com conteúdo passa; repetida tem o mesmo hash."""
    curate = load("scripts/images/curate_images.py")
    noise = Image.fromarray(np.random.default_rng(1).integers(0, 255, (400, 600, 3), dtype=np.uint8))
    cases = {"noise": (noise, None), "flat": (Image.new("RGB", (600, 400), (90, 90, 90)), "lisa"), "tiny": (noise.crop((0, 0, 90, 60)), "pequena"), "band": (noise.resize((5000, 400)), "proporção"), "clear": (Image.new("RGBA", (600, 400)), "transparente")}
    for name, (image, expected) in cases.items():
        image.save(tmp_path / f"{name}.png")
        reason, fingerprint = curate.assess_image(str(tmp_path / f"{name}.png"), "foto")
        assert (reason is None) if expected is None else (expected in reason), (name, reason)
    assert (curate.dhash(noise) == curate.dhash(noise.resize((300, 200)))).mean() > 0.9
    assert curate.assess_image(str(tmp_path / "nada.png"), "foto")[0] == "ilegível"


def test_harvest_helpers():
    """Tokens, texto sem marcação e proporção."""
    harvest = load("scripts/images/harvest_images.py")
    assert harvest.norm_tokens("Windows-95 (OS)") == ["windows", "95", "os"]
    assert harvest.plain("<b>a</b> b") == "a b"
    assert harvest.aspect_class(100, 100) == "square"
    assert harvest.aspect_class(100, 300) == "tall"


def test_steam_and_simple_icons_register(tmp_path, monkeypatch):
    """Arte baixada entra no catálogo; o que não existe na loja, não."""
    steam = load("scripts/images/steam_art.py")
    monkeypatch.setattr(steam, "LIB", str(tmp_path))
    monkeypatch.setattr(steam, "CAT", str(write_json(tmp_path / "c.json", {"images": {}})))
    monkeypatch.setattr(steam.time, "sleep", lambda _: None)
    picture = tmp_path / "p.jpg"
    Image.fromarray(np.random.default_rng(1).integers(0, 255, (900, 600, 3), dtype=np.uint8)).save(picture)
    monkeypatch.setattr(steam, "get", lambda url: picture.read_bytes() if "library_600x900" in url else None)
    steam.main(["jogo:1"])
    images = read_json(tmp_path / "c.json")["images"]
    assert list(images) == ["obj_game_jogo"] and images["obj_game_jogo"]["aspect_class"] == "tall"
    monkeypatch.setattr(steam, "get", lambda url: b'{"items": [{"id": 5, "name": "J"}]}')
    assert steam.search("j") == [(5, "J")]

    icons = load("scripts/images/simple_icons.py")
    monkeypatch.setattr(icons, "LIB", str(tmp_path))
    monkeypatch.setattr(icons, "CAT", str(tmp_path / "c.json"))
    monkeypatch.setattr(icons, "fetch", lambda slug: None)
    Image.new("RGBA", (512, 512)).save(tmp_path / "logo_si_rust.png")
    icons.main(["rust", "nao_existe"])
    assert set(read_json(tmp_path / "c.json")["images"]) == {"obj_game_jogo", "logo_si_rust"}


def test_fetch_file_registers_and_skips_repeated(tmp_path, monkeypatch):
    """Baixa uma vez; na segunda, percebe que já tem."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts/images"))
    fetch = load("scripts/images/fetch_file.py")
    saved = {}
    catalog = {"images": {}, "subjects": {}}
    monkeypatch.setattr(fetch.H, "LIB", str(tmp_path))
    monkeypatch.setattr(fetch.H, "load_catalog", lambda: catalog)
    monkeypatch.setattr(fetch.H, "save_catalog", lambda data: saved.update(data))
    monkeypatch.setattr(fetch.H, "api", lambda *a, **k: {"query": {"pages": [{"title": "x"}]}})
    monkeypatch.setattr(fetch.H, "info_to_item", lambda page, host: {"host": host, "title": "File:A.png", "page": "p", "license": "CC0", "nonfree": False, "artist": ""})
    Image.new("RGB", (900, 600)).save(tmp_path / "raw.png")
    monkeypatch.setattr(fetch.H, "download", lambda item: ((tmp_path / "raw.png").read_bytes(), "png"))
    monkeypatch.setattr(sys, "argv", ["x", "File:A.png", "File:A.png", "--slug", "s", "--kind", "tela"])
    fetch.main()
    assert list(saved["images"]) == ["tela_s"] and saved["subjects"]["s"]["images"] == 1
    assert (tmp_path / "tela_s.png").exists()


# ---------- recortes ----------
def picture_with_hole():
    """Quadrado vermelho com miolo branco, sobre branco.

    Returns:
        Image: A imagem.
    """
    image = Image.new("RGB", (200, 200), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((50, 50, 150, 150), fill=(220, 0, 0))
    draw.rectangle((85, 85, 115, 115), fill="white")
    return image


def test_remove_background_modes():
    """Os dois modos apagam o fundo e recortam no objeto."""
    remover = load("scripts/remove_background.py")
    flat = remover.remove_background(picture_with_hole())
    assert 95 <= flat.width <= 110 and flat.getpixel((20, 20))[3] > 240
    color = remover.remove_background(picture_with_hole(), "color")
    assert color.width > 2.5 * flat.width
    # Pela distância de cor, o miolo branco também some
    assert flat.getpixel((flat.width // 2, flat.height // 2))[3] < 15


def test_crop_background_keeps_inner_area():
    """O miolo da mesma cor do fundo não toca a borda, então fica."""
    pytest.importorskip("scipy")
    output = load("template/scripts/crop_background.py").crop_background(picture_with_hole())
    assert output.getpixel((output.width // 2, output.height // 2))[3] > 240
    assert 95 <= output.width <= 110


def test_face_square_stays_inside():
    """O recorte nunca sai da foto."""
    square = load("template/scripts/crop_face.py").face_square
    assert square(1000, 800) == pytest.approx((100, 0, 800))
    left, top, side = square(1000, 800, (900, 700, 100, 100))
    assert left + side == 1000 and top + side == 800 and side == 260


def test_publish_assets(tmp_path, monkeypatch):
    """Só vai o que é novo e não foi gerado por script."""
    publisher = load("template/scripts/publish_assets.py")
    library = tmp_path / publisher.LIBRARY
    library.mkdir(parents=True)
    images = tmp_path / "v/animacao/src/images"
    images.mkdir(parents=True)
    for name in ("logo_a.png", "ic-b.svg", "placeholder1.png", "c-mono.svg", "velha.png"):
        (images / name).write_text("novo")
    (library / "velha.png").write_text("antiga")
    assert publisher.find_library(images) == library
    assert publisher.publish(images, library) == 1
    assert (library / "logo_a.png").exists() and (library / "velha.png").read_text() == "antiga"
    assert publisher.find_library("/") is None


# ---------- sfx, progresso, shell ----------
def test_sfx_mapping_and_schedule():
    """Som por tipo de evento, sem repetir o mesmo som colado."""
    sfx = load("scripts/sfx/make_sfx_track.py")
    assert sfx.sound_for("end") == ("hit", 0.35)
    assert sfx.sound_for("b_x-in")[1] < sfx.sound_for("x-in")[1]
    assert sfx.sound_for("x-i2")[0] == "tick" and sfx.sound_for("x-g1")[0] == "pop" and sfx.sound_for("x-out")[0] == "whoosh"
    assert sfx.sound_for("x-zzz") is None
    assert [item[0] for item in sfx.schedule([("a-g1", 1.0), ("a-g2", 1.05), ("a-g3", 1.3)])] == [1.0, 1.3]


@needs_ffmpeg
def test_sfx_track_script(tmp_path):
    """A trilha tem a duração do vídeo mais 1 s."""
    plan = write_json(tmp_path / "plan.json", {"duration": 3, "events": [["a-in", 0.5], ["end", 2]]})
    run_script("scripts/sfx/make_sfx_track.py", "--plan", plan, "--out", tmp_path / "o/s.wav")
    assert media.duration_of(tmp_path / "o/s.wav") == pytest.approx(4, abs=0.05)
    assert [item["sound"] for item in read_json(tmp_path / "o/s_events.json")] == ["whoosh", "hit"]


@needs_ffmpeg
def test_synth_sfx(tmp_path):
    """Gera os quatro sons."""
    run_script("scripts/sfx/synth_sfx.sh", tmp_path)
    assert sorted(path.stem for path in tmp_path.iterdir()) == ["hit", "pop", "tick", "whoosh"]


@needs_ffmpeg
def test_alternative_overlay_keeps_alpha(tmp_path):
    """O plano B preserva a transparência; formato desconhecido é erro."""
    source = tmp_path / "o.mov"
    ffmpeg("-f", "lavfi", "-i", "color=red@0.5:s=320x180:d=0.2,format=rgba", "-c:v", "qtrle", source)
    result = run_script("scripts/capcut/alternative_overlay.sh", source, "png")
    assert media.probe(result.stdout.strip(), "stream=pix_fmt") == "rgba"
    assert run_script("scripts/capcut/alternative_overlay.sh", source, "gif", check=False).returncode == 2


def test_progress(tmp_path):
    """Barra e percentuais de arquivo e de log."""
    progress = load("scripts/progress.py")
    assert progress.format_duration(3725) == "1:02:05"
    assert progress.bar(0.5, 4) == "██░░" and progress.bar(9, 2) == "██"
    (tmp_path / "a.bin").write_bytes(bytes(1048576))
    assert "50.0%" in run_script("scripts/progress.py", "file", tmp_path / "a.bin", "--total-mb", 2, "--once").stdout
    (tmp_path / "a.log").write_text("10%\n42 %")
    assert "42.0%" in run_script("scripts/progress.py", "log", tmp_path / "a.log", "--once").stdout
    assert "0.0%" in run_script("scripts/progress.py", "frames", tmp_path / "nada.mov", "--total", 10, "--once").stdout


# ---------- remotion ----------
def test_remotion_runs():
    """Trechos vizinhos se emendam; buraco vira filler; o filler recomeça no limite."""
    parts = load("template/remotion/scripts/assemble.py")
    assert parts.parse_counts(["5", "2x10"]) == [5, 10, 10]
    segments = [(0, 9, "a"), (15, 19, "b")]
    assert parts.frame_runs(5, 18, segments, "F") == [["a", 5, 10], ["F", 0, 5], ["b", 0, 3]]
    assert len(parts.frame_runs(100, 100 + parts.FILLER_FRAMES + 1, [], "F")) == 2
    assert "inpoint 0.000000" in parts.concat_list([["a", 0, 3]])


@needs_ffmpeg
def test_remotion_assemble(tmp_path):
    """Monta as partes com a quantidade exata de quadros."""
    for name, frames in (("seg_0_9.mov", 10), ("filler.mov", 990)):
        ffmpeg("-f", "lavfi", "-i", "color=red:s=64x36:r=30", "-frames:v", frames, "-c:v", "prores_ks", tmp_path / name)
    (tmp_path / "seg_0_9.mov.done").touch()
    run_script("template/remotion/scripts/assemble.py", tmp_path, tmp_path / "out", 8, 6, "--filler", tmp_path / "filler.mov")
    parts = load("template/remotion/scripts/assemble.py")
    assert [parts.packet_count(tmp_path / f"out/part_{index}.mov") for index in (0, 1)] == [8, 6]


@pytest.mark.skipif(not shutil.which("rsync") and not shutil.which("cp"), reason="precisa do cp")
def test_remotion_sync(tmp_path):
    """Copia motor, plano e imagens, e indexa as imagens preferindo PNG."""
    project = tmp_path / "animacao"
    write_json(project / "plan.json", {})
    write_json(project / "src/scenes/scenes.json", [])
    (project / "src/images").mkdir()
    for name in ("a.png", "a.svg", "b.jpg"):
        (project / "src/images" / name).touch()
    run_script("template/remotion/scripts/sync.sh", project, tmp_path / "work")
    assert read_json(tmp_path / "work/data/images.json") == {"a": "a.png", "b": "b.jpg"}
    assert (tmp_path / "work/src").is_dir()
