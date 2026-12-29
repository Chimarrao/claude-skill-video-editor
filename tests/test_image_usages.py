"""O painel avisa em quais vídeos uma imagem é usada, nos projetos antigos e nos feitos com o motor webdoc."""

import ast
from pathlib import Path

# Raiz da skill
ROOT = Path(__file__).resolve().parents[1]
# Arquivo do painel com as rotas de imagens
SOURCE = ROOT / "admin" / "backend" / "app" / "images.py"


def load_functions(*names):
    """Carrega só as funções pedidas, sem importar o painel (que precisa do fastapi).

    Args:
        names (str): Nomes das funções.

    Returns:
        dict: As funções, por nome.
    """
    tree = ast.parse(SOURCE.read_text(encoding="utf8"))
    tree.body = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    space = {"Path": Path}
    exec(compile(tree, str(SOURCE), "exec"), space)
    return space


def test_finds_projects_of_both_engines(tmp_path):
    """Acha o plan_data.py e o scene_body.js, em pasta direta e em subpasta, e devolve a pasta do vídeo."""
    files = ["Antigo/animacao/plan_data.py", "Postados/Velho/animacao/plan_data.py", "Novo/animacao/engine/scene_body.js", "Postados/Webdoc/animacao/engine/scene_body.js"]
    for name in files:
        path = tmp_path / name
        path.parent.mkdir(parents=True)
        path.write_text("'logo_debian'", encoding="utf8")
    space = load_functions("_project_sources", "_project_folder")
    found = {space["_project_folder"](path).relative_to(tmp_path).as_posix() for path in space["_project_sources"](tmp_path)}
    assert found == {"Antigo", "Postados/Velho", "Novo", "Postados/Webdoc"}
