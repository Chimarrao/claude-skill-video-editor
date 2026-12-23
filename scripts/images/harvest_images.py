#!/usr/bin/env python3
"""Colhe imagens (logos, telas, fotos, hardware) da Wikipédia/Wikimedia Commons para a biblioteca da skill.

Uso (qualquer pasta):
  python harvest_images.py                      # colhe todos os assuntos de subjects.py que ainda não foram colhidos
  python harvest_images.py --only windows_xp,beos   # só estes assuntos (slugs)
  python harvest_images.py --list                # lista os assuntos e quantas imagens cada um já tem
  python harvest_images.py --refresh slug        # recolhe um assunto do zero

Como funciona (por assunto):
  1. lê as imagens dos ARTIGOS da Wikipédia listados em `wiki` (en e pt) — onde estão as logos e capturas de tela mais relevantes
     (inclui arquivos de "uso justo" que não estão no Commons, como a logo do BeOS);
  2. complementa com a busca do Commons (`commons`), exigindo as palavras do assunto no título;
  3. classifica cada arquivo (logo / tela / foto / objeto) pelo nome, descarta ícones de interface, bandeiras e miniaturas;
  4. baixa em `images/private/originals/` (ignorada pelo git) com o nome `<tipo>_<assunto>[_n].<ext>` e grava os metadados (fonte, licença,
     autor, dimensões, proporção) em `database/image_catalog.json` (este SIM vai para o git).
Os arquivos ficam em `images/private/originals/`; o banco privado (`assets_db.py sync library`) guarda a cópia em base64.
Educado com os servidores: 1 requisição por vez, pausas e retentativa com espera crescente em caso de 429.
"""

import argparse, hashlib, html, io, json, os, re, sys, time, urllib.parse, urllib.request

# Pasta deste script
HERE = os.path.dirname(os.path.abspath(__file__))
# Raiz da skill
ROOT = os.path.dirname(os.path.dirname(HERE))
# Imagens originais colhidas
LIB = os.path.join(ROOT, "images", "private", "originals")
# Catálogo das imagens colhidas
CATALOG = os.path.join(ROOT, "database", "image_catalog.json")
# Identificação enviada aos servidores
UA = "animacao-narracao-skill/1.0 (https://github.com/Chimarrao/claude-skill-video-editor; catalogo de imagens para video educativo) python-urllib"
sys.path.insert(0, HERE)

# Palavras do nome do arquivo que indicam uma logo
LOGO_WORDS = ("logo", "wordmark", "icon", "emblem", "symbol", "badge", "mascot", "brand")
# Palavras do nome do arquivo que indicam uma tela
SCREEN_WORDS = ("screenshot", "desktop", "screen", "interface", "gui", "boot", "login", "installer", "setup", "session", "shell", "terminal")
# Palavras do nome do arquivo que indicam um objeto
OBJECT_WORDS = ("box", "packaging", "retail", "floppy", "disk", "disc", "cd-rom", "cdrom", "chip", "motherboard", "keyboard", "mouse", "monitor", "crt", "computer", "laptop", "tablet", "phone", "device", "hardware", "board", "cartridge")
# Palavras do nome do arquivo que o descartam
SKIP_WORDS = (
    "commons-logo", "wikiquote", "wiktionary", "wikibooks", "wikisource", "wikiversity", "wikinews", "wikidata", "wikimedia", "wikipedia",
    "flag_of", "flag of", "map_of", "map of", "ambox", "edit-", "ooui", "oojs", "padlock", "question_book", "symbol_", "stub", "increase", "decrease",
    "red_pog", "crystal_", "nuvola", "portal", "folder_hexagonal", "blue_pencil", "cscr", "disambig", "searchtool", "magnify", "speaker_icon",
    "text-x-", "gnome-", "emblem-", "dialog-", "document-", "office-book", "unbalanced", "merge-", "split-", "info_circle", "ambox", "check_mark",
    "lock-", "semi-protection", "pp-", "star_full", "star_empty", "bluelink", "redirect", "transparent_square", "p_vip", "loudspeaker",
)
# Menor lado aceito de cada tipo, em pixels
MIN_SIDE = dict(logo=120, tela=480, foto=360, obj=300)


def http(url, tries=4, binary=False):
    """GET com User-Agent identificável e retentativa: respeita o `Retry-After` do servidor em 429/5xx (espera crescente).

    Args:
        url (str): Endereço.
        tries (int): Tentativas.
        binary (bool): Devolve bytes em vez de texto.

    Returns:
        Union[str, bytes, None]: O conteúdo, ou None.
    """
    wait_seconds = 4.0
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            return data if binary else data.decode("utf8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                retry = e.headers.get("Retry-After")
                pause_seconds = min(float(retry), 90) if retry and retry.replace(".", "").isdigit() else wait_seconds
                print(f"   (http {e.code}; espera {pause_seconds:.0f}s) {url[:80]}", flush=True)
                time.sleep(pause_seconds)
                wait_seconds *= 2
                continue
            if e.code == 404:
                return None
            raise
        except Exception:
            time.sleep(wait_seconds)
            wait_seconds *= 2
    return None


def api(host, **params):
    """Chama a API MediaWiki e devolve o JSON (ou {}).

    Args:
        host (str): Servidor, como commons.wikimedia.org.
        **params (Any): Parâmetros da consulta.

    Returns:
        dict: A resposta.
    """
    params.update(format="json", formatversion="2")
    txt = http(f"https://{host}/w/api.php?" + urllib.parse.urlencode(params))
    time.sleep(0.5)
    try:
        return json.loads(txt) if txt else {}
    except json.JSONDecodeError:
        return {}


def plain(s):
    """Texto simples a partir de um trecho HTML dos metadados.

    Args:
        s (str): Trecho de HTML.

    Returns:
        str: O texto.
    """
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(s if s is not None else "")))).strip()


def classify(title, mime, w, h):
    """Tipo da imagem pelo nome do arquivo: logo, tela, obj, foto ou None (descartar).

    Args:
        title (str): Título.
        mime (str): Tipo do arquivo.
        w (int): Largura, em pixels.
        h (int): Altura, em pixels.

    Returns:
        Optional[str]: O tipo, ou None.
    """
    t = title.lower().replace("file:", "").replace("arquivo:", "")
    t = re.sub(r"[_\-.]+", " ", t)
    if any(x.replace("_", " ") in t for x in SKIP_WORDS):
        return None
    if mime in ("image/svg+xml",) or any(re.search(rf"\b{x}\b", t) for x in LOGO_WORDS):
        return "logo"
    if any(re.search(rf"\b{x}\b", t) for x in SCREEN_WORDS):
        return "tela"
    if any(re.search(rf"\b{x}\b", t) for x in OBJECT_WORDS):
        return "obj"
    if mime in ("image/jpeg", "image/png", "image/webp") and w and h:
        return "foto" if mime == "image/jpeg" else "tela"
    return None


def info_to_item(page, host):
    """Converte uma página 'File:' da API em um dicionário com url, tamanho, licença e autor (ou None).

    Args:
        page (dict): Página de arquivo.
        host (str): Servidor, como commons.wikimedia.org.

    Returns:
        Optional[dict]: Os dados, ou None.
    """
    ii = (page.get("imageinfo") or [None])[0]
    if not ii:
        return None
    meta = {k: plain((v or {}).get("value", "")) for k, v in (ii.get("extmetadata") or {}).items()}
    lic = meta.get("LicenseShortName") or meta.get("UsageTerms") or ""
    mime = ii.get("mime", "")
    if not mime.startswith("image/") or mime in ("image/gif", "image/vnd.djvu", "image/tiff"):
        return None
    w, h = ii.get("width") or 0, ii.get("height") or 0
    title = page.get("title", "")
    return dict(
        title=title,
        host=host,
        mime=mime,
        width=w,
        height=h,
        url=ii.get("url"),
        thumb=ii.get("thumburl"),
        page=ii.get("descriptionurl"),
        license=lic,
        nonfree=bool(re.search(r"non-free|fair use|uso justo|nonfree", lic + " " + meta.get("Restrictions", ""), re.I)),
        artist=meta.get("Artist", "")[:120],
    )


def article_images(host, title):
    """Imagens de um artigo (com url, tamanho e licença).

    Args:
        host (str): Servidor, como commons.wikimedia.org.
        title (str): Título.

    Returns:
        list: Dados de cada imagem.
    """
    out, cont = [], {}
    for _ in range(3):
        d = api(host, action="query", generator="images", titles=title, gimlimit=80, prop="imageinfo",
                iiprop="url|size|mime|extmetadata", iiurlwidth=1280, **cont)
        for p in (d.get("query", {}).get("pages") or []):
            it = info_to_item(p, host)
            if it:
                out.append(it)
        if "continue" not in d:
            break
        cont = d["continue"]
    return out


def commons_search(query, limit=25):
    """Busca arquivos de imagem no Commons.

    Args:
        query (str): Texto procurado.
        limit (int): Máximo de resultados.

    Returns:
        list: Dados de cada imagem.
    """
    d = api("commons.wikimedia.org", action="query", generator="search", gsrsearch=query + " filetype:bitmap|drawing",
            gsrnamespace=6, gsrlimit=limit, prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=1280)
    out = []
    for p in (d.get("query", {}).get("pages") or []):
        it = info_to_item(p, "commons.wikimedia.org")
        if it:
            out.append(it)
    return out


def norm_tokens(s):
    """Palavras de um texto, em minúsculas e só com letras sem acento e números.

    Args:
        s (str): O texto.

    Returns:
        list: As palavras.
    """
    return [t for t in re.split(r"[^a-z0-9]+", s.lower()) if t]


def shard_path(shard):
    """Arquivo do catálogo de um worker (colheita em paralelo: cada worker grava o seu e `--merge` junta tudo).

    Args:
        shard (Optional[str]): Identificador do processo, na colheita em paralelo.

    Returns:
        str: O caminho.
    """
    return CATALOG if not shard else CATALOG.replace(".json", f".{shard}.json")


def load_catalog(shard=None):
    """Catálogo principal; com `shard`, soma o arquivo do worker (para saber o que já foi colhido e evitar duplicatas).

    Args:
        shard (Optional[str]): Identificador do processo, na colheita em paralelo.

    Returns:
        dict: O catálogo.
    """
    cat = json.load(open(CATALOG, encoding="utf8")) if os.path.exists(CATALOG) else {"images": {}, "subjects": {}}
    if shard and os.path.exists(shard_path(shard)):
        extra = json.load(open(shard_path(shard), encoding="utf8"))
        cat["images"].update(extra["images"])
        cat["subjects"].update(extra["subjects"])
    return cat


def save_catalog(cat, shard=None, base=None):
    """Grava o catálogo. Com `shard`, grava SÓ o que este worker acrescentou em relação ao principal (`base`): nunca copia o principal
    para o arquivo do worker (isso fez o merge apagar imagens boas).

    Args:
        cat (dict): Catálogo de imagens.
        shard (Optional[str]): Identificador do processo, na colheita em paralelo.
        base (Optional[dict]): Catálogo principal, para gravar só a diferença.
    """
    os.makedirs(os.path.dirname(CATALOG), exist_ok=True)
    path = shard_path(shard)
    if shard and base is not None:
        cat = dict(
            images={k: v for k, v in cat["images"].items() if k not in base["images"]},
            subjects={k: v for k, v in cat["subjects"].items() if k not in base["subjects"] or base["subjects"][k] != v},
        )
    tmp = path + ".tmp"
    json.dump(cat, open(tmp, "w", encoding="utf8"), ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, path)


def merge_shards():
    """Junta os catálogos dos workers no principal. Duplicata por SHA-1 só é descartada se for outro NOME de arquivo (nunca apaga o arquivo de um nome já catalogado)."""
    cat = load_catalog()
    seen_keys = {v["sha1"]: k for k, v in cat["images"].items()}
    base = os.path.dirname(CATALOG)
    for f in sorted(os.listdir(base)):
        if re.match(r"image_catalog\.\d+\.json$", f):
            extra = json.load(open(os.path.join(base, f), encoding="utf8"))
            for k, v in extra["images"].items():
                if k in cat["images"]:
                    continue
                if v["sha1"] in seen_keys:
                    for g in os.listdir(LIB):
                        if g.startswith(k + ".") and k != seen_keys[v["sha1"]]:
                            os.remove(os.path.join(LIB, g))
                    continue
                seen_keys[v["sha1"]] = k
                cat["images"][k] = v
            for k, v in extra["subjects"].items():
                cat["subjects"][k] = v
            os.remove(os.path.join(base, f))
    save_catalog(cat)
    print(f"catálogo unido: {len(cat['images'])} imagens, {len(cat['subjects'])} assuntos")


def repair(shard_k=0, shard_n=1):
    """Rebaixa os arquivos que estão no catálogo mas não existem em `images/private/originals/` (por título do arquivo, em lotes de 40), conferindo o SHA-1.

    Args:
        shard_k (int): Número deste processo.
        shard_n (int): Total de processos.
    """
    cat = load_catalog()
    files = set(os.listdir(LIB)) if os.path.isdir(LIB) else set()
    missing_items = sorted(k for k, v in cat["images"].items() if v["file"] not in files)
    missing_items = missing_items[shard_k::shard_n]
    print(f"{len(missing_items)} arquivos a rebaixar (worker {shard_k}/{shard_n})", flush=True)
    os.makedirs(LIB, exist_ok=True)
    by_host = {}
    for k in missing_items:
        host, _, title = cat["images"][k]["source_key"].partition(":")
        by_host.setdefault(host, []).append((k, title))
    ok = bad_items = 0
    for host, item_rows in by_host.items():
        for i in range(0, len(item_rows), 40):
            batch_items = item_rows[i : i + 40]
            d = api(host, action="query", titles="|".join(t for _, t in batch_items), prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=1280)
            infos = {}
            for p in (d.get("query", {}).get("pages") or []):
                it = info_to_item(p, host)
                if it:
                    infos[it["title"]] = it
            for k, t in batch_items:
                v = cat["images"][k]
                it = infos.get(t)
                if not it:
                    bad_items += 1
                    print(f"   ? sem info: {t}", flush=True)
                    continue
                data, ext = download(it)
                if not data:
                    bad_items += 1
                    continue
                name = f"{k}.{v['file'].rsplit('.', 1)[1]}"
                open(os.path.join(LIB, name), "wb").write(data)
                ok += 1
                if hashlib.sha1(data).hexdigest() != v["sha1"]:
                    print(f"   ~ {name}: conteúdo mudou na fonte (SHA-1 diferente)", flush=True)
                if ok % 25 == 0:
                    print(f"   {ok} rebaixados", flush=True)
    print(f"reparo: {ok} rebaixados, {bad_items} falharam")


def aspect_class(w, h):
    """Classe de proporção para escolher a imagem certa em cada layout: tall, square, wide (até 2,2:1) ou ultrawide.

    Args:
        w (int): Largura, em pixels.
        h (int): Altura, em pixels.

    Returns:
        str: A classe.
    """
    r = w / h if h else 1
    if r < 0.85:
        return "tall"
    if r <= 1.18:
        return "square"
    return "wide" if r <= 2.2 else "ultrawide"


def download(it):
    """Baixa o arquivo (original se for raster pequeno, miniatura de 1280 px para SVG/grandes) e devolve (bytes, ext).

    Args:
        it (dict): Dados da imagem.

    Returns:
        tuple: Bytes e extensão, ou (None, None).
    """
    svg = it["mime"] == "image/svg+xml"
    big = max(it["width"], it["height"]) > 2600
    url = (it["thumb"] if (svg or big) and it["thumb"] else it["url"]).split("?")[0]
    data = http(url, binary=True)
    time.sleep(1.3)
    if not data:
        return None, None
    ext = "png" if (svg or url == it.get("thumb") and it["mime"] == "image/png") else {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}.get(it["mime"], "png")
    if url == it.get("thumb") and it["mime"] == "image/jpeg":
        ext = "jpg"
    return data, ext


def harvest(subject, cat, quotas):
    """Colhe um assunto e atualiza o catálogo; devolve quantas imagens novas gravou.

    Args:
        subject (tuple): Identificador, título e palavras-chave.
        cat (dict): Catálogo de imagens.
        quotas (dict): Máximo por tipo.

    Returns:
        int: Quantidade de imagens novas.
    """
    slug = subject["slug"]
    tokens = norm_tokens(subject.get("match") or slug.replace("_", " "))
    cands = []
    for page in subject.get("wiki", []):
        host, _, title = page.partition(":") if page[:3] in ("en:", "pt:") else ("en", ":", page)
        cands += article_images(f"{host}.wikipedia.org", title.split("#")[0])
    for q in subject.get("commons", []):
        for it in commons_search(q):
            tl = norm_tokens(it["title"])
            if all(any(tok in w for w in tl) for tok in tokens):
                cands.append(it)
    seen_t, ranked = set(), []
    for it in cands:
        if it["title"] in seen_t:
            continue
        seen_t.add(it["title"])
        kind = classify(it["title"], it["mime"], it["width"], it["height"])
        if not kind:
            continue
        if min(it["width"], it["height"]) < MIN_SIDE[kind] and it["mime"] != "image/svg+xml":
            continue
        score = (0 if it["mime"] == "image/svg+xml" else 1, -(it["width"] * it["height"]))
        if kind == "logo" and any(tok in norm_tokens(it["title"]) for tok in tokens):
            score = (-1,) + score
        ranked.append((kind, score, it))
    n_new, count = 0, {}
    for kind, _, it in sorted(ranked, key=lambda x: (x[0], x[1])):
        if count.get(kind, 0) >= quotas.get(kind, 3):
            continue
        key = f"{it['host']}:{it['title']}"
        if key in {v["source_key"] for v in cat["images"].values()}:
            count[kind] = count.get(kind, 0) + 1
            continue
        data, ext = download(it)
        if not data or len(data) < 800:
            continue
        sha = hashlib.sha1(data).hexdigest()
        if sha in {v["sha1"] for v in cat["images"].values()}:
            continue
        try:
            from PIL import Image

            im = Image.open(io.BytesIO(data))
            w, h = im.size
        except Exception:
            continue
        if min(w, h) < (MIN_SIDE[kind] if kind != "logo" else 100):
            continue
        n = sum(1 for v in cat["images"].values() if v["subject"] == slug and v["kind"] == kind) + 1
        name = f"{kind}_{slug}" + ("" if n == 1 else f"_{n}")
        os.makedirs(LIB, exist_ok=True)
        open(os.path.join(LIB, f"{name}.{ext}"), "wb").write(data)
        cat["images"][name] = dict(
            name=name, file=f"{name}.{ext}", subject=slug, kind=kind, tags=subject.get("tags", []), width=w, height=h,
            aspect=round(w / h, 3), aspect_class=aspect_class(w, h), bytes=len(data), sha1=sha, source_key=key,
            source_url=it["page"], license=it["license"], nonfree=it["nonfree"], artist=it["artist"],
        )
        count[kind] = count.get(kind, 0) + 1
        n_new += 1
        print(f"   + {name}.{ext} {w}x{h} {kind}", flush=True)
    cat["subjects"][slug] = dict(done=time.strftime("%Y-%m-%d"), images=sum(1 for v in cat["images"].values() if v["subject"] == slug))
    return n_new


def main():
    """Lê as opções e colhe, lista, junta ou conserta o catálogo."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="slugs separados por vírgula")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--refresh", help="slug a recolher do zero")
    ap.add_argument("--shard", help="K/N: este worker colhe os assuntos de índice K (mod N); use vários em paralelo e depois --merge")
    ap.add_argument("--merge", action="store_true", help="junta os catálogos dos workers")
    ap.add_argument("--repair", action="store_true", help="rebaixa arquivos do catálogo que faltam em images/private/originals/ (use com --shard K/N para paralelizar)")
    ap.add_argument("--max-logo", type=int, default=3)
    ap.add_argument("--max-tela", type=int, default=4)
    ap.add_argument("--max-foto", type=int, default=2)
    ap.add_argument("--max-obj", type=int, default=2)
    args = ap.parse_args()
    from subjects import SUBJECTS

    if args.merge:
        merge_shards()
        return
    shard = None
    k, n = 0, 1
    if args.shard:
        k, n = (int(x) for x in args.shard.split("/"))
        shard = str(k)
    if args.repair:
        repair(k, n)
        return
    base = load_catalog()
    cat = load_catalog(shard)
    if args.list:
        for s in SUBJECTS:
            print(f"{s['slug']:28} {cat['subjects'].get(s['slug'], {}).get('images', '-')}")
        return
    quotas = dict(logo=args.max_logo, tela=args.max_tela, foto=args.max_foto, obj=args.max_obj)
    only = set((args.only or args.refresh or "").split(",")) - {""}
    for pos, s in enumerate(SUBJECTS):
        if pos % n != k:
            continue
        if only and s["slug"] not in only:
            continue
        if not only and s["slug"] in cat["subjects"]:
            continue
        if args.refresh:
            for key in [key for key, v in cat["images"].items() if v["subject"] == s["slug"]]:
                for f in os.listdir(LIB):
                    if f.startswith(key + "."):
                        os.remove(os.path.join(LIB, f))
                del cat["images"][key]
        print(f"== {s['slug']}", flush=True)
        try:
            harvest(s, cat, quotas)
        except Exception as e:  # um assunto ruim não derruba a colheita
            print(f"   ! erro em {s['slug']}: {e}", flush=True)
        save_catalog(cat, shard, base)
    print(f"catálogo: {len(cat['images'])} imagens, {len(cat['subjects'])} assuntos")


if __name__ == "__main__":
    main()
