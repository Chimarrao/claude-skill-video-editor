#!/usr/bin/env python3
"""Baixa logos de marcas do Simple Icons (CC0, SVG monocromático na cor oficial da marca) → PNG transparente 512 px na biblioteca + catálogo.
Uso: python simple_icons.py slug [slug ...]      (slug = nome no site simpleicons.org, ex.: archlinux docker rust)
     python simple_icons.py --list-file lista.txt
Grava images/private/originals/logo_si_<slug>.png (quality ok, license "CC0 (Simple Icons)"); marcas registradas continuam sendo das empresas: use como identificação editorial.
Requer rsvg-convert (brew install librsvg)."""

import hashlib, json, os, subprocess, sys, time, urllib.request

# Raiz da skill
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Imagens originais colhidas
LIB = os.path.join(ROOT, "images", "private", "originals")
# Catálogo das imagens colhidas
CAT = os.path.join(ROOT, "database", "image_catalog.json")
# Identificação enviada aos servidores
UA = {"User-Agent": "animacao-narracao-skill/1.0 (logos editoriais)"}


def fetch(slug):
    """Baixa o SVG de uma marca; None se ela não existe no Simple Icons.

    Args:
        slug (str): Nome da marca.

    Returns:
        Optional[bytes]: O SVG, ou None.
    """
    try:
        return urllib.request.urlopen(urllib.request.Request(f"https://cdn.simpleicons.org/{slug}", headers=UA), timeout=12).read()
    except Exception:
        return None


def main(slugs):
    """Baixa, converte para PNG e registra as marcas que ainda não estão no catálogo.

    Args:
        slugs (list): Nomes das marcas.
    """
    from PIL import Image

    cat = json.load(open(CAT, encoding="utf8"))
    got = miss = 0
    for slug in slugs:
        name = f"logo_si_{slug}"
        if name in cat["images"]:
            continue
        out = os.path.join(LIB, name + ".png")
        if not os.path.exists(out):  # arquivo já baixado (ex.: catálogo sobrescrito por outra colheita): só registra, sem rede
            svg = fetch(slug)
            if not svg or b"<svg" not in svg[:400]:
                miss += 1
                print("  -", slug, "(não existe no Simple Icons)", flush=True)
                continue
            tmp = os.path.join(LIB, name + ".svg.tmp")
            open(tmp, "wb").write(svg)
            r = subprocess.run(["rsvg-convert", "-w", "512", "-h", "512", "--keep-aspect-ratio", tmp, "-o", out], capture_output=True)
            os.remove(tmp)
            if r.returncode != 0 or not os.path.exists(out):
                miss += 1
                continue
            time.sleep(0.25)
        im = Image.open(out)
        cat["images"][name] = dict(
            name=name, file=name + ".png", width=im.width, height=im.height, aspect=round(im.width / im.height, 3), bytes=os.path.getsize(out),
            sha1=hashlib.sha1(open(out, "rb").read()).hexdigest(), kind="logo", subject="si_" + slug, tags=["logo", "marca", slug], license="CC0 (Simple Icons)",
            nonfree=False, quality="ok", source_key="simpleicons.org:" + slug, source_url=f"https://simpleicons.org/?q={slug}", aspect_class="square", artist="Simple Icons",
        )
        got += 1
        print("  +", name, flush=True)
        if got % 40 == 0:  # grava aos poucos: outra colheita no mesmo catálogo não perde tudo
            json.dump(cat, open(CAT, "w", encoding="utf8"), ensure_ascii=False, indent=1, sort_keys=True)
    json.dump(cat, open(CAT, "w", encoding="utf8"), ensure_ascii=False, indent=1, sort_keys=True)
    print(f"{got} logos novos, {miss} sem ícone")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--list-file":
        a = open(a[1]).read().split()
    main(a)
