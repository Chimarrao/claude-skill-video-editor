"""Configuração e caminhos de um projeto de vídeo (pasta `<vídeo>/animacao`).

Lê `projeto.json`:
    nome        nome do vídeo e do rascunho no CapCut
    slug        nome sem espaços, usado nos arquivos gerados
    promo       peça do patrocinador ("vps", "anuncio", "hospedagem", "mencao_vps") ou null para vídeo sem propaganda
    promo_apos  frase falada logo antes da propaganda (define onde ela entra)

Os caminhos são descobertos a partir da própria pasta, então funcionam no macOS, no Linux e na máquina virtual.
"""

import json
import os
import platform
import subprocess
import sys
from pathlib import Path

# Pasta `animacao/` do vídeo (onde este arquivo está)
ANIMATION_DIR = Path(__file__).resolve().parent
# Pasta do vídeo
VIDEO_DIR = ANIMATION_DIR.parent
# Caminho da skill a partir de qualquer pasta acima do vídeo
SKILL_RELATIVE = Path(".claude") / "skills" / "animacao-narracao"
# Extensões de vídeo aceitas em Assets/videos
VIDEO_EXTENSIONS = (".mp4", ".mkv", ".webm", ".mov")


class ProjectError(Exception):
    """Projeto incompleto ou mal configurado; a mensagem diz o que falta."""


def load_config(animation_dir=ANIMATION_DIR):
    """Lê e valida o `projeto.json` da pasta.

    Args:
        animation_dir (Path): Pasta animacao/.

    Returns:
        dict: As opções.
    """
    # Arquivo de configuração criado pelo new_project.sh
    config_path = Path(animation_dir) / "projeto.json"
    if not config_path.exists():
        raise ProjectError("falta projeto.json (criar com new_project.sh)")
    config = json.loads(config_path.read_text(encoding="utf8"))
    missing = [key for key in ("nome", "slug") if not config.get(key)]
    if missing:
        raise ProjectError(f"projeto.json sem: {', '.join(missing)}")
    return config


def _config_module():
    """Leitor do config.json, que mora na skill.

    Returns:
        module: O módulo channel_config.
    """
    folder = str(skill_root() / "scripts" / "common")
    if folder not in sys.path:
        sys.path.append(folder)
    import channel_config

    return channel_config


def channel_config():
    """Preferências do canal para este vídeo (animacao/config.json, ou o da skill).

    Returns:
        dict: As opções, já conferidas.
    """
    module = _config_module()
    try:
        return module.load(ANIMATION_DIR)
    except module.ConfigError as error:
        raise ProjectError(f"config.json com problema\n{error}") from error


def ending_seconds():
    """Segundos finais da narração cobertos pela vinheta.

    Returns:
        float: A antecedência do config.json, ou 0 com a vinheta desligada ou sem o pacote de marca, que é onde ela mora.
    """
    config = channel_config()
    ending = config["montagem"]["vinheta_final"]
    return float(ending["antecedencia"]) if ending["usar"] and has_brand_pack() else 0.0


def has_brand_pack():
    """True se o pacote de marca do config.json existe.

    Returns:
        bool: True se existe.
    """
    return _config_module().has_brand_pack(channel_config(), ANIMATION_DIR)


def brand_options():
    """Música, vinheta, avatar e pacote de marca, no formato da receita do CapCut.

    Returns:
        dict: As opções.
    """
    return _config_module().brand_options(channel_config(), ANIMATION_DIR)


def config_path(text):
    """Caminho citado no config.json: absoluto, da pasta do vídeo ou da skill.

    Args:
        text (str): O caminho escrito.

    Returns:
        Path: O caminho.
    """
    return _config_module().resolve_path(text, ANIMATION_DIR)


def skill_root(start=ANIMATION_DIR):
    """Pasta da skill: variável SKILL_ROOT ou a primeira encontrada subindo a partir de `start`.

    Args:
        start (Path): Pasta de partida.

    Returns:
        Path: A pasta.
    """
    if os.environ.get("SKILL_ROOT"):
        return Path(os.environ["SKILL_ROOT"])
    for folder in (Path(start), *Path(start).parents):
        if (folder / SKILL_RELATIVE).is_dir():
            return folder / SKILL_RELATIVE
        # Rodando de dentro da própria skill (testes)
        if (folder / "SKILL.md").exists():
            return folder
    raise ProjectError("skill não encontrada: defina SKILL_ROOT")


def capcut_drafts_dir():
    """Pasta dos rascunhos do CapCut: variável CAPCUT_DRAFTS_DIR, pasta montada na VM ou a pasta padrão do macOS.

    Returns:
        Path: A pasta.
    """
    if os.environ.get("CAPCUT_DRAFTS_DIR"):
        return Path(os.environ["CAPCUT_DRAFTS_DIR"])
    # Na máquina virtual a pasta do Mac aparece montada em ~/mnt
    mounted = Path.home() / "mnt" / "com.lveditor.draft"
    if mounted.is_dir():
        return mounted
    if platform.system() == "Darwin":
        return Path.home() / "Movies" / "CapCut" / "User Data" / "Projects" / "com.lveditor.draft"
    raise ProjectError("o CapCut não existe neste sistema: defina CAPCUT_DRAFTS_DIR ou exporte para o Kdenlive")


def promo_files(piece, root=None):
    """Arquivos prontos da propaganda (vídeo mudo, áudio, efeitos e eventos). Dicionário vazio se não há propaganda.

    Args:
        piece (Optional[str]): Peça do patrocinador.
        root (Path): Pasta da skill.

    Returns:
        dict: Arquivo por papel.
    """
    if not piece:
        return {}
    # Pasta do patrocinador fica ao lado das pastas dos vídeos; caminho absoluto no config.json também serve
    sponsor_dir = Path(root or skill_root().parents[2]) / Path(channel_config()["montagem"]["propaganda"]["pasta"]).expanduser()
    ready_dir = sponsor_dir / "pronto"
    # O anúncio usa um nome de áudio diferente das outras peças
    if piece == "anuncio":
        audio_name = "audio_anuncio_patrocinador.wav"
    elif piece.startswith("mencao"):
        audio_name = f"audio_{piece}.wav"
    else:
        audio_name = f"audio_promo_{piece}.wav"
    return {
        "video": ready_dir / f"promo_{piece}_mudo.mp4",
        "audio": ready_dir / audio_name,
        "sfx": ready_dir / f"sfx_promo_{piece}.wav",
        "events": sponsor_dir / "edicao" / piece / "animacao" / "ev.json",
    }


def media_duration(path):
    """Duração em segundos de um arquivo de áudio ou vídeo (ffprobe).

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        float: Segundos.
    """
    command = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
    return float(subprocess.check_output(command))


def video_height(path):
    """Altura em pixels da primeira trilha de vídeo (ffprobe).

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        int: Pixels.
    """
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=height", "-of", "csv=p=0", str(path)]
    return int(subprocess.check_output(command).split()[0])


def find_source(video_id, videos_dir=VIDEO_DIR / "Assets" / "videos"):
    """Arquivo de B-roll cujo nome começa com o ID do YouTube. Erro claro se não existir.

    Args:
        video_id (str): Identificador do vídeo no YouTube.
        videos_dir (Path): Pasta dos vídeos.

    Returns:
        Path: O arquivo.
    """
    for path in sorted(Path(videos_dir).glob("*")):
        if path.name.startswith(video_id) and path.suffix.lower() in VIDEO_EXTENSIONS:
            return path
    raise ProjectError(f"fonte não encontrada em Assets/videos: {video_id}")


def read_json(path, default=None):
    """Lê um JSON; devolve `default` se o arquivo não existe.

    Args:
        path (Path): Caminho do arquivo.
        default (Any): Valor usado quando nada é encontrado.

    Returns:
        Any: O conteúdo.
    """
    path = Path(path)
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else default


def write_json(path, data, indent=None):
    """Grava um JSON em UTF-8, por arquivo temporário, para nunca deixar um arquivo pela metade.

    Args:
        path (Path): Caminho do arquivo.
        data (Any): Conteúdo a gravar.
        indent (Optional[int]): Recuo do JSON.
    """
    path = Path(path)
    temporary = path.with_name(path.name + ".part")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=indent), encoding="utf8")
    os.replace(temporary, path)


def run_cli(main):
    """Executa `main` e transforma ProjectError em mensagem curta com código de saída 1.

    Args:
        main (Callable): Função principal do script.
    """
    try:
        sys.exit(main())
    except ProjectError as error:
        print(f"!! {error}")
        sys.exit(1)
