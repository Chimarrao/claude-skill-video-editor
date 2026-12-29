#!/usr/bin/env python3
"""Acha imagens parecidas que não são o mesmo arquivo: outro tamanho, outra compressão, um corte pequeno ou outro formato.

Junta o dhash da curadoria com a cor média do desenho. Logo branco e logo preto não entram no mesmo grupo, nem duas cores do mesmo desenho.
Não apaga nada. Uso: python similar_images.py
"""

import argparse
import importlib.util
import json
import os
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

# Raiz da skill, de onde saem o catálogo e os originais
ROOT = Path(__file__).resolve().parents[2]
# Catálogo das imagens colhidas
CATALOG = ROOT / "database" / "image_catalog.json"
# Imagens originais
LIBRARY = ROOT / "images" / "private" / "originals"
# Hashes por sha1, fora do git, para a segunda busca não reler as imagens
CACHE = ROOT / "admin" / "data" / "similar-cache.json"
# Pares encontrados, no rigor mais solto; o painel filtra o resto
REPORT = ROOT / "admin" / "data" / "similar.json"
# Sobe quando a conta do hash muda, para o cache antigo ser ignorado
CACHE_VERSION = 2
# Fundo cinza médio: logo branco e logo preto continuam visíveis
NEUTRAL = (128, 128, 128, 255)
# Lado máximo usado na conta; o dhash reduz de novo para 9×8
HASH_SIDE = 160
# Alfa mínimo para o pixel contar como desenho, e não como fundo
INK_ALPHA = 40
# Quantas imagens entram em cada bloco da comparação
BLOCK = 200
# Forma (0–64), cor (0–441) e proporção (0–1). Os três precisam passar.
# Rigoroso baixo de propósito: 95 e 98, e a mesma marca em outra cor, não podem entrar.
RIGOR = {
    "rigoroso": {"shape": 3, "color": 18, "aspect": 0.2},
    "normal": {"shape": 8, "color": 20, "aspect": 0.35},
    "solto": {"shape": 13, "color": 48, "aspect": 0.55},
}

_dhash = None


def difference_hash(image):
    """O dhash da curadoria, carregado do script que já o calcula.

    Args:
        image (Image.Image): A imagem.

    Returns:
        numpy.ndarray: Os 64 bits.
    """
    global _dhash
    if _dhash is None:
        spec = importlib.util.spec_from_file_location("curate_images_hash", Path(__file__).with_name("curate_images.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _dhash = module.dhash
    return _dhash(image)


def vertical_hash(image):
    """O mesmo dhash, nas diferenças de uma linha para a outra.

    Args:
        image (Image.Image): A imagem já sobre o fundo neutro.

    Returns:
        numpy.ndarray: Os 64 bits.
    """
    return difference_hash(image.transpose(Image.TRANSPOSE))


def hex_of(bits):
    """64 bits viram 16 caracteres hexadecimais.

    Args:
        bits (numpy.ndarray): Os bits.

    Returns:
        str: O hexadecimal.
    """
    return np.packbits(np.asarray(bits, dtype=np.uint8)).tobytes().hex()


def hamming(left, right):
    """Bits diferentes entre dois hashes.

    Args:
        left (str): Hash em hexadecimal.
        right (str): O outro.

    Returns:
        int: A distância.
    """
    raw = bytes(a ^ b for a, b in zip(bytes.fromhex(left), bytes.fromhex(right), strict=True))
    return int(np.unpackbits(np.frombuffer(raw, dtype=np.uint8)).sum())


def content_crop(image):
    """Recorta o desenho. A margem vazia, preta ou transparente, não entra no hash.

    Args:
        image (Image.Image): A imagem em RGBA.

    Returns:
        Image.Image: O recorte, ou a imagem inteira quando o desenho ocupa quase tudo.
    """
    pixels = np.asarray(image)
    alpha = pixels[:, :, 3]
    if float((alpha < 250).mean()) > 0.02:
        mask = alpha >= INK_ALPHA
    else:
        rgb = pixels[:, :, :3].astype(np.int16)
        mask = np.abs(rgb - rgb[0, 0]).sum(axis=2) > 36
    if mask.mean() < 0.01 or mask.mean() > 0.9:
        return image
    ys, xs = np.nonzero(mask)
    pad = max(1, int(min(image.size) * 0.02))
    box = (max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad), min(image.width, int(xs.max()) + 1 + pad), min(image.height, int(ys.max()) + 1 + pad))
    if box[2] - box[0] < 8 or box[3] - box[1] < 8:
        return image
    return image.crop(box)


def ink_color(image):
    """Cor média dos pixels que são desenho. O fundo transparente não entra na conta.

    Args:
        image (Image.Image): A imagem em RGBA.

    Returns:
        numpy.ndarray: R, G e B de 0 a 255.
    """
    pixels = np.asarray(image)
    visible = pixels[:, :, 3] >= INK_ALPHA
    if visible.mean() < 0.02:
        rgb = pixels[:, :, :3].astype(np.int16)
        visible = np.abs(rgb - NEUTRAL[0]).sum(axis=2) >= 36
    if not visible.any():
        visible = np.ones(pixels.shape[:2], dtype=bool)
    return pixels[:, :, :3][visible].astype(np.float32).mean(axis=0)


def signature_of(image):
    """Forma (dois dhash) e cor de uma imagem, sobre o fundo neutro.

    Args:
        image (Image.Image): A imagem aberta.

    Returns:
        dict: dh, dv, color e aspect. None se ela for pequena demais.
    """
    image = ImageOps.exif_transpose(image) or image
    image = image.convert("RGBA")
    if image.width < 2 or image.height < 2:
        return None
    image = content_crop(image)
    width, height = image.size
    sample = image.copy()
    sample.thumbnail((HASH_SIDE, HASH_SIDE), Image.LANCZOS)
    plate = Image.new("RGBA", sample.size, NEUTRAL)
    plate.alpha_composite(sample)
    gray = plate.convert("RGB")
    color = ink_color(sample)
    return {
        "dh": hex_of(difference_hash(gray)),
        "dv": hex_of(vertical_hash(gray)),
        "color": [round(float(channel), 1) for channel in color],
        "aspect": round(width / height, 4),
    }


def signature_from_path(path):
    """Abre um arquivo e calcula a assinatura. Arquivo ilegível vira None.

    Args:
        path (Path): O arquivo.

    Returns:
        dict: A assinatura, ou None.
    """
    try:
        with Image.open(path) as image:
            image.seek(0)
            image.load()
            return signature_of(image)
    except Exception:
        return None


def measure(left, right):
    """Distâncias de forma, cor e proporção entre duas assinaturas.

    Args:
        left (dict): Uma assinatura.
        right (dict): A outra.

    Returns:
        dict: shape, color e aspect.
    """
    shape = max(hamming(left["dh"], right["dh"]), hamming(left["dv"], right["dv"]))
    color = float(np.linalg.norm(np.subtract(left["color"], right["color"])))
    aspect = abs(left["aspect"] - right["aspect"]) / max(left["aspect"], right["aspect"], 1e-6)
    return {"shape": int(shape), "color": round(color, 2), "aspect": round(aspect, 4)}


def passes(distance, rigor):
    """Diz se a distância cabe no rigor escolhido.

    Args:
        distance (dict): shape, color e aspect.
        rigor (str): rigoroso, normal ou solto.

    Returns:
        bool: True se os três limites passam.
    """
    limits = RIGOR[rigor]
    return distance["shape"] <= limits["shape"] and distance["color"] <= limits["color"] and distance["aspect"] <= limits["aspect"]


def pair_key(first, second):
    """Chave estável de um par, para a lista do que não é similar.

    Args:
        first (str): Um sha1.
        second (str): O outro.

    Returns:
        str: Os dois em ordem, separados por |.
    """
    return "|".join(sorted((first, second)))


def unpack_rows(values):
    """Hexadecimais de 64 bits viram uma matriz de bits.

    Args:
        values (list): Um hash por imagem.

    Returns:
        numpy.ndarray: Uma linha de 64 bits por imagem.
    """
    raw = bytes.fromhex("".join(values))
    return np.unpackbits(np.frombuffer(raw, dtype=np.uint8)).reshape(len(values), -1)


def candidate_pairs(records):
    """Pares dentro do rigor mais solto. A comparação é em blocos, não um a um em Python.

    Args:
        records (list): Assinaturas, com name, sha, dh, dv, color e aspect.

    Returns:
        list: Pares com as distâncias e os sha1.
    """
    count = len(records)
    if count < 2:
        return []
    horizontal = unpack_rows([item["dh"] for item in records])
    vertical = unpack_rows([item["dv"] for item in records])
    colors = np.array([item["color"] for item in records], dtype=np.float32)
    aspects = np.array([item["aspect"] for item in records], dtype=np.float32)
    loose = RIGOR["solto"]
    found = []
    for start in range(0, count, BLOCK):
        stop = min(count, start + BLOCK)
        shape = np.maximum(
            (horizontal[start:stop, None, :] != horizontal[None, :, :]).sum(axis=2),
            (vertical[start:stop, None, :] != vertical[None, :, :]).sum(axis=2),
        )
        for row in range(stop - start):
            index = start + row
            close = np.flatnonzero(shape[row, index + 1 :] <= loose["shape"])
            for offset in close.tolist():
                other = index + 1 + offset
                if records[index]["sha"] == records[other]["sha"]:
                    continue
                color = float(np.linalg.norm(colors[index] - colors[other]))
                if color > loose["color"]:
                    continue
                aspect = abs(float(aspects[index] - aspects[other])) / max(float(aspects[index]), float(aspects[other]), 1e-6)
                if aspect > loose["aspect"]:
                    continue
                found.append({
                    "a": records[index]["name"],
                    "b": records[other]["name"],
                    "sha": [records[index]["sha"], records[other]["sha"]],
                    "shape": int(shape[row, other]),
                    "color": round(color, 2),
                    "aspect": round(aspect, 4),
                })
        print(f"comparando {stop}/{count}", flush=True)
    return found


class UnionFind:
    """Liga os nomes que ficam no mesmo grupo."""

    def __init__(self):
        """Começa sem nenhum nome."""
        self.parent = {}

    def find(self, name):
        """Acha o representante do grupo.

        Args:
            name (str): Nome.

        Returns:
            str: O representante.
        """
        self.parent.setdefault(name, name)
        while self.parent[name] != name:
            self.parent[name] = self.parent[self.parent[name]]
            name = self.parent[name]
        return name

    def union(self, left, right):
        """Põe os dois nomes no mesmo grupo.

        Args:
            left (str): Um nome.
            right (str): O outro.
        """
        self.parent[self.find(left)] = self.find(right)


def groups_from(pairs, rigor, dismissed=()):
    """Monta os grupos com os pares que passam no rigor e não foram recusados.

    Args:
        pairs (list): Pares gravados pela busca.
        rigor (str): rigoroso, normal ou solto.
        dismissed (Iterable): Chaves de pares que a pessoa marcou como diferentes.

    Returns:
        list: Cada grupo tem names e pairs.
    """
    refused = set(dismissed)
    accepted = []
    for pair in pairs:
        sha = pair.get("sha") or []
        if len(sha) == 2 and pair_key(sha[0], sha[1]) in refused:
            continue
        if passes(pair, rigor):
            accepted.append(pair)
    groups = UnionFind()
    for pair in accepted:
        groups.union(pair["a"], pair["b"])
    buckets = {}
    for pair in accepted:
        bucket = buckets.setdefault(groups.find(pair["a"]), {"names": set(), "pairs": []})
        bucket["names"].update((pair["a"], pair["b"]))
        bucket["pairs"].append([pair["a"], pair["b"]])
    out = [{"names": sorted(bucket["names"]), "pairs": bucket["pairs"]} for bucket in buckets.values() if len(bucket["names"]) > 1]
    out.sort(key=lambda group: (-len(group["names"]), group["names"]))
    return out


def suggest_keep(items):
    """Sugere qual imagem manter: a usada num projeto, com qualidade ok e maior resolução.

    Args:
        items (list): Cada uma com name, width, height, quality e usages.

    Returns:
        str: O nome sugerido, ou vazio.
    """
    if not items:
        return ""

    def rank(item):
        """Ordena pelo uso, pela qualidade e pelo tamanho.

        Args:
            item (dict): Uma imagem.

        Returns:
            tuple: A chave, da mais importante para a menor.
        """
        quality = str(item.get("quality") or "ok").split(":")[0]
        return (1 if item.get("usages") else 0, {"ok": 2, "check": 1}.get(quality, 0), int(item.get("width") or 0) * int(item.get("height") or 0))

    return max(items, key=rank)["name"]


def write_json(path, data):
    """Grava o JSON de uma vez, trocando o arquivo só no final.

    Args:
        path (str): Destino.
        data (dict): Conteúdo.
    """
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_suffix(file.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    os.replace(temporary, file)


def load_cache(path):
    """Lê o cache de hashes, ou um vazio se ele não existir ou for de outra versão.

    Args:
        path (str): Arquivo do cache.

    Returns:
        dict: Assinatura por sha1.
    """
    file = Path(path)
    if not file.is_file():
        return {}
    try:
        data = json.loads(file.read_text(encoding="utf8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if data.get("version") != CACHE_VERSION:
        return {}
    return data.get("items") or {}


def save_cache(path, items):
    """Grava o cache de hashes.

    Args:
        path (str): Arquivo do cache.
        items (dict): Assinatura por sha1.
    """
    write_json(path, {"version": CACHE_VERSION, "items": items})


def scan(catalog_path, library, cache_path, out_path):
    """Lê o catálogo, reaproveita o cache e grava os pares do rigor solto.

    Args:
        catalog_path (str): image_catalog.json.
        library (str): Pasta dos originais.
        cache_path (str): Cache por sha1.
        out_path (str): Onde gravar os pares.

    Returns:
        dict: O relatório gravado.
    """
    catalog = json.loads(Path(catalog_path).read_text(encoding="utf8"))
    cache = load_cache(cache_path)
    records, skipped, reused = [], [], 0
    images = catalog.get("images") or {}
    total = len(images)
    started = time.time()
    for index, (name, entry) in enumerate(sorted(images.items()), start=1):
        path = Path(library) / (entry.get("file") or "")
        sha = entry.get("sha1") or ""
        if not sha or not path.is_file():
            skipped.append(name)
            continue
        signature = cache.get(sha)
        if signature:
            reused += 1
        else:
            signature = signature_from_path(path)
            if signature is None:
                skipped.append(name)
                continue
            cache[sha] = signature
            if len(cache) % 50 == 0:
                save_cache(cache_path, cache)
        records.append({"name": name, "sha": sha, **signature})
        if index % 200 == 0 or index == total:
            print(f"{index}/{total} imagens, {reused} do cache", flush=True)
    save_cache(cache_path, cache)
    print(f"comparando {len(records)} hashes", flush=True)
    pairs = candidate_pairs(records)
    report = {
        "built": time.time(),
        "seconds": round(time.time() - started, 1),
        "scanned": len(records),
        "cached": reused,
        "skipped": len(skipped),
        "pairs": pairs,
    }
    write_json(out_path, report)
    print(f"{len(pairs)} pares no rigor solto, em {report['seconds']} s", flush=True)
    return report


def main():
    """Procura as imagens parecidas da biblioteca e grava o resultado. Não apaga nada."""
    parser = argparse.ArgumentParser(description="Agrupa imagens parecidas sem apagar nada.")
    parser.add_argument("--catalog", default=str(CATALOG))
    parser.add_argument("--library", default=str(LIBRARY))
    parser.add_argument("--cache", default=str(CACHE))
    parser.add_argument("--out", default=str(REPORT))
    args = parser.parse_args()
    scan(args.catalog, args.library, args.cache, args.out)


if __name__ == "__main__":
    main()
