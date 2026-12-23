#!/usr/bin/env python3
"""Colhe fotos de pessoas no Wikimedia Commons para a biblioteca pública, com ano, autor e licença, e de épocas diferentes.

Uso:
    harvest_people.py                          completa todas as pessoas da lista
    harvest_people.py --only linus_torvalds    só estas (separadas por vírgula)
    harvest_people.py --per-person 4           máximo por pessoa
    harvest_people.py --only ken_thompson --file "Título.jpg" --year 1973    uma foto escolhida a dedo

Só entra foto com licença livre, com o sobrenome no título do arquivo, ano conhecido e um rosto visível.
Destino: images/public/photos/people/<nome>/<ano>_<numero>.jpg. Quem já tem fotos suficientes é pulado.
Olhe cada foto nova: a recusada sai da biblioteca e o título dela vai para rejected_people_photos.txt.
"""

import argparse
import html
import io
import re
import sys
import tempfile
import time
import unicodedata
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "common")]

import image_catalog  # noqa: E402
import image_quality  # noqa: E402
from web import USER_AGENT, HttpError, request_json, ssl_context  # noqa: E402

# Endereço da API do Wikimedia Commons
API = "https://commons.wikimedia.org/w/api.php"
# Pessoa: (pasta, nome no Commons). Um nome com parênteses é o da categoria de lá
PEOPLE = (
    ("ada_lovelace", "Ada Lovelace"), ("alan_kay", "Alan Kay"), ("alan_turing", "Alan Turing"), ("anders_hejlsberg", "Anders Hejlsberg"),
    ("andrew_tanenbaum", "Andrew S. Tanenbaum"), ("andrey_breslav", "Andrey Breslav"), ("andy_rubin", "Andy Rubin"), ("bill_gates", "Bill Gates"),
    ("bjarne_stroustrup", "Bjarne Stroustrup"), ("brendan_eich", "Brendan Eich"), ("brian_kernighan", "Brian Kernighan"), ("chris_lattner", "Chris Lattner"),
    ("dennis_ritchie", "Dennis Ritchie"), ("douglas_engelbart", "Douglas Engelbart"), ("edgar_codd", "Edgar F. Codd"), ("elon_musk", "Elon Musk"),
    ("gabe_newell", "Gabe Newell"), ("grace_hopper", "Grace Hopper"), ("greg_kroah_hartman", "Greg Kroah-Hartman"), ("guido_van_rossum", "Guido van Rossum"),
    ("ian_murdock", "Ian Murdock"), ("james_gosling", "James Gosling"), ("jensen_huang", "Jensen Huang"), ("john_backus", "John Backus"),
    ("john_carmack", "John Carmack"), ("jose_valim", "José Valim"), ("ken_thompson", "Ken Thompson"), ("larry_page", "Larry Page"),
    ("lennart_poettering", "Lennart Poettering"), ("linus_torvalds", "Linus Torvalds"), ("lisa_su", "Lisa Su"), ("margaret_hamilton", "Margaret Hamilton (scientist)"),
    ("mark_shuttleworth", "Mark Shuttleworth"), ("mark_zuckerberg", "Mark Zuckerberg"), ("miguel_de_icaza", "Miguel de Icaza"), ("paul_allen", "Paul Allen"),
    ("rasmus_lerdorf", "Rasmus Lerdorf"), ("richard_stallman", "Richard Stallman"), ("rob_pike", "Rob Pike"), ("roberto_ierusalimschy", "Roberto Ierusalimschy"),
    ("sam_altman", "Sam Altman"), ("satya_nadella", "Satya Nadella"), ("sergey_brin", "Sergey Brin"), ("steve_ballmer", "Steve Ballmer"), ("steve_jobs", "Steve Jobs"),
    ("steve_wozniak", "Steve Wozniak"), ("sundar_pichai", "Sundar Pichai"), ("tim_berners_lee", "Tim Berners-Lee"), ("tim_cook", "Tim Cook"),
    ("vint_cerf", "Vint Cerf"), ("yukihiro_matsumoto", "Yukihiro Matsumoto"),
)
# Pessoas com homônimos conhecidos: só vale a categoria delas, e não a busca por nome
CATEGORY_ONLY = ("john_backus", "ken_thompson", "larry_page", "margaret_hamilton", "paul_allen")
# Fotos já vistas e recusadas, uma por linha
REJECTED_FILE = Path(__file__).with_name("rejected_people_photos.txt")
# Ano da morte: uma "foto" posterior mostra estátua, evento ou homenagem, e não a pessoa
LAST_YEARS = {
    "ada_lovelace": 1852, "alan_turing": 1954, "dennis_ritchie": 2011, "douglas_engelbart": 2013, "edgar_codd": 2003, "grace_hopper": 1992,
    "ian_murdock": 2015, "john_backus": 2007, "paul_allen": 2018, "steve_jobs": 2011,
}
# Arquivos sobre a pessoa que não são fotos dela
SKIPPED_WORDS = (
    "signature", "statue", "grave", "tomb", "book", "plaque", "house", "logo", "drawing", "caricature", "cartoon", "stamp", "mural", "painting", "graffiti", "sculpture",
    "bust", "street", "building", "slide", "badge", "letter", "wax", "costume", "cosplay", "poster", "banner", "wikiquote", "ai-generated", "ai generated", "bronze", "memorial",
)
# Começo do nome das licenças livres
FREE_LICENSE = re.compile(r"^(cc0|cc[ -]by|public domain|pd|attribution|godl|kogl|ogl|no restrictions)", re.I)
# Marcas de licença que proíbe uso comercial ou mudanças
RESTRICTED = re.compile(r"-nc|-nd|fair use|non-free", re.I)
# Um ano entre 1800 e 2039
YEAR = re.compile(r"\b(1[89]\d\d|20[0-3]\d)\b")
# Tamanho gravado (uma das larguras prontas do Wikimedia; as outras são recusadas), qualidade do JPEG e menor lado maior aceito no original
MAX_SIDE, JPEG_QUALITY, MIN_SOURCE_SIDE = 1280, 88, 600
# Altura do rosto em relação à foto: a faixa em que ele é visível sem ser só o rosto
MIN_FACE, IDEAL_FACE = 0.08, 0.35
# Anos que separam duas épocas
ERA_YEARS = 8
# Candidatas baixadas por pessoa, e pausa entre pedidos, em segundos
MAX_DOWNLOADS, PAUSE = 12, 1.0
# Esperas quando o servidor pede calma, em segundos
RETRY_WAITS = (5, 15)


@dataclass
class Photo:
    """Foto candidata.

    Attributes:
        title (str): Título do arquivo no Commons.
        url (str): Endereço da versão reduzida.
        page (str): Página de descrição.
        year (int): Ano da foto.
        license (str): Licença.
        artist (str): Autor.
        description (str): Descrição da página.
        image (Optional[PIL.Image.Image]): A foto, depois de baixada.
        content (Optional[io.BytesIO]): O JPEG que será gravado.
        score (float): Nota do enquadramento; maior é melhor.
    """

    title: str
    url: str
    page: str
    year: int
    license: str
    artist: str
    description: str
    image: Image.Image = None
    content: io.BytesIO = None
    score: float = 0.0


def plain(value):
    """Tira o HTML de um texto.

    Args:
        value (Optional[str]): Trecho de HTML.

    Returns:
        str: Texto simples, em uma linha.
    """
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value or ""))).strip()


def fold(text):
    """Prepara um texto para comparação.

    Args:
        text (str): Qualquer texto.

    Returns:
        str: Minúsculas, sem acento.
    """
    return "".join(char for char in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(char) != "Mn")


def surname_of(name):
    """Última palavra do nome, sem o que está entre parênteses.

    Args:
        name (str): Nome completo.

    Returns:
        str: Sobrenome preparado para comparação.
    """
    return fold(re.sub(r"\(.*?\)", "", name).split()[-1])


def read_year(title, date):
    """Descobre o ano de uma foto. O título vale mais, porque a data às vezes é a da digitalização.

    Args:
        title (str): Título do arquivo.
        date (str): Campo de data da página.

    Returns:
        Optional[int]: O ano, ou None.
    """
    match = YEAR.search(re.sub(r"[_\d]{9,}", " ", title)) or YEAR.search(date)
    return int(match.group(1)) if match else None


def to_photo(page, surname, known_year=None):
    """Converte a resposta do Commons em candidata.

    Args:
        page (dict): Página de arquivo.
        surname (str): Sobrenome exigido no título.
        known_year (Optional[int]): Ano, quando já se sabe.

    Returns:
        Optional[Photo]: A candidata, ou None se o arquivo não serve.
    """
    details = (page.get("imageinfo") or [{}])[0]
    fields = {name: plain(field.get("value") if isinstance(field.get("value"), str) else "") for name, field in (details.get("extmetadata") or {}).items()}
    title, license_name = page["title"].removeprefix("File:"), fields.get("LicenseShortName", "")
    folded = fold(title)
    is_photo = details.get("mime") in ("image/jpeg", "image/png") and max(details.get("width", 0), details.get("height", 0)) >= MIN_SOURCE_SIDE
    if not is_photo or surname not in folded or any(word in folded for word in SKIPPED_WORDS):
        return None
    if not FREE_LICENSE.search(license_name) or RESTRICTED.search(license_name):
        return None
    year = known_year or read_year(title, fields.get("DateTimeOriginal", ""))
    if not year:
        return None
    return Photo(title, details.get("thumburl") or details["url"], details["descriptionurl"], year, license_name, fields.get("Artist", "")[:120], fields.get("ImageDescription", "")[:200])


def query(**parameters):
    """Consulta o Commons.

    Args:
        **parameters: Parâmetros do gerador de páginas.

    Returns:
        list: Páginas de arquivos com os dados deles.
    """
    fields = {"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": MAX_SIDE, **parameters}
    time.sleep(PAUSE)
    try:
        return list(request_json(f"{API}?{urllib.parse.urlencode(fields)}").get("query", {}).get("pages", {}).values())
    except HttpError as error:
        print(f"   ! {error}")
        return []


def read_rejected():
    """Títulos das fotos que não devem voltar.

    Returns:
        set: Títulos, sem o prefixo File:.
    """
    lines = REJECTED_FILE.read_text(encoding="utf8").splitlines() if REJECTED_FILE.exists() else []
    return {line.strip() for line in lines if line.strip() and not line.startswith("#")}


def find_photos(name, use_search=True):
    """Procura fotos de uma pessoa na categoria dela e na busca.

    Args:
        name (str): Nome no Commons.
        use_search (bool): False limita à categoria.

    Returns:
        list: Candidatas sem repetição.
    """
    clean = re.sub(r"\s*\(.*?\)", "", name)
    pages = query(generator="categorymembers", gcmtitle=f"Category:{name}", gcmtype="file", gcmlimit=100)
    if use_search:
        pages += query(generator="search", gsrsearch=f'intitle:"{clean}" filetype:bitmap', gsrnamespace=6, gsrlimit=50)
    photos = {page["title"]: to_photo(page, surname_of(name)) for page in pages}
    rejected = read_rejected()
    return [photo for photo in photos.values() if photo and photo.title not in rejected]


def add_file(title, folder, year, public_dir=image_catalog.PUBLIC_DIR):
    """Inclui uma foto escolhida por quem olhou, mesmo que o rosto não seja reconhecido.

    Args:
        title (str): Título no Commons, sem o prefixo File:.
        folder (str): Pasta da pessoa.
        year (int): Ano da foto.
        public_dir (Path): Pasta da biblioteca.

    Returns:
        bool: True se ela entrou.
    """
    name, pages = dict(PEOPLE)[folder], query(titles=f"File:{title}")
    photo = to_photo(pages[0], surname_of(name), year) if pages else None
    if not photo or not download(photo):
        print(f"!! {title}: não encontrada, pequena demais ou sem licença livre")
        return False
    print(save(photo, folder, name, public_dir))
    return True


def download(photo):
    """Baixa a foto e a deixa em pé.

    Args:
        photo (Photo): A candidata; ganha a imagem.

    Returns:
        bool: True se deu certo.
    """
    for wait in (PAUSE, *RETRY_WAITS):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(photo.url, headers={"User-Agent": USER_AGENT}), timeout=60, context=ssl_context()) as response:
                photo.image = ImageOps.exif_transpose(Image.open(io.BytesIO(response.read()))).convert("RGB")
            break
        except (OSError, ValueError) as error:
            print(f"   ! {photo.title}: {error}")
            if getattr(error, "code", 0) != 429:
                return False
    else:
        return False
    photo.image.thumbnail((MAX_SIDE, MAX_SIDE))
    # a qualidade é medida no arquivo que vai ser gravado, já com as perdas do JPEG
    photo.content = io.BytesIO()
    photo.image.save(photo.content, "JPEG", quality=JPEG_QUALITY, optimize=True)
    photo.image = Image.open(photo.content).convert("RGB")
    return True


def frame_score(image):
    """Nota do enquadramento, pelos rostos de frente.

    Args:
        image (PIL.Image.Image): A foto.

    Returns:
        float: 0 sem rosto visível; perto de 1 com uma pessoa só, em bom tamanho.
    """
    gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)
    smallest = max(30, int(gray.shape[0] * MIN_FACE))
    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    faces = detector.detectMultiScale(gray, 1.1, 8, minSize=(smallest, smallest))
    if not len(faces):
        return 0.0
    height = max(face[3] for face in faces) / gray.shape[0]
    return max(0.1, 1 - abs(height - IDEAL_FACE)) / len(faces)


def choose(photos, count, taken_years=()):
    """Escolhe fotos de épocas diferentes, das melhores para as piores.

    Args:
        photos (list): Candidatas com nota.
        count (int): Quantas escolher.
        taken_years (Iterable[int]): Anos das fotos que a pessoa já tem.

    Returns:
        list: As escolhidas, em ordem de ano. Uma época só se repete quando não há outra.
    """
    chosen, years = [], list(taken_years)
    ranked = sorted((photo for photo in photos if photo.score > 0), key=lambda photo: -photo.score)
    for distance in (ERA_YEARS, 3, 1):
        for photo in ranked:
            if len(chosen) < count and photo not in chosen and all(abs(photo.year - year) >= distance for year in years):
                chosen.append(photo)
                years.append(photo.year)
    return sorted(chosen, key=lambda photo: photo.year)


def spread(photos, count):
    """Limita os downloads sem perder nenhuma época: uma foto de cada ano por vez.

    Args:
        photos (list): Candidatas.
        count (int): Máximo.

    Returns:
        list: Até count candidatas.
    """
    by_year, picked = {}, []
    for photo in photos:
        by_year.setdefault(photo.year, []).append(photo)
    while len(picked) < count and any(by_year.values()):
        years = sorted(year for year, group in by_year.items() if group)
        # das pontas para o meio: as épocas mais distantes entram primeiro
        for year in sorted(years, key=lambda year: -abs(year - sum(years) / len(years))):
            if len(picked) < count:
                picked.append(by_year[year].pop(0))
    return picked


def save(photo, folder, name, public_dir):
    """Grava a foto na biblioteca.

    Args:
        photo (Photo): A escolhida.
        folder (str): Pasta da pessoa.
        name (str): Nome da pessoa.
        public_dir (Path): Pasta da biblioteca.

    Returns:
        str: Caminho gravado.
    """
    catalog, number = image_catalog.load_catalog(public_dir), 1
    known = {image_catalog.identifier(image) for image in catalog["images"]}
    while f"photos/people/{folder}/{photo.year}_{number}" in known:
        number += 1
    target = f"photos/people/{folder}/{photo.year}_{number}"
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "photo.jpg"
        path.write_bytes(photo.content.getvalue())
        clean = re.sub(r"\s*\(.*?\)", "", name)
        image_catalog.add_image(
            path, target, public_dir, source_url=photo.page, license=photo.license, artist=photo.artist, year=photo.year,
            description=f"{clean}, {photo.year}. {photo.description or photo.title}",
        )
    return target


def harvest(folder, name, per_person, public_dir=image_catalog.PUBLIC_DIR):
    """Completa as fotos de uma pessoa.

    Args:
        folder (str): Pasta da pessoa.
        name (str): Nome no Commons.
        per_person (int): Quantas ela deve ter.
        public_dir (Path): Pasta da biblioteca.

    Returns:
        int: Quantas fotos entraram.
    """
    existing = image_catalog.folder_images(image_catalog.load_catalog(public_dir), f"photos/people/{folder}")
    if len(existing) >= per_person:
        return 0
    used = {image.get("source_url") for image in existing}
    photos = []
    for photo in spread([photo for photo in find_photos(name, folder not in CATEGORY_ONLY) if photo.page not in used and photo.year <= LAST_YEARS.get(folder, 9999)], MAX_DOWNLOADS):
        if download(photo) and image_quality.real_side(photo.image, "foto") >= image_quality.MIN_REAL_SIDE["foto"] and max(photo.image.size) >= image_quality.MIN_SIDE:
            photo.score = frame_score(photo.image)
            photos.append(photo)
    chosen = choose(photos, per_person - len(existing), [image["year"] for image in existing if image.get("year")])
    for photo in chosen:
        save(photo, folder, name, public_dir)
    print(f"{folder}: {len(chosen)} nova(s) {[photo.year for photo in chosen]} de {len(photos)} candidatas", flush=True)
    return len(chosen)


def main(arguments=None):
    """Colhe as pessoas pedidas.

    Args:
        arguments (Optional[list]): Argumentos; None usa os do programa.

    Returns:
        int: 0, ou 2 se o tempo acabou antes do fim da lista.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", default="", help="pastas, separadas por vírgula")
    parser.add_argument("--per-person", type=int, default=4)
    parser.add_argument("--seconds", type=float, help="para depois deste tempo; rodar de novo continua")
    parser.add_argument("--file", help="título de um arquivo do Commons; exige --only com uma pessoa e --year")
    parser.add_argument("--year", type=int, help="ano da foto de --file")
    options = parser.parse_args(arguments)
    if options.file:
        return 0 if add_file(options.file, options.only, options.year) else 1
    wanted, started = set(filter(None, options.only.split(","))), time.time()
    for folder, name in PEOPLE:
        if wanted and folder not in wanted:
            continue
        if options.seconds and time.time() - started > options.seconds:
            print("tempo esgotado: rode de novo para continuar")
            return 2
        harvest(folder, name, options.per_person)
    return 0


if __name__ == "__main__":
    sys.exit(main())
