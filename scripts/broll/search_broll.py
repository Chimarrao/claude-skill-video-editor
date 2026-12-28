#!/usr/bin/env python3
"""Procura B-roll sozinho: lê a narração, descobre os assuntos, vê o que já existe e busca no YouTube o que falta.

Para cada distro, programa ou marca citada: conta quantas vezes aparece, confere se já há vídeo dela em Assets/videos ou na biblioteca
de stock e lista candidatos em 1080p de verdade no YouTube, dos mais para os menos indicados. Nada é baixado sem pedir.

Uso:
  search_broll.py <pasta do vídeo> [--text narração.txt] [--topic "linus torvalds"]... [--skip nome]... [--per-topic 4] [--min-mentions 2]
  search_broll.py <pasta do vídeo> --download 1,4,7       baixa os candidatos desses números, em 1080p

--topic acrescenta um assunto que não tem logo na base (um lugar, uma ideia). A lista fica em Assets/candidatos.json e Assets/candidatos.md.
A escolha final é olhando: título bom não garante imagem limpa, e os gates conferem o que for baixado.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Raiz da skill
SKILL_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(SKILL_ROOT / "scripts"), str(SKILL_ROOT / "template" / "webdoc_engine")]
import brand_names  # noqa: E402

# Resultados lidos por busca. Um assunto por vez: abrir páginas demais ao mesmo tempo faz o YouTube bloquear a conexão por um tempo
RESULTS, WORKERS = 15, 1
# Pausa entre uma página e outra, em segundos
PAGE_PAUSE = 1.5
# Duração aceita, em segundos: curto demais é Short, longo demais é live ou podcast
MIN_SECONDS, MAX_SECONDS = 50, 3600
# Altura mínima
MIN_HEIGHT = 1080
# Título de vídeo que costuma mostrar a tela limpa
GOOD_TITLE = re.compile(r"\b(no commentary|tour|overview|first look|hands.?on|walk.?through|install\w*|features?|gameplay|demo|preview|what'?s new|review|setup|trailer|official)\b", re.IGNORECASE)
# Título de vídeo que costuma ser gente falando, montagem ou lista
BAD_TITLE = re.compile(r"\b(podcast|reaction|reacts?|rant|drama|interview|livestream|live|why i|i quit|top \d+|\d+ best|tier list|news|explained|vs\.?|versus|#shorts?|meme|song|music|ai generated)\b", re.IGNORECASE)
# Um ano, em segundos: software muda, e tela antiga denuncia o vídeo
YEAR = 365 * 24 * 3600


def read_narration(video_dir, text_file=None):
    """Texto da narração: o arquivo dado, a transcrição do projeto ou o "* - narração.txt".

    Args:
        video_dir (Path): Pasta do vídeo.
        text_file (Optional[Path]): Arquivo escolhido.

    Returns:
        str: O texto.
    """
    candidates = [text_file] if text_file else [video_dir / "animacao" / "transcription.txt", *sorted(video_dir.glob("*narração*.txt")), *sorted(video_dir.glob("*narracao*.txt"))]
    for path in candidates:
        if path and path.is_file():
            return path.read_text(encoding="utf8")
    raise SystemExit(f"!! narração não encontrada em {video_dir}: use --text")


def find_topics(text, names, least=2):
    """Assuntos com nome próprio citados na narração.

    Args:
        text (str): A narração.
        names (dict): Nomes conhecidos, de brand_names.load_names.
        least (int): Citações mínimas.

    Returns:
        list: Dicionários com name (como foi escrito), key, mentions e versions, dos mais citados para os menos.
    """
    words = re.findall(r"[\w+]+(?:\.\d+)*", text)
    count, written = Counter(), {}
    index = 0
    while index < len(words):
        step = 1
        if words[index][:1].isupper():
            for size in range(brand_names.MAX_WORDS, 0, -1):
                piece = words[index : index + size]
                key = brand_names.compact("".join(piece))
                # O nome mais longo ganha: "Linux Mint" não conta também como "Mint"
                if len(piece) == size and key in names and key not in brand_names.GENERIC_NAMES:
                    count[key] += 1
                    written.setdefault(key, " ".join(piece))
                    step = size
                    break
        index += step
    # "Mint" sozinho é o mesmo assunto de "Linux Mint"
    for short in list(count):
        owner = next((key for key in count if key != short and short in key and names[key] == names[short]), None)
        if owner:
            count[owner] += count.pop(short)
    versions = {}
    for key, numbers in brand_names.find_versions(words, names).items():
        # Em "Linux Mint 27" a versão vem ligada a "mint": vale para todos os nomes da mesma logo
        for topic in (topic for topic in count if topic == key or names[topic] == names[key]):
            versions.setdefault(topic, set()).update(numbers)
    return [{"name": written[key], "key": key, "mentions": total, "versions": sorted(versions.get(key, ()), key=int, reverse=True)} for key, total in count.most_common() if total >= least]


def downloaded_titles(video_dir):
    """Nomes dos vídeos que já estão no projeto.

    Args:
        video_dir (Path): Pasta do vídeo.

    Returns:
        list: Os nomes, sem extensão.
    """
    folder = video_dir / "Assets" / "videos"
    return [path.stem for path in sorted(folder.glob("*")) if path.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")] if folder.is_dir() else []


def stock_titles(topic):
    """Vídeos da biblioteca de stock que servem para o assunto.

    Args:
        topic (str): O assunto.

    Returns:
        list: Os nomes; vazia se a biblioteca não existe neste computador.
    """
    try:
        from asset_store import stock_videos

        return [video["name"] for video in stock_videos.find_videos(topic)]
    except Exception:  # noqa: BLE001  (sem o banco, a busca segue só com o YouTube)
        return []


def run_downloader(*arguments):
    """Chama o yt-dlp e devolve o JSON.

    Args:
        *arguments (str): Opções.

    Returns:
        Optional[dict]: A resposta, ou None se falhou.
    """
    program = shutil.which("yt-dlp") or str(Path.home() / ".local/bin/yt-dlp")
    try:
        result = subprocess.run([program, "-J", "--no-warnings", "--socket-timeout", "15", *arguments], capture_output=True, text=True, timeout=90)
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def score(video, topic, used, now):
    """Nota de um resultado da busca e os motivos.

    Args:
        video (dict): Resultado do yt-dlp.
        topic (dict): O assunto.
        used (dict): Vídeos do canal em que cada ID já entrou.
        now (float): Hora atual, em segundos.

    Returns:
        tuple: Nota (None descarta) e motivos.
    """
    title = video.get("title") or ""
    seconds = video.get("duration") or 0
    if video.get("live_status") in ("is_live", "is_upcoming") or not MIN_SECONDS <= seconds <= MAX_SECONDS:
        return None, []
    compact_title = brand_names.compact(title)
    if topic["key"] not in compact_title and brand_names.compact(topic["name"]) not in compact_title:
        return None, []
    points, reasons = 0, []
    if GOOD_TITLE.search(title):
        points, reasons = points + 3, [*reasons, "mostra a tela"]
    if BAD_TITLE.search(title):
        points, reasons = points - 3, [*reasons, "pode ser gente falando ou comparação"]
    if topic["versions"]:
        shown = set(re.findall(r"\d+", title))
        if shown & set(topic["versions"]):
            points, reasons = points + 3, [*reasons, "versão citada na fala"]
        elif shown:
            points, reasons = points - 1, [*reasons, "outra versão"]
    if video.get("timestamp"):
        age = (now - video["timestamp"]) / YEAR
        points += 2 if age < 1 else 0 if age < 2 else -2
        reasons += ["recente"] if age < 1 else ["antigo"] if age >= 2 else []
    if (video.get("view_count") or 0) >= 5000:
        points += 1
    if video["id"] in used:
        points, reasons = points - 3, [*reasons, f"já usado em «{used[video['id']]}»"]
    return points, reasons


def used_sources():
    """Vídeos do YouTube que já entraram em outros vídeos do canal.

    Returns:
        dict: Nome do vídeo do canal por ID.
    """
    registry = SKILL_ROOT / "private" / "broll_usado.json"
    if not registry.exists():
        return {}
    return {excerpt["id"]: name for name, excerpts in json.loads(registry.read_text(encoding="utf8")).items() for excerpt in excerpts}


def search_topic(topic, taken, used, per_topic, now):
    """Melhores candidatos de um assunto, já com a resolução conferida.

    Args:
        topic (dict): O assunto.
        taken (set): IDs que já estão no projeto.
        used (dict): Vídeos do canal em que cada ID já entrou.
        per_topic (int): Quantos devolver.
        now (float): Hora atual.

    Returns:
        Optional[list]: Os candidatos, ou None se a busca falhou.
    """
    query = " ".join([topic["name"], *(topic["versions"][:1]), *([] if topic.get("manual") else ["linux" if "linux" not in topic["name"].lower() else "", "review"])]).strip()
    answer = run_downloader("--flat-playlist", f"ytsearch{RESULTS}:{re.sub(' +', ' ', query)}")
    if answer is None:
        return None
    rated = []
    for video in answer.get("entries") or []:
        points, reasons = score(video, topic, used, now)
        if points is not None and video["id"] not in taken:
            rated.append((points, video, reasons))
    rated.sort(key=lambda item: -item[0])
    found = []
    for _, video, _ in rated[: per_topic * 2]:
        if len(found) == per_topic:
            break
        # A busca não diz a resolução nem a data: abre a página de cada um dos melhores e refaz a nota
        page = run_downloader(f"https://www.youtube.com/watch?v={video['id']}")
        time.sleep(PAGE_PAUSE)
        height = max((item.get("height") or 0 for item in (page or {}).get("formats", [])), default=0)
        if page and height < MIN_HEIGHT:
            continue
        points, reasons = score({**video, "timestamp": (page or {}).get("timestamp")}, topic, used, now)
        if not page:
            # Página bloqueada não é vídeo ruim: entra na lista, avisando que falta conferir
            reasons = [*reasons, "resolução não conferida: o YouTube não abriu a página"]
        found.append({"topic": topic["name"], "id": video["id"], "title": video["title"], "channel": video.get("channel") or "", "seconds": int(video["duration"]), "height": height, "score": points, "reasons": reasons})
    return sorted(found, key=lambda item: -item["score"])[:per_topic]


def markdown(topics, candidates):
    """Lista para ler.

    Args:
        topics (list): Assuntos, com have e stock.
        candidates (list): Candidatos, na ordem dos números.

    Returns:
        str: O texto.
    """
    lines = ["# Candidatos a B-roll", ""]
    for topic in topics:
        version = f" {topic['versions'][0]}" if topic["versions"] else ""
        have = f"já tem {len(topic['have'])}" if topic["have"] else "**FALTA**"
        stock = f", {len(topic['stock'])} no stock" if topic["stock"] else ""
        lines += [f"## {topic['name']}{version} ({topic['mentions']}x na fala; {have}{stock})", ""]
        if topic.get("failed"):
            lines += ["busca falhou: rode de novo", ""]
        for number, item in enumerate(candidates, start=1):
            if item["topic"] == topic["name"]:
                lines.append(f"{number}. [{item['title']}](https://youtu.be/{item['id']}) · {item['channel']} · {item['seconds'] // 60}:{item['seconds'] % 60:02d} · {item['height'] or '?'}p · nota {item['score']}" + (f" ({', '.join(item['reasons'])})" if item["reasons"] else ""))
        lines.append("")
    return "\n".join(lines)


def download(video_dir, numbers):
    """Baixa candidatos da lista.

    Args:
        video_dir (Path): Pasta do vídeo.
        numbers (list): Números escolhidos.

    Returns:
        int: Código de saída do download.
    """
    candidates = json.loads((video_dir / "Assets" / "candidatos.json").read_text(encoding="utf8"))
    wrong = [number for number in numbers if not 1 <= number <= len(candidates)]
    if wrong:
        print(f"!! a lista vai até {len(candidates)}; não existe: {wrong}")
        return 1
    ids = " ".join(dict.fromkeys(candidates[number - 1]["id"] for number in numbers))
    return subprocess.run(["bash", str(Path(__file__).with_name("download_1080.sh")), str(video_dir / "Assets" / "videos")], env={**os.environ, "IDS": ids}).returncode


def main(arguments=None):
    """Procura ou baixa.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.

    Returns:
        int: 1 se alguma busca falhou ou nada foi achado.
    """
    parser = argparse.ArgumentParser(description="Procura B-roll para os assuntos da narração")
    parser.add_argument("video", type=Path)
    parser.add_argument("--text", type=Path)
    parser.add_argument("--topic", action="append", default=[])
    parser.add_argument("--skip", action="append", default=[])
    parser.add_argument("--per-topic", type=int, default=4)
    parser.add_argument("--min-mentions", type=int, default=2)
    parser.add_argument("--download", metavar="NÚMEROS")
    options = parser.parse_args(arguments)
    if options.download:
        return download(options.video, [int(number) for number in options.download.split(",")])
    skipped = {brand_names.compact(name) for name in options.skip}
    topics = [topic for topic in find_topics(read_narration(options.video, options.text), brand_names.load_names(SKILL_ROOT), options.min_mentions) if topic["key"] not in skipped]
    topics += [{"name": name, "key": brand_names.compact(name.split()[0]), "mentions": 0, "versions": [], "manual": True} for name in options.topic]
    titles, used = downloaded_titles(options.video), used_sources()
    taken = {title[:11] for title in titles}
    for topic in topics:
        topic["have"] = [title for title in titles if topic["key"] in brand_names.compact(title)]
        topic["stock"] = stock_titles(topic["name"])
    now = time.time()
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(lambda topic: search_topic(topic, taken, used, options.per_topic, now), topics))
    candidates, seen = [], set()
    for topic, found in zip(topics, results):
        topic["failed"] = found is None
        for item in found or []:
            if item["id"] not in seen:
                seen.add(item["id"])
                candidates.append(item)
    folder = options.video / "Assets"
    folder.mkdir(exist_ok=True)
    (folder / "candidatos.json").write_text(json.dumps(candidates, ensure_ascii=False, indent=1), encoding="utf8")
    text = markdown(topics, candidates)
    (folder / "candidatos.md").write_text(text, encoding="utf8")
    print(text)
    lacking = [topic["name"] for topic in topics if not topic["have"] and not topic["stock"]]
    print(f"{len(topics)} assuntos, {len(candidates)} candidatos · sem nenhum vídeo ainda: {', '.join(lacking) or 'nenhum'}")
    return 1 if not candidates or any(topic["failed"] for topic in topics) else 0


if __name__ == "__main__":
    sys.exit(main())
