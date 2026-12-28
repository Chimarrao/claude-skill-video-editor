"""Ponta a ponta: um vídeo pequeno, do zero ao projeto do CapCut, com o config.json trocado no meio do caminho.

Demora alguns minutos e precisa do Chrome, então só roda quando pedido:
    E2E=1 scripts/run_tests.sh -n 0 -k end_to_end
Com E2E_DIR=<pasta> o projeto montado fica guardado, e dá para repetir um teste sem começar de novo.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from helpers import ROOT, ffmpeg, make_tone, read_json, run_script, write_json

pytestmark = pytest.mark.skipif(os.environ.get("E2E") != "1", reason="demorado: rode com E2E=1")
# Duração da narração de teste, em segundos, e intervalo entre as palavras
SECONDS, WORD_STEP = 24, 0.4
# Segundos por chamada do assemble.sh e tentativas até desistir
CALL_BUDGET, MAX_CALLS = 120, 6
# Cena mínima: uma bolha com logo e um selo na cor de destaque
SCENE = """
bub(640,250,ph('fedora'),'Fedora',t('a_um'),t('a_dois'),'#fff',{s:230});
cstamp('SELO DE TESTE',t('a_tres'),t('a_quatro'),330,AMB,0,60);
"""


class Video:
    """Projeto de teste e os comandos que se usam nele."""

    def __init__(self, folder):
        """Guarda os caminhos.

        Args:
            folder (Path): Pasta do vídeo.
        """
        self.folder, self.animation, self.drafts = folder, folder / "animacao", folder.parent / "rascunhos"

    def create(self):
        """Cria o projeto com narração, transcrição, âncoras, cena e um B-roll que se mexe e não tem texto."""
        make_tone(self.folder / "pronto.wav", SECONDS)
        run_script("template/webdoc_engine/new_project.sh", self.folder, "Teste", SKILL_ROOT=ROOT)
        ffmpeg("-f", "lavfi", "-i", "mandelbrot=s=1920x1080:r=30:end_scale=0.02:end_pts=1800", "-t", 60, "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-crf", 18, self.folder / "Assets/videos/teste_mandel.mp4")
        names = {5: "um", 11: "dois", 22: "tres", 28: "quatro"}
        words = [{"w": f"âncora{names[index]}" if index in names else f"palavra{index}", "s": round(index * WORD_STEP, 2), "e": round(index * WORD_STEP + 0.3, 2)} for index in range(int(SECONDS / WORD_STEP) - 1)]
        # A transcrição de verdade é outro assunto: aqui ela já vem pronta
        self.python("import os, sys, transcribe, project; sys.path.insert(0, str(project.skill_root() / 'scripts' / 'common')); from speech_model import pick_local_model; transcribe.prepare(pick_local_model(os.environ.get('WHISPER_MODEL')))")
        write_json(self.animation / "transcription.json", {"language": "pt", "segments": [{"start": 0, "end": SECONDS, "text": "", "words": words}]})
        (self.animation / "chunks/online.ok").touch()
        (self.animation / "anchors.txt").write_text("".join(f"a_{name}=âncora{name}\n" for name in names.values()), encoding="utf8")
        blocks = (self.animation / "blocks.py").read_text(encoding="utf8")
        blocks = re.sub(r"(?m)^SRC=\{\}", "SRC={'M':'teste_mandel'}", blocks)
        blocks = re.sub(r"(?m)^HINTS=\[\]", "HINTS=[('a_dois','M',3)]", blocks)
        blocks = re.sub(r"(?m)^TRANSITIONS=\[\]", "TRANSITIONS=[('a_dois','terminal'),('a_tres','bloco')]", blocks)
        (self.animation / "blocks.py").write_text(blocks, encoding="utf8")
        scene = (self.animation / "engine/scene_body.js").read_text(encoding="utf8")
        assert "/* ===== rodapé obrigatório" in scene
        (self.animation / "engine/scene_body.js").write_text(scene.replace("/* ===== rodapé obrigatório", SCENE + "/* ===== rodapé obrigatório"), encoding="utf8")

    @property
    def environment(self):
        """Variáveis dos comandos.

        Returns:
            dict: O ambiente.
        """
        return {**os.environ, "SKILL_ROOT": str(ROOT), "CAPCUT_DRAFTS_DIR": str(self.drafts), "CAPCUT_TEST": "1", "SC": "1", "BROLL_REGISTRY": str(self.folder.parent / "usado.json")}

    def python(self, code):
        """Roda um trecho de Python com os módulos do projeto.

        Args:
            code (str): O código.
        """
        subprocess.run(["python3", "-c", code], cwd=self.animation, env=self.environment, check=True, capture_output=True)

    def configure(self, **changes):
        """Grava o config.json do vídeo: o da skill com as mudanças dadas.

        Args:
            **changes (Any): Valor por caminho, com __ no lugar do ponto.
        """
        config = read_json(ROOT / "config.json")
        for name, value in changes.items():
            *groups, option = name.split("__")
            level = config
            for group in groups:
                level = level[group]
            level[option] = value
        write_json(self.animation / "config.json", config)

    def assemble(self):
        """Roda o assemble.sh até acabar, aprovando a revisão visual quando ele pede.

        Returns:
            tuple: Código de saída e tudo que ele escreveu.
        """
        output = ""
        self.drafts.mkdir(exist_ok=True)
        (self.animation / ".rascunho_liberado").touch()
        for _ in range(MAX_CALLS):
            result = subprocess.run(["bash", "assemble.sh", str(CALL_BUDGET)], cwd=self.animation, env=self.environment, capture_output=True, text=True)
            output += result.stdout + result.stderr
            if "OLHAR as folhas" in result.stdout:
                subprocess.run(["python3", "gate_burned_text.py", "--approve", "all"], cwd=self.animation, env=self.environment, check=True, capture_output=True)
            elif result.returncode != 2:
                return result.returncode, output
        return 2, output

    def stamps(self, pattern):
        """Data de gravação dos arquivos, para saber quais foram refeitos.

        Args:
            pattern (str): Padrão dentro de ov/.

        Returns:
            dict: Data por nome.
        """
        return {path.name: path.stat().st_mtime_ns for path in (self.animation / "ov").glob(pattern)}

    def draft(self):
        """Rascunho montado.

        Returns:
            dict: O JSON do CapCut.
        """
        return read_json(self.drafts / self.folder.name / "draft_info.json")

    def track(self, name):
        """Segmentos de uma trilha.

        Args:
            name (str): Nome da trilha.

        Returns:
            list: Os segmentos; vazia se a trilha não existe.
        """
        return next((track["segments"] for track in self.draft()["tracks"] if track["name"] == name), [])

    def files(self, name):
        """Arquivos usados numa trilha.

        Args:
            name (str): Nome da trilha.

        Returns:
            list: Os nomes, em ordem.
        """
        paths = {material["id"]: material["path"] for material in self.draft()["materials"]["videos"]}
        return [paths[segment["material_id"]].rsplit("/", 1)[-1] for segment in self.track(name)]

    def colors_in_window(self, index):
        """Cores fortes de uma janela renderizada, no meio dela.

        Args:
            index (int): Número da janela.

        Returns:
            set: Cores RGB arredondadas em passos de 16.
        """
        window = self.animation / "ov" / f"w{index:03d}.mov"
        command = ["ffmpeg", "-v", "error", "-ss", "1", "-i", str(window), "-frames:v", "1", "-vf", "scale=640:360:flags=neighbor", "-pix_fmt", "rgba", "-f", "rawvideo", "-"]
        raw = subprocess.run(command, capture_output=True, check=True).stdout
        return {tuple(round(value / 16) for value in raw[at : at + 3]) for at in range(0, len(raw), 4) if raw[at + 3] > 250}


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    """Vídeo de teste já montado com a configuração padrão."""
    if subprocess.run(["pgrep", "-x", "CapCut"], capture_output=True).returncode == 0:
        pytest.skip("feche o CapCut: ele não deixa montar projeto enquanto está aberto")
    kept = os.environ.get("E2E_DIR")
    base = Path(kept) if kept else tmp_path_factory.mktemp("e2e")
    project = Video(base / "Video de Teste")
    if not (base / "montado").exists():
        # Interrompido no meio da montagem, continua de onde parou: o assemble.sh é retomável
        if not (base / "criado").exists():
            shutil.rmtree(project.folder, ignore_errors=True)
            project.folder.mkdir(parents=True)
            project.create()
            (base / "criado").touch()
        code, output = project.assemble()
        assert code == 0, output[-3000:]
        (base / "montado").touch()
    return project


def test_default_video(video):
    """Do zero ao rascunho: trilhas certas, B-roll a 2x e avatar presente; repetir não refaz nada."""
    video.configure()
    code, output = video.assemble()
    assert code == 0 and "GATE RASCUNHO: ok" in output, output[-3000:]
    assert {segment["speed"] for segment in video.track("clips")} == {2.0}
    assert video.track("avatar") and video.track("animacao") and video.track("filler")
    assert ["diagonal" in name for name in video.files("transicoes")] == [True], "a segunda está perto demais da primeira"
    assert not any(track["type"] == "text" for track in video.draft()["tracks"])
    assert read_json(video.animation / "rascunho_original.json")["tracks"] == video.draft()["tracks"]
    assert [len(excerpts) for excerpts in read_json(video.folder.parent / "usado.json").values()] == [len(video.track("clips"))]
    before = {**video.stamps("w*.mov"), **video.stamps("avatar*")}
    assert video.assemble()[0] == 0 and {**video.stamps("w*.mov"), **video.stamps("avatar*")} == before


def test_highlight_color_redraws_the_animation(video):
    """Cor de destaque nova: as janelas são refeitas e a cor aparece nelas."""
    video.configure()
    assert video.assemble()[0] == 0
    before = video.stamps("w*.mov")
    video.configure(visual__cores__destaque="#20c0f0")
    code, output = video.assemble()
    assert code == 0, output[-3000:]
    after = video.stamps("w*.mov")
    assert set(after) == set(before) and all(after[name] != before[name] for name in before)
    colors = video.colors_in_window(len(after) - 1)
    assert (2, 12, 15) in colors and (16, 11, 0) not in colors


def test_avatar_change_keeps_the_animation(video):
    """Mudar o avatar e o fundo refaz só os dois."""
    video.configure()
    assert video.assemble()[0] == 0
    windows, avatar = video.stamps("w*.mov"), video.stamps("avatar*")
    video.configure(visual__avatar__canto="inferior_esquerdo", visual__fundo__cor_base="#200020")
    code, output = video.assemble()
    assert code == 0, output[-3000:]
    assert video.stamps("w*.mov") == windows and video.stamps("avatar*") != avatar


def test_footage_and_assembly_options(video):
    """Velocidade, vinheta, avatar, música e Kdenlive do config.json chegam ao projeto montado."""
    music = video.folder / "musica.wav"
    make_tone(music, 10)
    video.configure(
        broll__velocidade=1.0, montagem__vinheta_final__usar=False, montagem__musica__arquivo=str(music), montagem__musica__volume=0.2,
        montagem__kdenlive__exportar=True, montagem__transicoes__intervalo_minimo=2, montagem__transicoes__bloco__tipo="empurrar", visual__avatar__mostrar=False,
    )
    code, output = video.assemble()
    assert code == 0, output[-3000:]
    assert {segment["speed"] for segment in video.track("clips")} == {1.0}
    assert not video.track("final") and not video.track("avatar")
    assert [name.split("_")[1] for name in video.files("transicoes")] == ["terminal", "empurrar"]
    assert abs(video.draft()["duration"] / 1e6 - SECONDS) < 0.1
    if (ROOT / "private/brand_pack/pack.json").exists():
        assert len(video.track("music")) == 3 and {segment["volume"] for segment in video.track("music")} == {0.2}
    assert list((video.drafts / video.folder.name).glob("*.kdenlive"))


def test_without_a_brand_pack(video):
    """Quem não tem o pacote de marca ainda recebe voz, B-roll, animação e avatar."""
    video.configure(montagem__pacote_de_marca__pasta="nao_existe")
    code, output = video.assemble()
    assert code == 0 and "GATE RASCUNHO: ok" in output, output[-3000:]
    assert video.track("avatar") and video.track("clips") and not video.track("final") and not video.track("music")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"visual__fontes__titulos": {"familia": "Fonte Que Nao Existe"}}, "titulos (Fonte Que Nao Existe)"),
        ({"broll__velocidad": 3}, "seria 'velocidade'"),
        ({"visual__avatar__imagem": "sumiu.png"}, "arquivo não encontrado"),
    ],
)
def test_mistakes_stop_the_assembly(video, change, message):
    """Erro na configuração para a montagem com a explicação, e consertar volta ao normal."""
    video.configure(**change)
    code, output = video.assemble()
    assert code == 1 and message in output, output[-3000:]
    video.configure()
    assert video.assemble()[0] == 0
