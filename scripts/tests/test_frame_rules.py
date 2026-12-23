#!/usr/bin/env python3
"""TESTE das regras puras do gate de frames (quality/frame_rules.py) com quadros sintéticos — sem render, sem projeto.
 T1 quadro todo preto reprova (F6)        T2 quadro liso cinza reprova          T3 interface escura COM texto passa (Android Honeycomb)
 T4 tela clara normal passa               T5 a cartela de abertura do item isenta o F2; o resto do item não
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "quality"))
from frame_rules import is_empty_footage, is_item_card  # noqa: E402

failures = []


def check(project_name, cond):
    """Anota o resultado de uma verificação.

    Args:
        project_name (str): Nome da verificação.
        cond (bool): Condição que precisa ser verdadeira.
    """
    print(("ok    " if cond else "FALHA ") + project_name)
    if not cond:
        failures.append(project_name)


black_frame = np.zeros((108, 192))
check("T1 quadro preto reprova", is_empty_footage(black_frame))
check("T2 quadro liso cinza reprova", is_empty_footage(np.full((108, 192), 120.0)))
ui = np.zeros((108, 192))
ui[20:24, 30:150] = 220  # linhas de texto claras sobre fundo preto (~4% dos pixels)
ui[50:54, 30:120] = 200
ui[80:84, 30:100] = 200
check("T3 interface escura com texto passa", not is_empty_footage(ui))
rng = np.random.default_rng(1)
check("T4 tela clara com conteúdo passa", not is_empty_footage(rng.uniform(40, 220, (108, 192))))
check("T5 cartela do item (1 s depois do início) isenta F2", is_item_card(691.0, [688.0, 760.0, "item"], "item"))
check("T5 depois da cartela volta a valer F2", not is_item_card(700.0, [688.0, 760.0, "item"], "item"))
check("T5 cena que não é item não tem cartela", not is_item_card(689.0, [688.0, 760.0, "graph"], "graph"))
print(f"\n{'FALHOU' if failures else 'OK'} — {len(failures)} falha(s)")
sys.exit(1 if failures else 0)
