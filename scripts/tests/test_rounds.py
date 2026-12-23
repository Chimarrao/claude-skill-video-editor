#!/usr/bin/env python3
"""TESTE das peças do tipo "Webdoc com rounds" (DSL do plan.py + fonte TS), sem rede nem projeto. Rode de qualquer pasta.
 R1 Side/Round/Duel/Verdict/Bars/Profile/ProfileRow/ScoreStrip geram peças `center` com as chaves que o scene1.tsx lê    R2 limites de texto são recusados (chips, título, resultado, traços)
 R3 o scene1.tsx tem um `case` para cada `kind` novo e o rounds.tsx exporta as funções usadas                         R4 nenhuma peça nova mexe nos tipos antigos (kinds antigos intactos)"""

import os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "template"
tmp = Path(tempfile.mkdtemp(prefix="rounds_"))
(tmp / "src/images").mkdir(parents=True)
from PIL import Image

for n, (w, h) in dict(logo_a=(200, 200), logo_b=(300, 150)).items():
    Image.new("RGBA", (w, h), (255, 0, 0, 255)).save(tmp / f"src/images/{n}.png")
import json

json.dump(dict(duration=30.0, segments=[dict(words=[dict(word="x", start=1.0, end=1.1)], start=1.0, end=1.1, text="")]), open(tmp / "t.json", "w"))
os.environ["TRANSCRIPTION"] = str(tmp / "t.json")
os.chdir(tmp)
sys.path.insert(0, str(TEMPLATE))
import plan  # noqa: E402

ok, failures = [], []


def check(project_name, cond, msg=""):
    """Anota o resultado de uma verificação.

    Args:
        project_name (str): Nome da verificação.
        cond (bool): Condição que precisa ser verdadeira.
        msg (str): Explicação mostrada quando falha.
    """
    (ok if cond else failures).append(project_name if cond else f"{project_name}: {msg}")


A = plan.Side("Cinnamon", "logo_a", "#ff7b3a", ["um", "dois"])
B = plan.Side("XFCE", "logo_b", "#3fa3ff", ["três"])
piece_list = dict(
    round=plan.Round(1, "Batalha Visual", A, B, "Look & Feel"),
    duel=plan.Duel(A, B, "A"),
    verdict=plan.Verdict("ROUND 1", "EMPATE", "#ccc", "gosto pessoal"),
    bars=plan.Bars("RAM", [("XFCE", 600, "~600 MB", "#3fa3ff", "logo_a"), ("Cinnamon", 950, "~900 MB", "#ff7b3a", "logo_b")], "MB"),
    profile=plan.Profile(1, "Iniciante", ["a", "b"], "Cinnamon", "#ff7b3a", "logo_a"),
)
piece_list["profiles"] = plan.ProfileRow([piece_list["profile"]])
piece_list["fps"] = plan.FpsChart("RX 580", A, B, [("Jogo 1", 12, 24, "2×"), ("Jogo 2", None, 60)], hw="1080p", avg=(30.0, 42.0))
piece_list["scorestrip"] = plan.ScoreStrip([("Visual", "EMPATE", "#ccc")])
check("R1 todas as peças novas são `center` com o kind esperado", all(p["slot"] == "center" and p["kind"] == k for k, p in piece_list.items()), str({k: (p["slot"], p["kind"]) for k, p in piece_list.items()}))
check("R1 Side mede a proporção do logo", abs(A["asp"] - 1.0) < 0.01 and abs(B["asp"] - 2.0) < 0.01, f"{A['asp']} {B['asp']}")
check("R1 o duelo leva o foco e os dois lados", piece_list["duel"]["props"]["focus"] == "A" and piece_list["duel"]["props"]["b"]["name"] == "XFCE")
check("R1 ProfileRow reaproveita as cartas (não recria)", piece_list["profiles"]["props"]["profiles"][0]["edition"] == "Cinnamon")


def expect_rejection(f, *a, **k):
    """A cena tem de ser recusada pelo motor.

    Args:
        f (Callable): Função que cria a cena.
        *a (Any): Argumentos dela.
        **k (Any): Argumentos nomeados.

    Returns:
        bool: True se foi recusada.
    """
    try:
        f(*a, **k)
        return False
    except SystemExit:
        return True


check("R2 mais de 4 chips é recusado", expect_rejection(plan.Side, "X", None, "#fff", ["1", "2", "3", "4", "5"]))
check("R2 chip longo é recusado", expect_rejection(plan.Side, "X", None, "#fff", ["x" * 40]))
check("R2 título de round longo é recusado", expect_rejection(plan.Round, 1, "x" * 40, A, B))
check("R2 resultado de veredito longo é recusado", expect_rejection(plan.Verdict, "R", "x" * 30, "#fff"))
check("R2 mais de 3 traços no perfil é recusado", expect_rejection(plan.Profile, 1, "t", ["a", "b", "c", "d"], "X", "#fff"))
check("R2 FpsChart: de 2 a 7 jogos e nome <= 30", expect_rejection(plan.FpsChart, "t", A, B, [("a", 1, 2)]) and expect_rejection(plan.FpsChart, "t", A, B, [("x" * 31, 1, 2), ("b", 1, 2)]))
check("R2 Round/ScoreStrip aceitam a palavra (TESTE)", plan.Round(1, "t", A, B, "", word="TESTE")["props"]["word"] == "TESTE" and plan.ScoreStrip([("a", "b", "#fff")], word="TESTE")["props"]["word"] == "TESTE")
check("R2 barras: de 2 a 5", expect_rejection(plan.Bars, "t", [("a", 1, "1", "#fff", None)]))

tsx = (TEMPLATE / "src/scenes/scene1.tsx").read_text(encoding="utf8")
lib = (TEMPLATE / "src/lib/rounds.tsx").read_text(encoding="utf8")
for kind, fn in (("round", "roundCard"), ("duel", "duel"), ("verdict", "verdictBadge"), ("bars", "barsChart"), ("profile", "profileCard"), ("profiles", "profileRow"), ("scorestrip", "scoreStrip"), ("fps", "fpsChart")):
    check(f"R3 scene1.tsx trata '{kind}' e rounds.tsx exporta {fn}", f"case '{kind}':" in tsx and f"export function {fn}(" in lib)
check("R4 kinds antigos continuam no scene1.tsx", all(f"case '{k}':" in tsx for k in ("freelogo", "logo", "people", "stat", "facts", "comparison", "screen", "graph", "section", "code")))

print("\n".join(f"  ok    {n}" for n in ok))
if failures:
    print("\nFALHOU:\n  - " + "\n  - ".join(failures))
    sys.exit(1)
print(f"\nOK: {len(ok)} verificações do tipo Webdoc com rounds passaram")
