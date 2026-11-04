#!/usr/bin/env python3
"""Aplica descrições VISUAIS (escritas olhando a imagem) ao catálogo e ao assets.db.
Entrada: arquivo JSON {"nome_da_imagem": "descrição em pt-br", ...} (ou várias linhas `nome<TAB>descrição`).
Com `--map /tmp/desc_sheet.json` as chaves podem ser os NÚMEROS da folha de contato (describe_sheet.py).
Descrição que começa com "⚠" = a imagem NÃO combina com o assunto: a qualidade vira `check:fora-do-assunto` (se estava ok).
Uso: python describe_apply.py lote.json [--map mapa.json] [--manual]     (--manual marca description_by="manual" em vez de "visual")"""

import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import describe_auto as d  # noqa: E402

a = [x for x in sys.argv[1:] if not x.startswith("--")]
by = "manual" if "--manual" in sys.argv else "visual"
raw = open(a[0], encoding="utf8").read().strip()
if raw.startswith("{"):
    batch = json.loads(raw)
else:
    batch = dict(l.split("\t", 1) for l in raw.splitlines() if "\t" in l)
if "--map" in sys.argv:
    m = json.load(open(sys.argv[sys.argv.index("--map") + 1]))
    a = [x for x in a if x != sys.argv[sys.argv.index("--map") + 1]]
    batch = {m.get(k, k): v for k, v in batch.items()}
cat = json.load(open(d.CAT, encoding="utf8"))
n = miss = 0
for name, desc in batch.items():
    e = cat["images"].get(name)
    if not e:
        miss += 1
        continue
    e["description"], e["description_by"] = desc.strip(), by
    if e["description"].startswith("⚠") and (e.get("quality") or "ok") == "ok":
        e["quality"] = "check:fora-do-assunto"
    n += 1
json.dump(cat, open(d.CAT, "w", encoding="utf8"), ensure_ascii=False, indent=1, sort_keys=True)
print(f"{n} descrições {by} aplicadas ({miss} nomes não encontrados)")
d.sync_db(cat)
