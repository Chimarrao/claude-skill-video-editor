#!/usr/bin/env python3
"""Descrição automática (1ª passada) de TODAS as imagens do catálogo: campo `description` (pt-br) + `description_by` ("auto" | "visual" | "manual").
Monta o texto a partir do que a fonte já diz (nome do arquivo na Wikipédia/Commons, assunto, tipo, autor). A 2ª passada (VISUAL: eu olho a imagem
e escrevo o que é) usa scripts/images/describe_apply.py e marca `description_by = "visual"`; descrições "visual"/"manual" NUNCA são sobrescritas.
Uso: python describe_auto.py [--force-auto]      (--force-auto recalcula também as "auto"; grava o catálogo e a coluna `description` do assets.db)"""

import json, os, re, sqlite3, sys, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CAT = os.path.join(ROOT, "database", "image_catalog.json")
DB = os.path.join(ROOT, "database", "assets.db")
SUBJ = os.path.join(ROOT, "scripts", "images", "subjects.py")
KIND = dict(logo="Logo", tela="Captura de tela", foto="Foto", obj="Objeto/produto (foto de estúdio ou caixa)")


def wiki_titles():
    out = {}
    for m in re.finditer(r'^\s*\("([a-z0-9_]+)",\s*"((?:[^"\\]|\\.)*)",', open(SUBJ, encoding="utf8").read(), re.M):
        out[m.group(1)] = m.group(2)
    return out


def clean_title(source_key):
    """'commons.wikimedia.org:File:Foo_Bar baz.png' → 'Foo Bar baz'."""
    if not source_key or "File:" not in source_key:
        return ""
    t = urllib.parse.unquote(source_key.split("File:", 1)[1])
    t = re.sub(r"\.(png|jpe?g|svg|webp|gif|tiff?|xcf|bmp)$", "", t, flags=re.I)
    t = t.replace("_", " ").strip()
    return re.sub(r"\s+", " ", t)[:140]


def describe(name, e, titles):
    kind = e.get("kind")
    subj = e.get("subject") or ""
    sk = e.get("source_key") or ""
    nice = titles.get(subj) or subj.replace("_", " ")
    if sk.startswith("simpleicons.org:"):
        return f"Logo da marca {sk.split(':', 1)[1]} (Simple Icons, ícone monocromático na cor oficial)."
    if sk.startswith("github.com/microsoft/fluentui-emoji"):
        return f"Emoji 3D (Fluent Emoji): {sk.split(': ', 1)[-1]}."
    t = clean_title(sk)
    if kind == "logo":
        return f"Logo/ícone de {nice}" + (f" (arquivo: {t})." if t else ".")
    if kind == "tela":
        if e.get("tags") and "frame" in e.get("tags", []):
            return f"Quadro extraído de vídeo sobre {nice}."
        return f"Captura de tela — {t} (assunto: {nice})." if t else f"Captura de tela (assunto: {nice})."
    if kind == "foto":
        return f"Foto — {t} (assunto: {nice})." if t else f"Foto (assunto: {nice})."
    if kind == "obj":
        return f"Objeto/produto — {t} (assunto: {nice})." if t else f"Objeto/produto (assunto: {nice})."
    return f"Imagem de {nice}."


def main(force=False):
    cat = json.load(open(CAT, encoding="utf8"))
    titles = wiki_titles()
    n = 0
    for name, e in cat["images"].items():
        by = e.get("description_by")
        if e.get("description") and (by in ("visual", "manual") or (by == "auto" and not force)):
            continue
        e["description"] = describe(name, e, titles)
        e["description_by"] = "auto"
        n += 1
    json.dump(cat, open(CAT, "w", encoding="utf8"), ensure_ascii=False, indent=1, sort_keys=True)
    print(f"{n} descrições automáticas gravadas no catálogo")
    sync_db(cat)


def sync_db(cat):
    """Copia description/description_by do catálogo para o assets.db (cria as colunas se faltarem)."""
    if not os.path.exists(DB):
        return
    c = sqlite3.connect(DB, timeout=60)
    cols = {r[1] for r in c.execute("PRAGMA table_info(assets)")}
    for col in ("description", "description_by"):
        if col not in cols:
            c.execute(f"ALTER TABLE assets ADD COLUMN {col} TEXT")
    rows = [(e.get("description"), e.get("description_by"), n) for n, e in cat["images"].items() if e.get("description")]
    c.executemany("UPDATE assets SET description=?, description_by=? WHERE name=?", rows)
    c.commit()
    c.close()
    print(f"banco atualizado: {len(rows)} linhas")


if __name__ == "__main__":
    main("--force-auto" in sys.argv)
