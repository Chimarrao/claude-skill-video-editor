"""Escreve uma Timeline como projeto do Kdenlive (MLT XML, documento 1.1, Kdenlive 23.04 ou mais novo).

Cada trilha do CapCut vira uma trilha com o mesmo nome, na mesma ordem. Som de clipe de vídeo sai numa trilha de áudio
própria, como o Kdenlive faz.
"""

import json
import math
import uuid
import xml.etree.ElementTree as ElementTree
from dataclasses import replace
from pathlib import Path

from draft_reader import MICROSECONDS

# Versão do formato de documento do Kdenlive
DOCUMENT_VERSION = "1.1"
# Identificadores fixos que o Kdenlive dá aos efeitos criados por ele
SUBTITLE_FILTER_ID = "237"
# Volume tratado como mudo
SILENT = 0.001
# Extensões que carregam transparência (as animações e o avatar são ProRes 4444)
ALPHA_SUFFIXES = (".mov",)
# Código de "rgba" no MLT
MLT_RGBA = 2
# Perfis prontos do MLT, por quadros por segundo, para um quadro de 1920x1080
PROFILES = {24: "atsc_1080p_24", 25: "atsc_1080p_25", 30: "atsc_1080p_30", 50: "atsc_1080p_50", 60: "atsc_1080p_60"}
# Altura de referência do libass para arquivos .srt
SUBTITLE_REFERENCE_HEIGHT = 288


def set_property(parent, name, value):
    """Acrescenta <property name="...">valor</property>.

    Args:
        parent (xml.etree.ElementTree.Element): Elemento que recebe o novo.
        name (str): Nome.
        value (Any): Valor.

    Returns:
        xml.etree.ElementTree.Element: O elemento criado.
    """
    element = ElementTree.SubElement(parent, "property", name=name)
    element.text = str(value)
    return element


def declare_alpha(producer, path):
    """Avisa ao MLT que o vídeo tem transparência; sem isso o ProRes 4444 apaga todas as trilhas de baixo.

    Args:
        producer (xml.etree.ElementTree.Element): Fonte do vídeo.
        path (Path): Caminho do arquivo.
    """
    if Path(path).suffix.lower() in ALPHA_SUFFIXES:
        set_property(producer, "set.format", MLT_RGBA)


def to_frames(microseconds, fps):
    """Converte microssegundos em quadros, arredondando para o mais próximo.

    Args:
        microseconds (int): Tempo, em microssegundos.
        fps (float): Quadros por segundo.

    Returns:
        int: Quadros.
    """
    return round(microseconds * fps / MICROSECONDS)


def decibels(volume):
    """Volume linear (1 = original) em dB.

    Args:
        volume (float): Volume linear; 1 é o original.

    Returns:
        float: Decibéis.
    """
    return 20 * math.log10(max(volume, SILENT))


def zoom_rectangles(clip, first, width, height, fps):
    """Keyframes do efeito de transformação para um clipe com zoom.

    Args:
        clip (Clip): O clipe.
        first (int): Primeiro quadro do trecho usado.
        width (int): Largura, em pixels.
        height (int): Altura, em pixels.
        fps (float): Quadros por segundo.

    Returns:
        str: Um retângulo por keyframe.
    """
    points = [(first + to_frames(moment, fps), replace(clip, scale=scale, zoom=[])) for moment, scale in clip.zoom]
    return ";".join(f"{frame}={placement(still, width, height) or f'0 0 {width} {height} 1'}" for frame, still in points)


def placement(clip, width, height):
    """Retângulo `x y largura altura opacidade` do efeito de transformação; None se o clipe ocupa o quadro inteiro.

    Args:
        clip (Clip): O clipe.
        width (int): Largura, em pixels.
        height (int): Altura, em pixels.

    Returns:
        Optional[str]: O retângulo, ou None.
    """
    if clip.scale == 1 and clip.offset_x == 0 and clip.offset_y == 0 and clip.opacity == 1:
        return None
    clip_width, clip_height = width * clip.scale, height * clip.scale
    # No CapCut o deslocamento é do centro, em meias dimensões do quadro, com Y para cima
    left = (width - clip_width) / 2 + clip.offset_x * width / 2
    top = (height - clip_height) / 2 - clip.offset_y * height / 2
    return f"{left:.3f} {top:.3f} {clip_width:.3f} {clip_height:.3f} {clip.opacity:.3f}"


def srt_time(microseconds):
    """Instante no formato do .srt: 00:01:02,345.

    Args:
        microseconds (int): Tempo, em microssegundos.

    Returns:
        str: O instante.
    """
    milliseconds = round(microseconds / 1000)
    hours, rest = divmod(milliseconds, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    seconds, milliseconds = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"


def srt_text(captions):
    """Conteúdo do arquivo de legendas.

    Args:
        captions (list): Legendas.

    Returns:
        str: O texto.
    """
    blocks = [f"{index}\n{srt_time(caption.start)} --> {srt_time(caption.start + caption.duration)}\n{caption.text}\n" for index, caption in enumerate(captions, start=1)]
    return "\n".join(blocks)


def subtitle_style(style):
    """Estilo das legendas no formato do libass, aproximando tamanho e altura do CapCut.

    Args:
        style (dict): Fonte, tamanho e altura na tela.

    Returns:
        str: O estilo.
    """
    # ESTIMATIVA, não medida: tamanho 7 do CapCut num quadro de 1080 linhas vira letra de uns 53 px
    size = style.get("size", 7) * 7.6 * SUBTITLE_REFERENCE_HEIGHT / 1080
    # offset_y -1 é a borda de baixo; o texto fica centralizado nesse ponto
    margin = max(0, (1 + style.get("offset_y", -0.73)) / 2 * SUBTITLE_REFERENCE_HEIGHT - size / 2)
    # O libass escreve a cor ao contrário: azul, verde, vermelho
    color = style.get("color", "#FFFFFF").lstrip("#")
    red, green, blue = color[0:2], color[2:4], color[4:6]
    return f"Fontname=Inter,Bold=1,Fontsize={size:.1f},PrimaryColour=&H00{blue}{green}{red},OutlineColour=&H00000000,BorderStyle=1,Outline=1,Shadow=0,Alignment=2,MarginV={margin:.0f}"


class ProjectWriter:
    """Monta o documento do Kdenlive peça por peça."""

    def __init__(self, timeline, name, markers=()):
        """`timeline` é a linha do tempo neutra; `name` é o nome da sequência.

        Args:
            timeline (Timeline): Linha do tempo lida do rascunho.
            name (str): Nome da sequência.
            markers (list): Pares (segundos, texto) dos marcadores da régua.
        """
        self.timeline = timeline
        self.markers = markers
        # Caminho do arquivo -> pasta dele no painel do projeto
        self.folders = {}
        self.name = name
        self.fps = timeline.fps
        # Duração total em quadros
        self.length = to_frames(timeline.duration, self.fps)
        self.sequence_id = "{" + str(uuid.uuid4()) + "}"
        self.root = ElementTree.Element("mlt", LC_NUMERIC="C", producer="main_bin", version="7.22.0")
        # Caminho do arquivo -> número do clipe no projeto (o Kdenlive usa a partir de 4)
        self.bin_ids = {}
        # Contadores para nomes únicos
        self.producer_count = 0

    def add_profile(self):
        """Formato do vídeo: resolução e quadros por segundo."""
        numerator, denominator = (round(self.fps), 1) if abs(self.fps - round(self.fps)) < 0.01 else (round(self.fps * 1001), 1001)
        width, height = self.timeline.width, self.timeline.height
        divisor = math.gcd(width, height)
        ElementTree.SubElement(
            self.root, "profile", description=f"{width}x{height} {self.fps:g} fps", width=str(width), height=str(height), progressive="1",
            sample_aspect_num="1", sample_aspect_den="1", display_aspect_num=str(width // divisor), display_aspect_den=str(height // divisor),
            frame_rate_num=str(numerator), frame_rate_den=str(denominator), colorspace="709",
        )

    def bin_id(self, path):
        """Número do arquivo no projeto; o mesmo arquivo usado várias vezes é um clipe só.

        Args:
            path (Path): Caminho do arquivo.

        Returns:
            int: O número.
        """
        return self.bin_ids.setdefault(path, len(self.bin_ids) + 4)

    def add_producer(self, clip, audio_only=False, video_only=False):
        """Cria a fonte de um clipe (com a velocidade embutida) e devolve o id.

        Args:
            clip (Clip): O clipe.
            audio_only (bool): Usa só o som.
            video_only (bool): Usa só a imagem.

        Returns:
            str: O identificador.
        """
        self.producer_count += 1
        identifier = f"producer{self.producer_count}"
        last = max(1, to_frames(clip.source_start / clip.speed + clip.duration, self.fps) + 1)
        producer = ElementTree.SubElement(self.root, "producer", id=identifier, **{"in": "0", "out": str(last)})
        set_property(producer, "length", last + 1)
        set_property(producer, "eof", "pause")
        if clip.is_image:
            set_property(producer, "resource", clip.path)
            set_property(producer, "ttl", 25)
            set_property(producer, "mlt_service", "qimage")
        elif clip.speed != 1:
            set_property(producer, "resource", f"{clip.speed:g}:{clip.path}")
            set_property(producer, "warp_speed", f"{clip.speed:g}")
            set_property(producer, "warp_resource", clip.path)
            set_property(producer, "warp_pitch", 0)
            set_property(producer, "mlt_service", "timewarp")
        else:
            set_property(producer, "resource", clip.path)
            set_property(producer, "mlt_service", "avformat-novalidate")
        if not audio_only:
            declare_alpha(producer, clip.path)
        if audio_only:
            set_property(producer, "set.test_audio", 0)
            set_property(producer, "set.test_image", 1)
            set_property(producer, "video_index", -1)
        if video_only:
            set_property(producer, "set.test_audio", 1)
            set_property(producer, "set.test_image", 0)
            if not clip.is_image:
                set_property(producer, "audio_index", -1)
        set_property(producer, "kdenlive:id", self.bin_id(clip.path))
        return identifier

    def add_effects(self, entry, clip, first, last, is_audio):
        """Efeitos do clipe: volume e fades no áudio, posição e opacidade no vídeo.

        Args:
            entry (xml.etree.ElementTree.Element): Entrada do clipe na trilha.
            clip (Clip): O clipe.
            first (int): Primeiro quadro.
            last (int): Último quadro.
            is_audio (bool): O clipe é de som.
        """
        if is_audio:
            if abs(clip.volume - 1) > 0.001:
                self.add_filter(entry, "volume", first, last, window=75, max_gain="20dB", level=f"{decibels(clip.volume):.3f}", kdenlive_id="volume")
            if clip.fade_in:
                self.add_filter(entry, "volume", first, first + to_frames(clip.fade_in, self.fps), gain=0, end=1, kdenlive_id="fadein")
            if clip.fade_out:
                self.add_filter(entry, "volume", last - to_frames(clip.fade_out, self.fps), last, gain=1, end=0, kdenlive_id="fadeout")
            return
        if clip.zoom:
            rectangles = zoom_rectangles(clip, first, self.timeline.width, self.timeline.height, self.fps)
            self.add_filter(entry, "qtblend", first, last, rect=rectangles, rotation=f"{first}=0", compositing=0, distort=0, kdenlive_id="qtblend")
            return
        rectangle = placement(clip, self.timeline.width, self.timeline.height)
        if rectangle:
            self.add_filter(entry, "qtblend", first, last, rect=f"{first}={rectangle}", rotation=f"{first}=0", compositing=0, distort=0, kdenlive_id="qtblend")

    @staticmethod
    def add_filter(parent, service, first, last, **properties):
        """Acrescenta um filtro MLT com as propriedades dadas.

        Args:
            parent (xml.etree.ElementTree.Element): Elemento que recebe o novo.
            service (str): Nome do filtro no MLT.
            first (int): Primeiro quadro.
            last (int): Último quadro.
            **properties (Any): Propriedades do filtro.
        """
        element = ElementTree.SubElement(parent, "filter", **{"in": str(first), "out": str(last)})
        set_property(element, "mlt_service", service)
        for name, value in properties.items():
            set_property(element, name, value)

    def add_track(self, name, clips, is_audio):
        """Cria uma trilha (duas playlists num tractor, como o Kdenlive exige) e devolve o id dela.

        Args:
            name (str): Nome.
            clips (list): Clipes da trilha.
            is_audio (bool): O clipe é de som.

        Returns:
            str: O identificador.
        """
        track_number = self.producer_count = self.producer_count + 1
        # As fontes precisam vir antes da playlist no arquivo
        sources = [(clip, self.add_producer(clip, audio_only=is_audio, video_only=not is_audio)) for clip in sorted(clips, key=lambda item: item.start)]
        playlist = ElementTree.SubElement(self.root, "playlist", id=f"playlist{track_number}a")
        empty = ElementTree.SubElement(self.root, "playlist", id=f"playlist{track_number}b")
        for element in (playlist, empty):
            if is_audio:
                set_property(element, "kdenlive:audio_track", 1)
        cursor = 0
        for clip, producer in sources:
            start = to_frames(clip.start, self.fps)
            # Fim calculado pelo instante, e não pela duração: evita acumular arredondamento
            end = to_frames(clip.start + clip.duration, self.fps)
            start = max(start, cursor)
            if end <= start:
                continue
            if start > cursor:
                ElementTree.SubElement(playlist, "blank", length=str(start - cursor))
            first = to_frames(clip.source_start / clip.speed, self.fps)
            last = first + end - start - 1
            entry = ElementTree.SubElement(playlist, "entry", producer=producer, **{"in": str(first), "out": str(last)})
            set_property(entry, "kdenlive:id", self.bin_id(clip.path))
            self.add_effects(entry, clip, first, last, is_audio)
            cursor = end
        tractor = ElementTree.SubElement(self.root, "tractor", id=f"track{track_number}", **{"in": "0", "out": str(self.length - 1)})
        if is_audio:
            set_property(tractor, "kdenlive:audio_track", 1)
        set_property(tractor, "kdenlive:trackheight", 67)
        set_property(tractor, "kdenlive:timeline_active", 1)
        set_property(tractor, "kdenlive:track_name", name)
        for suffix in "ab":
            ElementTree.SubElement(tractor, "track", hide="video" if is_audio else "audio", producer=f"playlist{track_number}{suffix}")
        return tractor.get("id")

    def split_tracks(self):
        """Separa o que é imagem e o que é som. Devolve (trilhas de áudio, trilhas de vídeo), de baixo para cima.

        Returns:
            tuple: Trilhas de som e trilhas de imagem.
        """
        audio, video = [], []
        for track in self.timeline.tracks:
            for clip in track.clips:
                self.folders.setdefault(clip.path, track.name)
        for track in self.timeline.tracks:
            if track.kind == "audio":
                audio.append((track.name, track.clips))
                continue
            video.append((track.name, track.clips))
            audible = [clip for clip in track.clips if clip.volume > SILENT and not clip.is_image]
            if audible:
                audio.append((f"{track.name} (som)", audible))
        # No arquivo a primeira trilha de som é a de baixo: invertida, a narração fica colada na imagem
        return audio[::-1], video

    def add_black(self):
        """Trilha preta do fundo, obrigatória no Kdenlive."""
        producer = ElementTree.SubElement(self.root, "producer", id="black_track", **{"in": "0", "out": str(self.length)})
        for name, value in (("length", 2147483647), ("eof", "continue"), ("resource", "black"), ("aspect_ratio", 1), ("mlt_service", "color"), ("kdenlive:playlistid", "black_track"), ("mlt_image_format", "rgba"), ("set.test_audio", 0)):
            set_property(producer, name, value)

    def add_sequence(self, audio_ids, video_ids, subtitle_path):
        """Junta as trilhas na sequência principal, com as misturas de som e as composições de imagem.

        Args:
            audio_ids (list): Trilhas de som.
            video_ids (list): Trilhas de imagem.
            subtitle_path (Optional[Path]): Arquivo de legendas.
        """
        sequence = ElementTree.SubElement(self.root, "tractor", id=self.sequence_id, **{"in": "0", "out": str(self.length - 1)})
        for name, value in (
            ("kdenlive:uuid", self.sequence_id), ("kdenlive:clipname", self.name), ("kdenlive:sequenceproperties.hasAudio", 1), ("kdenlive:sequenceproperties.hasVideo", 1),
            ("kdenlive:sequenceproperties.activeTrack", len(audio_ids)), ("kdenlive:sequenceproperties.tracksCount", len(audio_ids) + len(video_ids)),
            ("kdenlive:sequenceproperties.documentuuid", self.sequence_id), ("kdenlive:duration", self.length), ("kdenlive:maxduration", self.length),
            ("kdenlive:sequenceproperties.guides", json.dumps([{"comment": text, "pos": round(moment * self.fps), "type": 0} for moment, text in self.markers], ensure_ascii=False)),
            ("kdenlive:producer_type", 17), ("kdenlive:id", 3), ("kdenlive:clip_type", 0), ("kdenlive:folderid", 2),
        ):
            set_property(sequence, name, value)
        for identifier in ("black_track", *audio_ids, *video_ids):
            ElementTree.SubElement(sequence, "track", producer=identifier)
        for index in range(1, len(audio_ids) + 1):
            self.add_transition(sequence, "mix", index, kdenlive_id="mix", accepts_blanks=1, sum=1)
        for index in range(len(audio_ids) + 1, len(audio_ids) + len(video_ids) + 1):
            self.add_transition(sequence, "qtblend", index, kdenlive_id="qtblend", compositing=0, distort=0, rotate_center=0)
        if subtitle_path:
            self.add_filter(sequence, "avfilter.subtitles", 0, self.length - 1, internal_added=SUBTITLE_FILTER_ID, **{"av.filename": subtitle_path, "av.force_style": subtitle_style(self.timeline.caption_style)})

    @staticmethod
    def add_transition(parent, service, track, **properties):
        """Mistura permanente de uma trilha com o fundo.

        Args:
            parent (xml.etree.ElementTree.Element): Elemento que recebe o novo.
            service (str): Nome do filtro no MLT.
            track (int): Número da trilha.
            **properties (Any): Propriedades do filtro.
        """
        element = ElementTree.SubElement(parent, "transition")
        for name, value in (("a_track", 0), ("b_track", track), ("mlt_service", service), ("internal_added", 237), ("always_active", 1), *properties.items()):
            set_property(element, name, value)

    def add_bin(self):
        """Lista de clipes do projeto (painel "Project Bin") e as propriedades do documento."""
        entries = []
        names = list(dict.fromkeys(self.folders.values()))
        # 2 é a pasta das sequências
        numbers = {name: index for index, name in enumerate(names, start=3)}
        for path, number in self.bin_ids.items():
            identifier = f"bin{number}"
            producer = ElementTree.SubElement(self.root, "producer", id=identifier)
            image = Path(path).suffix.lower() in (".png", ".jpg", ".jpeg")
            set_property(producer, "resource", path)
            set_property(producer, "mlt_service", "qimage" if image else "avformat-novalidate")
            if image:
                set_property(producer, "length", self.length)
            declare_alpha(producer, path)
            set_property(producer, "kdenlive:id", number)
            set_property(producer, "kdenlive:folderid", numbers.get(self.folders.get(path), -1))
            entries.append(identifier)
        project_bin = ElementTree.SubElement(self.root, "playlist", id="main_bin")
        for name, value in (
            ("kdenlive:folder.-1.2", "Sequences"), ("kdenlive:sequenceFolder", 2), ("kdenlive:docproperties.version", DOCUMENT_VERSION), ("kdenlive:docproperties.kdenliveversion", "23.08.5"),
            ("kdenlive:docproperties.uuid", self.sequence_id), ("kdenlive:docproperties.opensequences", self.sequence_id), ("kdenlive:docproperties.activetimeline", self.sequence_id),
            ("kdenlive:docproperties.documentid", str(uuid.uuid4().int)[:13]), ("xml_retain", 1),
        ):
            set_property(project_bin, name, value)
        profile = PROFILES.get(self.fps) if (self.timeline.width, self.timeline.height) == (1920, 1080) else None
        if profile:
            set_property(project_bin, "kdenlive:docproperties.profile", profile)
        for name, number in numbers.items():
            set_property(project_bin, f"kdenlive:folder.-1.{number}", name)
        for identifier in (self.sequence_id, *entries):
            ElementTree.SubElement(project_bin, "entry", producer=identifier)

    def build(self, subtitle_path=None):
        """Gera o documento completo e devolve a raiz do XML.

        Args:
            subtitle_path (Optional[Path]): Arquivo de legendas.

        Returns:
            xml.etree.ElementTree.Element: A raiz do documento.
        """
        self.add_profile()
        self.add_black()
        audio, video = self.split_tracks()
        audio_ids = [self.add_track(name, clips, True) for name, clips in audio]
        video_ids = [self.add_track(name, clips, False) for name, clips in video]
        self.add_sequence(audio_ids, video_ids, subtitle_path)
        self.add_bin()
        final = ElementTree.SubElement(self.root, "tractor", id="project_tractor", **{"in": "0", "out": str(self.length - 1)})
        set_property(final, "kdenlive:projectTractor", 1)
        ElementTree.SubElement(final, "track", producer=self.sequence_id)
        return self.root


def write_project(timeline, name, output, translate_path=str, markers=()):
    """Grava o projeto e, ao lado, as legendas com o nome que o Kdenlive espera. Devolve os arquivos criados.

    `translate_path` converte o caminho das legendas para o do computador onde o projeto vai abrir.

    Args:
        timeline (Timeline): Linha do tempo lida do rascunho.
        name (str): Nome da sequência.
        output (Path): Onde gravar.
        translate_path (Callable): Converte um caminho para o do computador de destino.
        markers (list): Pares (segundos, texto) dos marcadores da régua.

    Returns:
        list: Os arquivos criados.
    """
    output = Path(output)
    created = [output]
    subtitle_path = None
    if timeline.captions:
        subtitle_path = output.with_name(output.name + ".srt")
        subtitle_path.write_text(srt_text(timeline.captions), encoding="utf8")
        created.append(subtitle_path)
    root = ProjectWriter(timeline, name, markers).build(translate_path(str(subtitle_path)) if subtitle_path else None)
    ElementTree.indent(root, " ")
    ElementTree.ElementTree(root).write(output, encoding="utf-8", xml_declaration=True)
    return created
