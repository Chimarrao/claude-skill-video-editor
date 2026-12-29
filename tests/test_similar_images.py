"""Imagens parecidas: o mesmo desenho em outro tamanho continua, e cor diferente não entra."""

import json
from pathlib import Path

from PIL import Image, ImageDraw

from helpers import load

similar = load("scripts/images/similar_images.py")


def logo(color, size=(96, 96)):
    """Círculo de uma cor sobre fundo transparente.

    Args:
        color (tuple): RGBA.
        size (tuple): Largura e altura.

    Returns:
        Image.Image: A imagem.
    """
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((12, 12, size[0] - 12, size[1] - 12), fill=color)
    return image


def scene():
    """Desenho com formas grandes, para o hash sobreviver a tamanho e corte.

    Returns:
        Image.Image: A imagem.
    """
    image = Image.new("RGB", (160, 120), (24, 48, 92))
    draw = ImageDraw.Draw(image)
    draw.rectangle((12, 16, 78, 96), fill=(210, 48, 36))
    draw.ellipse((86, 18, 148, 100), fill=(36, 170, 70))
    draw.polygon([(24, 108), (80, 36), (140, 112)], fill=(230, 196, 40))
    return image


def save(folder, name, image, kind="PNG"):
    """Grava uma imagem de teste.

    Args:
        folder (Path): Pasta.
        name (str): Arquivo.
        image (Image.Image): A imagem.
        kind (str): Formato do Pillow.

    Returns:
        Path: O arquivo.
    """
    path = Path(folder) / name
    image.save(path, kind)
    return path


def test_transparent_logo_keeps_its_own_color():
    """O fundo neutro não puxa a cor do desenho para o cinza."""
    white = similar.signature_of(logo((255, 255, 255, 255)))
    black = similar.signature_of(logo((0, 0, 0, 255)))
    assert white["color"][0] > 240
    assert black["color"][0] < 15


def test_white_and_black_logos_are_not_similar():
    """Logo branco e logo preto não formam par, nem no rigor solto."""
    gap = similar.measure(similar.signature_of(logo((255, 255, 255, 255))), similar.signature_of(logo((0, 0, 0, 255))))
    assert gap["color"] > 200
    assert not similar.passes(gap, "solto")


def test_recolored_logo_is_not_similar():
    """A mesma forma em outra cor não entra: o dhash sozinho aproximaria as duas."""
    gap = similar.measure(similar.signature_of(logo((220, 30, 30, 255))), similar.signature_of(logo((30, 40, 220, 255))))
    assert gap["shape"] <= similar.RIGOR["solto"]["shape"]
    assert gap["color"] > similar.RIGOR["solto"]["color"]
    assert not similar.passes(gap, "solto")


def test_resize_recompress_and_small_crop_stay_similar():
    """Outro tamanho e um corte pequeno cabem no rigoroso. Jpeg forte cabe no normal: o artefato muda o recorte."""
    base = scene()
    original = similar.signature_of(base)
    resized = similar.signature_of(base.resize((80, 60), Image.LANCZOS))
    assert similar.passes(similar.measure(original, resized), "rigoroso")
    jpeg = base.copy()
    path = Path("/tmp") / "similar-scene.jpg"
    jpeg.save(path, "JPEG", quality=40)
    recompressed = similar.signature_of(Image.open(path))
    gap = similar.measure(original, recompressed)
    assert gap["shape"] > similar.RIGOR["rigoroso"]["shape"]
    assert similar.passes(gap, "normal")
    cropped = similar.signature_of(base.crop((8, 6, 152, 114)))
    assert similar.passes(similar.measure(original, cropped), "rigoroso")


def test_same_sha_is_not_a_similar_pair():
    """O mesmo sha1 é duplicata, e não entra na lista de parecidas."""
    signature = similar.signature_of(scene())
    records = [
        {"name": "a", "sha": "1", **signature},
        {"name": "b", "sha": "1", **signature},
        {"name": "c", "sha": "2", **signature},
    ]
    pairs = similar.candidate_pairs(records)
    assert {tuple(sorted((pair["a"], pair["b"]))) for pair in pairs} == {("a", "c"), ("b", "c")}


def test_dismissed_pair_leaves_the_group(tmp_path):
    """Um par marcado como diferente não volta, mesmo que o resto do grupo fique."""
    pairs = [
        {"a": "a", "b": "b", "sha": ["1", "2"], "shape": 1, "color": 1, "aspect": 0},
        {"a": "b", "b": "c", "sha": ["2", "3"], "shape": 1, "color": 1, "aspect": 0},
    ]
    assert [group["names"] for group in similar.groups_from(pairs, "rigoroso")] == [["a", "b", "c"]]
    left = similar.groups_from(pairs, "rigoroso", {similar.pair_key("1", "2")})
    assert [group["names"] for group in left] == [["b", "c"]]
    assert not (tmp_path / "nada").exists()


def test_suggest_keep_prefers_use_then_quality_then_size():
    """A sugestão prefere a imagem usada, depois a qualidade ok, depois a maior."""
    used = {"name": "usada", "width": 100, "height": 100, "quality": "ok", "usages": ["video"]}
    big = {"name": "grande", "width": 1000, "height": 1000, "quality": "ok", "usages": []}
    low = {"name": "fraca", "width": 2000, "height": 2000, "quality": "low", "usages": []}
    assert similar.suggest_keep([big, used, low]) == "usada"
    assert similar.suggest_keep([low, {"name": "ok", "width": 400, "height": 400, "quality": "ok", "usages": []}]) == "ok"
    assert similar.suggest_keep([{"name": "media", "width": 500, "height": 500, "quality": "ok", "usages": []}, big]) == "grande"


def test_scan_reuses_the_sha_cache_and_writes_atomically(tmp_path):
    """A segunda busca não relê a imagem, e não deixa arquivo temporário."""
    folder = tmp_path / "lib"
    folder.mkdir()
    save(folder, "um.png", scene())
    save(folder, "dois.png", scene().resize((80, 60), Image.LANCZOS))
    catalog = {"images": {"um": {"file": "um.png", "sha1": "aaa"}, "dois": {"file": "dois.png", "sha1": "bbb"}}}
    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(json.dumps(catalog), encoding="utf8")
    cache, out = tmp_path / "cache.json", tmp_path / "out.json"
    first = similar.scan(catalog_path, folder, cache, out)
    assert first["scanned"] == 2 and first["cached"] == 0 and len(first["pairs"]) == 1
    second = similar.scan(catalog_path, folder, cache, out)
    assert second["cached"] == 2 and not (tmp_path / "out.json.tmp").exists() and not (tmp_path / "cache.json.tmp").exists()
