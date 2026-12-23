"""Descrições da IA de visão levadas do banco para os catálogos."""

from helpers import load

adopt = load("scripts/images/adopt_descriptions.py")


def make_row(name, text, file=None, width=100, height=50):
    """Linha do banco.

    Args:
        name (str): Nome.
        text (str): Descrição.
        file (Optional[str]): Arquivo; sem ele, um .png.
        width (int): Largura.
        height (int): Altura.

    Returns:
        dict: A linha.
    """
    return {"name": name, "file": file or f"bank/{name}.png", "width": width, "height": height, "tags": "azul letra", "description": text}


def test_private():
    """Só a mesma imagem recebe a descrição, e a escrita à mão é mantida."""
    images = {name: {"file": f"{name}.png", "width": 200, "height": 100, "quality": "ok", "description_by": "auto"} for name in ("a", "b", "c", "d")}
    images["d"]["description_by"] = "manual"
    rows = [make_row("a", "Letra azul."), make_row("b", "Outra", "bank/b.svg", 24, 24), make_row("c", "⚠ Não é o logo."), make_row("d", "x"), make_row("sem_catalogo", "x")]
    assert adopt.adopt_private(rows, images) == (2, ["b"])
    assert images["a"]["tags"] == ["azul", "letra"] and images["a"]["description_by"] == "grok" and "description" not in images["b"]
    assert images["c"]["quality"] == adopt.OFF_TOPIC and images["d"]["description_by"] == "manual"
    assert adopt.adopt_private(rows, images) == (0, ["b"])


def test_public():
    """Na pública, o nome é o caminho, e o aviso interno não aparece."""
    images = [{"path": "logos/x/icon.png"}, {"path": "logos/y/icon.png", "description": "igual"}]
    rows = [make_row("logos/x/icon", "⚠ Ícone x."), make_row("logos/y/icon", "igual")]
    assert adopt.adopt_public(rows, images) == 1 and images[0]["description"] == "Ícone x."
