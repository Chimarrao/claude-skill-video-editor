"""Escreve uma Timeline como FCPXML 1.9, o formato de troca que o DaVinci Resolve importa (Arquivo > Importar > Linha do tempo).

A trilha mais funda vira a linha principal e as outras ficam presas a ela, cada uma no seu nível: positivo para imagem,
negativo para som. O Resolve transforma cada nível numa trilha.
"""

import json
import subprocess
import xml.etree.ElementTree as ElementTree
from fractions import Fraction
from pathlib import Path
from urllib.parse import quote

from project_writer import SILENT, decibels, to_frames

# Versão que o Resolve lê desde o 17
FCPXML_VERSION = "1.9"
# Identificador do formato da linha do tempo
SEQUENCE_FORMAT = "r1"
# Duração declarada para uma imagem parada, em segundos
IMAGE_SECONDS = 3600


def seconds(value):
    """Tempo no formato do FCPXML: fração de segundo terminada em `s`.

    Args:
        value (Any): Segundos, de preferência em Fraction.

    Returns:
        str: O tempo.
    """
    exact = Fraction(value).limit_denominator(1_000_000)
    return f"{exact.numerator}s" if exact.denominator == 1 else f"{exact.numerator}/{exact.denominator}s"


def file_url(path):
    """Endereço file:// de um caminho, com espaços e acentos escapados.

    Args:
        path (str): Caminho.

    Returns:
        str: O endereço.
    """
    return "file://" + quote(str(path))


def probe_media(path):
    """Dados de um arquivo de mídia, lidos com o ffprobe.

    Args:
        path (str): Caminho.

    Returns:
        dict: duration e rate (Fraction), width, height, channels e sample_rate; rate é None se não há imagem, channels é 0 se não há som.
    """
    command = ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate,channels,sample_rate,duration:format=duration", "-of", "json", str(path)]
    found = json.loads(subprocess.run(command, capture_output=True, text=True, check=True).stdout)
    video = next((stream for stream in found["streams"] if stream["codec_type"] == "video" and stream.get("r_frame_rate") != "0/0"), {})
    audio = next((stream for stream in found["streams"] if stream["codec_type"] == "audio"), {})
    if not video.get("width"):
        video = {}
    length = video.get("duration") or audio.get("duration") or found["format"].get("duration") or IMAGE_SECONDS
    return {
        "duration": Fraction(length).limit_denominator(100_000), "rate": Fraction(video["r_frame_rate"]) if video else None,
        "width": video.get("width"), "height": video.get("height"), "channels": int(audio.get("channels") or 0), "sample_rate": audio.get("sample_rate") or "48000",
    }


class FcpxmlWriter:
    """Monta o documento peça por peça."""

    def __init__(self, timeline, name, translate_path=str, probe=probe_media):
        """Guarda a linha do tempo e prepara o documento vazio.

        Args:
            timeline (Timeline): Linha do tempo lida do rascunho.
            name (str): Nome do projeto.
            translate_path (Callable): Converte um caminho para o do computador de destino.
            probe (Callable): Lê os dados de um arquivo de mídia.
        """
        self.timeline, self.name, self.translate_path, self.probe = timeline, name, translate_path, probe
        self.fps = Fraction(timeline.fps).limit_denominator(1001)
        self.root = ElementTree.Element("fcpxml", version=FCPXML_VERSION)
        self.resources = ElementTree.SubElement(self.root, "resources")
        self.formats, self.assets, self.media = {}, {}, {}
        self.format_id(self.fps, timeline.width, timeline.height)

    def frames(self, microseconds):
        """Instante do rascunho em segundos, encaixado no quadro mais próximo.

        Args:
            microseconds (float): Tempo, em microssegundos.

        Returns:
            Fraction: Segundos.
        """
        return to_frames(microseconds, float(self.fps)) / self.fps

    def format_id(self, rate, width, height):
        """Formato de vídeo, criado na primeira vez que aparece.

        Args:
            rate (Fraction): Quadros por segundo.
            width (int): Largura.
            height (int): Altura.

        Returns:
            str: O identificador.
        """
        key = (rate, width, height)
        if key not in self.formats:
            self.formats[key] = f"r{len(self.formats) + 1}" if self.formats else SEQUENCE_FORMAT
            details = {"id": self.formats[key], "frameDuration": seconds(1 / rate), "width": str(width), "height": str(height), "colorSpace": "1-1-1 (Rec. 709)"}
            if (width, height, rate) in ((1920, 1080, 25), (1920, 1080, 30), (1920, 1080, 60)):
                details["name"] = f"FFVideoFormat1080p{rate}"
            ElementTree.SubElement(self.resources, "format", details)
        return self.formats[key]

    def asset_id(self, path):
        """Arquivo de mídia do projeto, criado na primeira vez que aparece.

        Args:
            path (str): Caminho neste computador.

        Returns:
            str: O identificador.
        """
        if path not in self.assets:
            media = self.media[path] = self.probe(path)
            self.assets[path] = f"a{len(self.assets) + 1}"
            details = {"id": self.assets[path], "name": Path(path).stem, "src": file_url(self.translate_path(path)), "start": "0s", "duration": seconds(media["duration"])}
            if media["rate"]:
                details.update(hasVideo="1", videoSources="1", format=self.format_id(media["rate"], media["width"], media["height"]))
            if media["channels"]:
                details.update(hasAudio="1", audioSources="1", audioChannels=str(media["channels"]), audioRate=str(media["sample_rate"]))
            ElementTree.SubElement(self.resources, "asset", details)
        return self.assets[path]

    def add_clip(self, parent, clip, lane, kind):
        """Um trecho na linha do tempo.

        Args:
            parent (xml.etree.ElementTree.Element): Linha principal ou clipe em que este fica preso.
            clip (Clip): O trecho.
            lane (int): Nível: 0 é a linha principal.
            kind (str): `video` ou `audio`.

        Returns:
            Optional[xml.etree.ElementTree.Element]: O elemento, ou None se o trecho não chega a um quadro.
        """
        start, end = self.frames(clip.start), self.frames(clip.start + clip.duration)
        if end <= start:
            return None
        reference = self.asset_id(clip.path)
        media = self.media[clip.path]
        # Com velocidade, o começo é contado no tempo já acelerado, como o Final Cut faz
        first = self.frames(clip.source_start / clip.speed)
        details = {"ref": reference, "name": Path(clip.path).stem, "offset": seconds(start), "start": seconds(first), "duration": seconds(end - start), "tcFormat": "NDF"}
        if lane:
            details["lane"] = str(lane)
        if kind == "video":
            details["format"] = self.format_id(media["rate"] or self.fps, media["width"] or self.timeline.width, media["height"] or self.timeline.height)
        else:
            details["audioRole"] = "dialogue" if clip.volume > 0.9 else "effects"
        element = ElementTree.SubElement(parent, "asset-clip", details)
        if kind == "video" and media["rate"] and media["rate"] != self.fps:
            ElementTree.SubElement(element, "conform-rate", scaleEnabled="0")
        if clip.speed != 1:
            curve = ElementTree.SubElement(element, "timeMap")
            length = media["duration"]
            for moment, value in ((Fraction(0), Fraction(0)), (length / Fraction(clip.speed).limit_denominator(1000), length)):
                ElementTree.SubElement(curve, "timept", time=seconds(moment), value=seconds(value), interp="linear")
        if kind == "video":
            self.add_picture(element, clip, first)
        if (kind == "audio" or media["channels"]) and abs(clip.volume - 1) > SILENT:
            ElementTree.SubElement(element, "adjust-volume", amount=f"{max(decibels(clip.volume), -96):.2f}dB")
        return element

    def add_picture(self, element, clip, first):
        """Posição, zoom e opacidade.

        Args:
            element (xml.etree.ElementTree.Element): O clipe.
            clip (Clip): O trecho.
            first (Fraction): Instante em que o trecho começa dentro do clipe.
        """
        # A posição do FCPXML é em centésimos da ALTURA do quadro, com Y para cima; a do CapCut, em meias dimensões
        across = clip.offset_x * 50 * self.timeline.width / self.timeline.height
        if clip.zoom or clip.scale != 1 or clip.offset_x or clip.offset_y:
            transform = ElementTree.SubElement(element, "adjust-transform", position=f"{across:.4f} {clip.offset_y * 50:.4f}", scale=f"{clip.scale:.5f} {clip.scale:.5f}")
            if clip.zoom:
                animation = ElementTree.SubElement(ElementTree.SubElement(transform, "param", name="scale"), "keyframeAnimation")
                for moment, scale in clip.zoom:
                    ElementTree.SubElement(animation, "keyframe", time=seconds(first + self.frames(moment)), value=f"{scale:.5f} {scale:.5f}", curve="linear")
        if clip.opacity != 1:
            ElementTree.SubElement(element, "adjust-blend", amount=f"{clip.opacity:.3f}")

    def build(self, markers=()):
        """Gera o documento completo.

        Args:
            markers (list): Pares (segundos, texto) dos marcadores.

        Returns:
            xml.etree.ElementTree.Element: A raiz do documento.
        """
        event = ElementTree.SubElement(ElementTree.SubElement(self.root, "library"), "event", name=self.name)
        project = ElementTree.SubElement(event, "project", name=self.name)
        total = self.frames(self.timeline.duration)
        sequence = ElementTree.SubElement(project, "sequence", format=SEQUENCE_FORMAT, duration=seconds(total), tcStart="0s", tcFormat="NDF", audioLayout="stereo", audioRate="48k")
        video = [track for track in self.timeline.tracks if track.kind == "video"]
        audio = [track for track in self.timeline.tracks if track.kind == "audio"]
        # Um vão do tamanho do vídeo segura todas as trilhas: nenhuma depende de outra
        base = ElementTree.SubElement(ElementTree.SubElement(sequence, "spine"), "gap", name="Base", offset="0s", start="0s", duration=seconds(total))
        for kind, tracks, side in (("video", video, 1), ("audio", audio, -1)):
            for level, track in enumerate(tracks, start=1):
                for clip in sorted(track.clips, key=lambda item: item.start):
                    self.add_clip(base, clip, side * level, kind)
        for moment, text in markers:
            ElementTree.SubElement(base, "marker", start=seconds(Fraction(round(moment * self.fps)) / self.fps), duration=seconds(1 / self.fps), value=text)
        return self.root


def write_fcpxml(timeline, name, output, translate_path=str, markers=(), probe=probe_media):
    """Grava o arquivo.

    Args:
        timeline (Timeline): Linha do tempo lida do rascunho.
        name (str): Nome do projeto.
        output (Path): Onde gravar.
        translate_path (Callable): Converte um caminho para o do computador de destino.
        markers (list): Pares (segundos, texto) dos marcadores.
        probe (Callable): Lê os dados de um arquivo de mídia.

    Returns:
        Path: O arquivo criado.
    """
    root = FcpxmlWriter(timeline, name, translate_path, probe).build(markers)
    ElementTree.indent(root, " ")
    body = ElementTree.tostring(root, encoding="unicode")
    Path(output).write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n{body}\n', encoding="utf8")
    return Path(output)
