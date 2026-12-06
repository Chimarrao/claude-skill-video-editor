#!/usr/bin/env python3
"""TESTE do motor de PÁGINA WEB (peça `WebPage` + scripts/web/capture_page.mjs), sem rede nem projeto. Rode de qualquer pasta.
 W1 WebPage gera peça `center` 'webpage' com as chaves que o scene1.tsx/webPage.tsx leem    W2 texto de --find vira y/mark; texto ausente e width > 1440 são recusados
 W3 o scene1.tsx trata 'webpage' (case + transição suave por chave) e o webPage.tsx exporta webPage   W4 o capturador existe e aceita --find/--max/--dark"""

import json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "template"
tmp = Path(tempfile.mkdtemp(prefix="webpage_"))
(tmp / "src/images").mkdir(parents=True)
(tmp / "../Assets").resolve().mkdir(exist_ok=True) if False else None
(tmp / "Assets").mkdir()
from PIL import Image

Image.new("RGB", (1920, 6000), (255, 255, 255)).save(tmp / "Assets/pag.png")
json.dump(dict(url="https://exemplo.org/a", final_url="https://exemplo.org/a", title="t", css_width=1280, css_height=4000, full_height=4000, scale=1.5, marks={"Alvo": dict(x=100, y=2500, w=80, h=16)}), open(tmp / "Assets/pag.json", "w"))
json.dump(dict(duration=30.0, segments=[dict(words=[dict(word="x", start=1.0, end=1.1)], start=1.0, end=1.1, text="")]), open(tmp / "t.json", "w"))
os.environ["TRANSCRIPTION"] = str(tmp / "t.json")
os.chdir(tmp)
sys.path.insert(0, str(TEMPLATE))
import plan  # noqa: E402

ok, falhas = [], []


def teste(nome, cond, msg=""):
    (ok if cond else falhas).append(nome if cond else f"{nome}: {msg}")


def recusa(fn, *a, **k):
    try:
        fn(*a, **k)
    except SystemExit:
        return True
    return False


p = plan.WebPage("asset:pag.png", y="Alvo", mark="Alvo")
pr = p["props"]
teste("W1 peça center/webpage com as chaves do TSX", p["slot"] == "center" and p["kind"] == "webpage" and all(k in pr for k in ("img", "url", "iw", "ih", "cssW", "y", "mark", "width")))
teste("W1 dimensões e url vêm da imagem/.json", (pr["iw"], pr["ih"], pr["cssW"]) == (1920, 6000, 1280) and pr["url"] == "https://exemplo.org/a")
teste("W1 a imagem da página é copiada sem reduzir", Image.open(tmp / f"src/images/{pr['img']}.png").size == (1920, 6000))
teste("W2 y por texto rola até ele (com folga acima)", pr["y"] == 2500 - 220 and pr["mark"] == dict(x=100, y=2500, w=80, h=16))
teste("W2 mark por tupla", plan.WebPage("asset:pag.png", y=100, mark=(1, 2, 3, 4))["props"]["mark"] == dict(x=1, y=2, w=3, h=4))
teste("W2 texto ausente no .json é recusado", recusa(plan.WebPage, "asset:pag.png", mark="Inexistente"))
teste("W2 janela larga demais (zona do avatar) é recusada", recusa(plan.WebPage, "asset:pag.png", width=1500))
teste("W2 sem o .json da captura é recusado", recusa(plan.WebPage, "asset:nao_existe.png"))

tsx = (TEMPLATE / "src/scenes/scene1.tsx").read_text(encoding="utf8")
lib = (TEMPLATE / "src/lib/webPage.tsx").read_text(encoding="utf8")
teste("W3 scene1.tsx trata 'webpage' e faz a transição por chave", "case 'webpage':" in tsx and "ant.key === q.piece.key" in tsx and "export function webPage(" in lib)
teste("W3 index exporta o webPage", "webPage" in (TEMPLATE / "src/lib/index.ts").read_text(encoding="utf8"))
cap = (ROOT / "scripts/web/capture_page.mjs").read_text(encoding="utf8")
teste("W4 capturador com --find, --max e --dark", all(f in cap for f in ("'find'", "'max'", "--dark")))

print("\n".join(f"  ok    {n}" for n in ok))
if falhas:
    print("\nFALHOU:\n  - " + "\n  - ".join(falhas))
    sys.exit(1)
print(f"\nOK: {len(ok)} verificações do motor de página web passaram")
