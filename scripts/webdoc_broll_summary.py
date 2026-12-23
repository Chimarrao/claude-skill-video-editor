#!/usr/bin/env python3
"""Resumo final do webdoc: o que aparece em cada trecho, o que da pasta Assets não foi usado e o que falta completar à mão.

Uso, dentro de animacao/, depois do plan.py:
    python webdoc_broll_summary.py [--assets ../Assets] [--name "Projeto no CapCut"] [--md SUMMARY_WEBDOC.md]
"""

import argparse
import json
import os
import re
from pathlib import Path

# Pasta das cenas do projeto
SCENES = Path("src/scenes")
# Extensões de imagem
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")
# Vão sem clipe, em segundos, que vale completar à mão
MIN_GAP = 3


def clock(seconds):
    """Segundos → m:ss.d.

    Args:
        seconds (float): Tempo, em segundos.

    Returns:
        str: O tempo.
    """
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def slug(name):
    """Nome de arquivo como o plan.py o grava em tela_asset_*.

    Args:
        name (str): Nome.

    Returns:
        str: O nome.
    """
    return re.sub(r"[^a-z0-9]+", "_", os.path.splitext(name)[0].lower()).strip("_")[:40]


def describe_clip(clip, with_start=False):
    """Arquivo, trecho e velocidade de um clipe.

    Args:
        clip (dict): Clipe do plano.
        with_start (bool): Mostra também quando ele entra.

    Returns:
        str: O texto.
    """
    text = f"{os.path.basename(clip['file'])} [{clip['in']:.0f}–{clip['out']:.0f}s] {clip['speed']}x"
    return f"{text} @{clip['t_start']:.0f}s" if with_start else text


class Summary:
    """Linhas do resumo e o que foi usado."""

    def __init__(self, plan, scenes, clips):
        """Percorre as cenas em ordem de tempo.

        Args:
            plan (dict): Conteúdo do plan.json.
            scenes (dict): Conteúdo de cada cena.
            clips (list): Clipes do plano.
        """
        self.scenes = {scene["id"]: scene for scene in scenes}
        self.clips, self.rows, self.unfilled = clips, [], []
        self.used_files, self.used_images = set(), set()
        for name, (start, end, kind) in sorted(plan["windows"].items(), key=lambda window: window[1][0]):
            describe = {"broll": self.footage, "empty": self.footage, "shortlist": self.shortlist, "impact": self.impact}.get(kind, self.animation)
            resource, content, note = describe(name, start, end, kind)
            self.rows.append(f"| {clock(start)}–{clock(end)} | {resource} | {content} | {note} |")
        for scene in self.scenes.values():
            items = scene.get("items") if isinstance(scene.get("items"), list) else []
            self.used_images.update(item["img"] for item in items if isinstance(item, dict) and item.get("img"))

    def clips_in(self, start, end):
        """Clipes que começam na janela; ficam anotados como usados.

        Args:
            start (float): Início, em segundos.
            end (float): Fim, em segundos.

        Returns:
            list: Os clipes.
        """
        found = [clip for clip in self.clips if start - 0.05 <= clip["t_start"] < end]
        self.used_files.update(os.path.basename(clip["file"]) for clip in found)
        return found

    def footage(self, name, start, end, kind):
        """Janela de B-roll ou vazia.

        Args:
            name (str): Nome.
            start (float): Início, em segundos.
            end (float): Fim, em segundos.
            kind (str): Tipo.

        Returns:
            tuple: Recurso, conteúdo e texto na tela.
        """
        clips, scene, notes = self.clips_in(start, end), self.scenes.get(name, {}), []
        covered = sum(clip["t_end"] - clip["t_start"] for clip in clips)
        missing = end - start - covered
        if not clips:
            notes.append("COMPLETAR À MÃO")
            self.unfilled.append((name, round(start, 1), round(end, 1)))
        elif missing > MIN_GAP:
            notes.append(f"{missing:.0f}s sem clipe (completar à mão)")
            self.unfilled.append((name, round(start + covered, 1), round(end, 1)))
        if kind == "broll" and scene.get("label"):
            notes.append(f"rótulo leve: {scene['label']}" + (f" ({scene['data']})" if scene.get("data") else ""))
        return "B-roll" if clips else "só preenchimento", "; ".join(map(describe_clip, clips)) or "—", " · ".join(notes)

    def shortlist(self, name, start, end, _kind):
        """Lista curta, com o B-roll das pausas.

        Args:
            name (str): Nome.
            start (float): Início, em segundos.
            end (float): Fim, em segundos.
            _kind (str): Tipo da cena; não é usado.

        Returns:
            tuple: Recurso, conteúdo e texto na tela.
        """
        clips, scene = self.clips_in(start, end), self.scenes.get(name, {})
        content = f"{scene.get('total', '?')} itens: " + " · ".join(item["label"] for item in scene.get("items", []))
        if clips:
            content += " || B-roll: " + "; ".join(describe_clip(clip, with_start=True) for clip in clips)
        return "lista curta" + (" + B-roll nas pausas" if clips else ""), content, scene.get("title", "")

    def impact(self, name, _start, _end, _kind):
        """Título de impacto.

        Args:
            name (str): Nome.
            _start (float): Início da cena; não é usado.
            _end (float): Fim da cena; não é usado.
            _kind (str): Tipo da cena; não é usado.

        Returns:
            tuple: Recurso, conteúdo e texto na tela.
        """
        return "título de impacto", " / ".join(self.scenes.get(name, {}).get("lines", [])), ""

    def animation(self, name, _start, _end, kind):
        """Grafo, linha do tempo ou bloco de peças.

        Args:
            name (str): Nome.
            _start (float): Início da cena; não é usado.
            _end (float): Fim da cena; não é usado.
            kind (str): Tipo.

        Returns:
            tuple: Recurso, conteúdo e texto na tela.
        """
        scene = self.scenes.get(name, {})
        pieces = scene.get("pieces") or []
        screens = [piece["props"] for piece in pieces if piece["kind"] == "screen"]
        self.used_images.update(screen["img"] for screen in screens)
        content = f"Tela: {screens[-1]['img']}" if screens else ", ".join(piece["kind"] for piece in pieces)
        if kind == "graph":
            content = " + ".join(item["img"] for item in scene.get("items", []) if item.get("img"))[:90]
        resource = "linha do tempo" if kind == "timeline" else "imagem/animação" if screens else "animação"
        return resource, content, screens[-1].get("caption", "") if screens else ""

    def unused(self, files):
        """Arquivos da pasta Assets que não entraram no vídeo.

        Args:
            files (list): Arquivos.

        Returns:
            list: Os nomes.
        """
        return [
            name for name in files
            if name not in self.used_files and not (name.lower().endswith(IMAGE_EXTENSIONS) and f"tela_asset_{slug(name)}" in self.used_images)
        ]


def to_markdown(summary, files, name):
    """Texto completo do resumo.

    Args:
        summary (Summary): Resumo pronto.
        files (list): Arquivos.
        name (str): Nome do projeto no CapCut.

    Returns:
        str: O texto.
    """
    unused = [f"- {file}" for file in summary.unused(files)] or ["- (todos usados)"]
    unfilled = [f"- {scene}: {clock(start)}–{clock(end)} ({end - start:.0f}s)" for scene, start, end in summary.unfilled] or ["- (nenhum)"]
    lines = ["# Resumo — Webdoc com B-roll" + (f" · projeto CapCut: «{name}»" if name else ""), ""]
    lines += ["| tempo | recurso | arquivo · trecho · velocidade | observação |", "|---|---|---|---|", *summary.rows]
    lines += ["", "## Assets NÃO usados (diga o motivo no relatório: baixa qualidade, repetido, fora do roteiro…)", "", *unused]
    lines += ["", "## Trechos só com preenchimento (você completa à mão)", "", *unfilled]
    return "\n".join(lines + (["", f"Projeto no CapCut: «{name}»"] if name else []))


def main(arguments=None):
    """Lê o projeto da pasta atual, grava e mostra o resumo.

    Args:
        arguments (Optional[list]): Argumentos; None usa os da linha de comando.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--assets", default="../Assets", help="pasta com os arquivos do usuário")
    parser.add_argument("--name", default="", help="nome do projeto no CapCut")
    parser.add_argument("--md", default="SUMMARY_WEBDOC.md", help="arquivo de saída")
    options = parser.parse_args(arguments)
    footage = SCENES / "broll.json"
    plan, scenes = (json.loads(path.read_text(encoding="utf8")) for path in (Path("plan.json"), SCENES / "scenes.json"))
    summary = Summary(plan, scenes, json.loads(footage.read_text(encoding="utf8")) if footage.exists() else [])
    files = sorted(path.name for path in Path(options.assets).iterdir() if path.is_file() and not path.name.startswith("."))
    text = to_markdown(summary, files, options.name)
    Path(options.md).write_text(text + "\n", encoding="utf8")
    print(text)


if __name__ == "__main__":
    main()
