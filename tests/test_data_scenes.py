"""Kit de dados e siglas e moldura da gravação real: o mostruário passa nos gates, os erros de uso são acusados e a versão vem da máquina filmada."""

import json
import subprocess

import pytest
from helpers import ENGINE, ROOT, ffmpeg, load, needs_ffmpeg, run_script

# Mostruário do kit, que também é o exemplo para copiar
SHOWCASE = ENGINE / "engine" / "scene_body_exemplo_dados.js"
# O que a máquina filmada informa junto com a gravação
FACTS = {"program": "htop", "version": "3.4.1-5build2", "system": "Linux Mint 27", "interface": "Cinnamon 6.8.7", "kernel": "7.0.0-48-generic"}
# Âncoras do fim da cena, iguais em todos os vídeos
FOOTER = "/* ===== rodapé obrigatório"


def has_browser():
    """True se há Chrome, node e puppeteer-core, que desenham a cena.

    Returns:
        bool: True se há.
    """
    check = 'source ./env.sh >/dev/null 2>&1; [ -x "$CHROME" ] && [ -d "$NODE_PATH/puppeteer-core" ] && command -v node'
    return subprocess.run(["bash", "-c", check], cwd=ENGINE, capture_output=True).returncode == 0


needs_browser = pytest.mark.skipif(not has_browser(), reason="precisa do Chrome e do puppeteer-core")


@pytest.fixture(scope="module")
def animation(tmp_path_factory):
    """Projeto novo, para rodar a cena como num vídeo."""
    folder = tmp_path_factory.mktemp("dados") / "Video"
    folder.mkdir()
    run_script("template/webdoc_engine/new_project.sh", folder, "Dados", SKILL_ROOT=ROOT)
    return folder / "animacao"


def check_scene(animation, body, seconds):
    """Passa uma cena pelo check.mjs.

    Args:
        animation (Path): Pasta animacao/.
        body (str): O scene_body.js.
        seconds (int): Duração do vídeo.

    Returns:
        tuple: Código de saída e o que o gate escreveu.
    """
    (animation / "engine/scene_body.js").write_text(body, encoding="utf8")
    data = {"END": seconds, "DUR": seconds + 2, "T": {}, "BLK": [], "WORDS": [], "PAGES": {}}
    (animation / "engine/data.js").write_text(f"window.D={json.dumps(data)};", encoding="utf8")
    script = f"source ./env.sh; export CHROME NODE_PATH SKILL_ROOT='{ROOT}'; python3 sync_images.py >/dev/null && cat engine/scene_head.js engine/scene_data.js engine/scene_body.js > engine/scene.js && node engine/check.mjs"
    result = subprocess.run(["bash", "-c", script], cwd=animation, capture_output=True, text=True)
    return result.returncode, result.stdout + result.stderr


@needs_browser
def test_showcase_passes_every_gate(animation):
    """As 16 cenas do mostruário: nada cortado, sobreposto, fora do centro ou atrás do avatar."""
    code, output = check_scene(animation, SHOWCASE.read_text(encoding="utf8"), 210)
    assert code == 0, output


@needs_browser
def test_short_gaps_are_glued(animation):
    """Vão curto entre duas animações some: a primeira peça fica até perto da próxima. Vão que cabe um clipe continua aberto."""
    showcase = SHOWCASE.read_text(encoding="utf8")
    footer = showcase[showcase.index(FOOTER) :]
    scenes = "cstamp('UM',1,4,200,AMB,0,60);cstamp('DOIS',6.2,9,200,AMB,0,60);"
    code, output = check_scene(animation, scenes + footer, 11)
    assert code == 1 and "TELA VAZIA" in output and "4." in output
    code, output = check_scene(animation, scenes + "glueScenes();" + footer, 11)
    assert code == 0, output


@needs_browser
def test_speech_correction_allows_one_emoji(animation):
    """A correção de fala passa nos gates; o segundo emoji grande do vídeo é recusado."""
    showcase = SHOWCASE.read_text(encoding="utf8")
    footer = showcase[showcase.index(FOOTER) :]
    one = "correction(1,5,'pwd',{icon:'icons/thumbs_up'});correction(6,9,'16 KB');"
    code, output = check_scene(animation, one + footer, 11)
    assert code == 0, output
    code, output = check_scene(animation, one + "correction(10,14,'grep',{icon:'icons/thumbs_up'});" + footer, 16)
    assert code == 1 and "só um emoji grande por vídeo" in output


@needs_browser
def test_misuse_is_reported(animation):
    """Passo sem tempo, passo com nome errado, ícone faltando, cena curta e sigla atropelada viram DROP."""
    talks = "icons:['icons/laptop','icons/globe'],labels:['A','B'],talks:[['oi','olá']]"
    body = f"""
roundTrip(1,12,{{{talks},at:{{answer1:3}}}});
roundTrip(14,25,{{{talks},at:{{chegou:16}}}});
gatekeeper(27,38,{{icons:['icons/globe'],labels:['a','b','c'],items:[['x',1]]}});
backupRestore(40,45,{{icons:['icons/laptop','icons/globe'],labels:['a','b'],files:['x'],saved:'s',lost:'p'}});
acronym(50,60,'open',[['c','Change',1,'mudar',50.5],['d','Directory',1,'pasta',50.8]]);
"""
    footer = SHOWCASE.read_text(encoding="utf8")
    code, output = check_scene(animation, body + footer[footer.index(FOOTER) :], 62)
    assert code == 1
    for message in ('passo "answer1" cedo demais', 'passo desconhecido "chegou"', "faltam ícones (pede 3)", "backup: precisa de mais", 'sigla cd: "c" cedo demais'):
        assert message in output, output


def test_captions_come_from_the_machine():
    """A versão perde a parte da distro, e dado que falta para tudo em vez de ser inventado."""
    module = load("template/webdoc_engine/frame_recording.py")
    assert module.captions(FACTS) == ("htop 3.4.1", "Rodando no Linux Mint 27", "Cinnamon 6.8.7, kernel 7.0.0-48")
    assert [module.upstream_version(text) for text in ("2:4.0.4-9ubuntu1", "1.35+dfsg-4", "1.22-1build1", "3.2.2ubuntu0.1")] == ["4.0.4", "1.35", "1.22", "3.2.2"]
    with pytest.raises(module.project.ProjectError, match="version"):
        module.captions({**FACTS, "version": ""})


@needs_ffmpeg
@needs_browser
def test_recording_goes_into_the_frame(animation):
    """1080p, o dobro do tempo, a gravação dentro da moldura e o fundo escuro em volta, sem borda clara."""
    from PIL import Image

    recording = animation.parent / "teste.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=red:s=1920x1080:r=60", "-t", 2, "-pix_fmt", "yuv420p", recording)
    recording.with_suffix(".json").write_text(json.dumps(FACTS), encoding="utf8")
    result = subprocess.run(["python3", "frame_recording.py", str(recording)], cwd=animation, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    output = animation.parent / "Assets/videos/gravacao_real_de_htop - Sistema real, htop.mp4"
    shape = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,duration", "-of", "csv=p=0", str(output)], capture_output=True, text=True).stdout.strip().split(",")
    assert shape[:2] == ["1920", "1080"] and abs(float(shape[2]) - 4) < 0.2
    ffmpeg("-ss", 3.5, "-i", output, "-frames:v", 1, animation / "quadro.png")
    picture = Image.open(animation / "quadro.png").convert("RGB")
    assert picture.getpixel((960, 460))[0] > 200 and max(picture.getpixel((205, 460))) < 60 and max(picture.getpixel((213, 41))) < 60
    # a chamada: placa na cor de destaque
    red, green, blue = picture.getpixel((225, 1030))
    assert red > 220 and 140 < green < 200 and blue < 60
    recording.with_suffix(".json").unlink()
    assert "falta teste.json" in subprocess.run(["python3", "frame_recording.py", str(recording)], cwd=animation, capture_output=True, text=True).stderr
