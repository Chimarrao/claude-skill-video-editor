"""De qual vídeo veio cada arquivo recortado, para o crédito e a conferência do assunto valerem também para ele."""

import project

# {nome do arquivo novo, sem extensão: ID do vídeo original}
ORIGINS_FILE = project.VIDEO_DIR / "Assets" / "origens.json"


def original_id(video_id):
    """ID do vídeo original de uma fonte.

    Args:
        video_id (str): ID, ou nome de um arquivo recortado.

    Returns:
        str: O ID original; o próprio valor quando não é recorte.
    """
    return project.read_json(ORIGINS_FILE, {}).get(video_id, video_id)


def register(name, video_id):
    """Anota a origem de um arquivo recortado.

    Args:
        name (str): Nome do arquivo novo, sem extensão.
        video_id (str): ID da fonte de onde ele saiu.
    """
    known = project.read_json(ORIGINS_FILE, {})
    known[name] = known.get(video_id, video_id)
    project.write_json(ORIGINS_FILE, known, indent=1)
