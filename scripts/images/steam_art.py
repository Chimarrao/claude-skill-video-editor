#!/usr/bin/env python3
"""Baixa a ARTE OFICIAL de jogos da CDN pública da Steam para a biblioteca (capa vertical, banner e hero) e registra no catálogo.
O Wikimedia/Commons NÃO serve para jogos (traz fotos de pessoas/eventos): use este script para qualquer jogo à venda na Steam.
Uso: python steam_art.py slug:appid [slug:appid ...]          ex.: cyberpunk:1091500 rdr2:1174180
     python steam_art.py --search "Resident Evil Requiem"      (acha o appid pela busca da loja)
Saída: images/private/originals/obj_game_<slug>.jpg (capa 600x900 — usar como poster), images/private/originals/tela_game_<slug>.jpg (hero 1920x620, largo) e
       images/private/originals/foto_game_<slug>_banner.jpg (header 460x215) quando existirem. Uso editorial/ilustração (nonfree=True no catálogo).
Jogo fora da Steam (ex.: Alan Wake 2, só Epic): recorte um quadro do gameplay do próprio B-roll (`frame_crop.py`)."""

import hashlib, json, os, sys, time, urllib.parse, urllib.request

# Raiz da skill
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Imagens originais colhidas
LIB = os.path.join(ROOT, "images", "private", "originals")
# Catálogo das imagens colhidas
CAT = os.path.join(ROOT, "database", "image_catalog.json")
# Identificação enviada aos servidores
UA = {"User-Agent": "animacao-narracao-skill/1.0 (ilustracao editorial)"}
# Endereço das artes da loja
CDN = "https://cdn.akamai.steamstatic.com/steam/apps/{id}/{k}.jpg"


def get(url):
    """Baixa uma URL; None se falhar.

    Args:
        url (str): Endereço.

    Returns:
        Optional[bytes]: O conteúdo, ou None.
    """
    try:
        return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read()
    except Exception:
        return None


def search(term):
    """Até 5 jogos da loja para um termo: (código, nome).

    Args:
        term (str): Texto procurado.

    Returns:
        list: Pares (código, nome).
    """
    u = "https://store.steampowered.com/api/storesearch/?" + urllib.parse.urlencode(dict(term=term, cc="us", l="en"))
    d = json.loads(get(u) or b"{}")
    return [(i["id"], i["name"]) for i in d.get("items", [])[:5]]


def register(cat, name, kind, slug, src):
    """Registra no catálogo uma arte já baixada.

    Args:
        cat (dict): Catálogo de imagens.
        name (str): Nome.
        kind (str): Tipo.
        slug (str): Identificador do assunto.
        src (str): Endereço de origem.
    """
    from PIL import Image

    f = os.path.join(LIB, name)
    im = Image.open(f)
    stem = os.path.splitext(name)[0]
    cat["images"][stem] = dict(
        name=stem, file=name, width=im.width, height=im.height, aspect=round(im.width / im.height, 3), bytes=os.path.getsize(f),
        sha1=hashlib.sha1(open(f, "rb").read()).hexdigest(), kind=kind, subject="game_" + slug, tags=["jogo", slug, "steam"], license="arte oficial (uso editorial)",
        nonfree=True, quality="ok", source_key=src, source_url=src, aspect_class="tall" if im.width / im.height < 0.8 else "wide", artist="Steam",
    )


def main(args):
    """Busca o código de um jogo (--search) ou baixa a arte dos jogos pedidos.

    Args:
        args (list): Argumentos da linha de comando.
    """
    if args and args[0] == "--search":
        print(search(" ".join(args[1:])))
        return
    cat = json.load(open(CAT, encoding="utf8"))
    for a in args:
        slug, appid = a.split(":")
        got = []
        for k, name, kind in (("library_600x900", f"obj_game_{slug}.jpg", "obj"), ("library_hero", f"tela_game_{slug}.jpg", "tela"), ("header", f"foto_game_{slug}_banner.jpg", "foto")):
            data = get(CDN.format(id=appid, k=k))
            if data and len(data) > 5000:
                open(os.path.join(LIB, name), "wb").write(data)
                register(cat, name, kind, slug, f"https://store.steampowered.com/app/{appid}")
                got.append(name)
            time.sleep(0.3)
        print(slug, appid, "->", got or "NADA (fora da Steam? use frame_crop.py)")
    json.dump(cat, open(CAT, "w", encoding="utf8"), ensure_ascii=False, indent=1, sort_keys=True)


if __name__ == "__main__":
    main(sys.argv[1:])
