"""Formato dos rascunhos do CapCut: unidades, ids, materiais e segmentos.

Um rascunho novo é feito copiando segmentos e materiais de um rascunho-modelo que o CapCut abre, porque o formato tem dezenas
de campos sem documentação. Todo segmento aponta para um material próprio e para cópias próprias dos materiais auxiliares.
"""

import json
import os
import shutil
import subprocess
import time
import uuid
from copy import deepcopy
from pathlib import Path

# Marcador que o CapCut usa para a pasta do próprio rascunho
PLACEHOLDER = "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"
# Tamanho da tela e quadros por segundo do projeto
CANVAS_WIDTH, CANVAS_HEIGHT, FPS = 1920, 1080, 30
# Microssegundos por segundo: unidade de tempo do CapCut
MICROSECONDS = 1_000_000


def new_id():
    """Identificador no formato do CapCut: UUID em maiúsculas.

    Returns:
        str: O identificador.
    """
    return str(uuid.uuid4()).upper()


def to_us(seconds):
    """Segundos → microssegundos.

    Args:
        seconds (float): Tempo, em segundos.

    Returns:
        int: Microssegundos.
    """
    return int(round(float(seconds) * MICROSECONDS))


def now_us():
    """Instante atual em microssegundos.

    Returns:
        int: Microssegundos.
    """
    return int(time.time() * MICROSECONDS)


def to_frames(seconds):
    """Segundos → quadros inteiros.

    Args:
        seconds (float): Tempo, em segundos.

    Returns:
        int: Quadros.
    """
    return int(round(float(seconds) * FPS))


def frames_to_us(frames, fps=FPS):
    """Quadros → microssegundos.

    Args:
        frames (int): Quadros.
        fps (float): Quadros por segundo.

    Returns:
        int: Microssegundos.
    """
    return int(round(frames * MICROSECONDS / fps))


def span(start, duration):
    """Intervalo no formato do CapCut, em microssegundos.

    Args:
        start (int): Início, em microssegundos.
        duration (int): Duração, em microssegundos.

    Returns:
        dict: O intervalo.
    """
    return {"start": start, "duration": duration}


def span_end(segment):
    """Fim do segmento na linha do tempo, em microssegundos.

    Args:
        segment (dict): Segmento do rascunho.

    Returns:
        int: Microssegundos.
    """
    return segment["target_timerange"]["start"] + segment["target_timerange"]["duration"]


def compact_json(data):
    """JSON sem espaços, como o CapCut grava.

    Args:
        data (Any): Conteúdo a gravar.

    Returns:
        str: O texto.
    """
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def probe_video(path):
    """(duração em segundos, largura, altura) de um vídeo; sem trilha de vídeo, vale o tamanho do quadro.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        tuple: Duração, largura e altura.
    """
    command = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", str(path)]
    report = json.loads(subprocess.run(command, capture_output=True, text=True).stdout or "{}")
    stream = (report.get("streams") or [{}])[0]
    duration = float((report.get("format") or {}).get("duration") or 0)
    return duration, int(stream.get("width") or CANVAS_WIDTH), int(stream.get("height") or CANVAS_HEIGHT)


def audio_duration(path):
    """Duração em segundos; 0 se não der para ler.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        float: Segundos.
    """
    command = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]
    return float(subprocess.run(command, capture_output=True, text=True).stdout.strip() or 0)


def copy_media(source, target):
    """Põe a mídia no rascunho sem recodificar. Arquivo já copiado (precopy_media.py) é aproveitado.

    No macOS usa clonagem do APFS, que não ocupa espaço; com CAPCUT_TEST=1, só um atalho.

    Args:
        source (Path): Arquivo de origem.
        target (Path): Destino no rascunho.
    """
    source, target = Path(source), Path(target)
    if not (target.exists() and target.stat().st_size == source.stat().st_size):
        if os.environ.get("CAPCUT_TEST") == "1":
            target.symlink_to(source.absolute())
        elif subprocess.run(["cp", "-c", str(source), str(target)], capture_output=True).returncode != 0:
            shutil.copy2(source, target)
    if target.stat().st_size != source.stat().st_size:
        raise SystemExit(f"cópia incompleta: {source}")


def cover_scale(width, height):
    """Escala para preencher a tela sem barras. No CapCut, 1.0 é o vídeo inteiro contido na tela.

    Args:
        width (int): Largura, em pixels.
        height (int): Altura, em pixels.

    Returns:
        float: A escala.
    """
    ratios = CANVAS_WIDTH / width, CANVAS_HEIGHT / height
    return round(max(ratios) / min(ratios), 4)


def index_materials(materials):
    """Mapa id -> (lista, material).

    Args:
        materials (dict): Materiais do rascunho, por tipo.

    Returns:
        dict: Lista e material por identificador.
    """
    return {item["id"]: (group, item) for group, items in materials.items() if isinstance(items, list) for item in items if isinstance(item, dict) and "id" in item}


class DraftFactory:
    """Cria materiais e segmentos novos a partir dos modelos de um rascunho."""

    def __init__(self, model):
        """`model` é o JSON do rascunho-modelo: duas trilhas de vídeo (principal e sobreposta) e uma de áudio.

        Args:
            model (dict): Modelo a copiar.
        """
        video_tracks = [track for track in model["tracks"] if track["type"] == "video"]
        self.video_track, self.overlay_track = video_tracks[:2]
        self.audio_track = next(track for track in model["tracks"] if track["type"] == "audio")
        self._model_index = index_materials(model["materials"])
        # Materiais do rascunho novo: mesmas listas do modelo, vazias
        self.materials = {group: [] if isinstance(items, list) else deepcopy(items) for group, items in model["materials"].items()}

    def _clone_extras(self, segment, speed=None):
        """Copia os materiais auxiliares de um segmento-modelo e devolve os ids novos.

        Args:
            segment (dict): Segmento-modelo.
            speed (float): Velocidade; 1 é a normal.

        Returns:
            list: Os identificadores.
        """
        references = []
        for reference in segment.get("extra_material_refs") or []:
            if reference not in self._model_index:
                continue
            group, extra = self._model_index[reference]
            clone = {**deepcopy(extra), "id": new_id()}
            if group == "speeds" and speed is not None:
                # O CapCut exige o mesmo valor aqui e no segmento
                clone["speed"] = float(speed)
            self.materials.setdefault(group, []).append(clone)
            references.append(clone["id"])
        return references

    def add_video(self, name, duration, width, height, overlay=False, label=None, has_audio=False):
        """Registra um vídeo que está em media/ e devolve o id do material. `duration` em segundos.

        Args:
            name (str): Arquivo em media/.
            duration (float): Duração, em segundos.
            width (int): Largura, em pixels.
            height (int): Altura, em pixels.
            overlay (bool): Usa o modelo da trilha sobreposta.
            label (Optional[str]): Nome mostrado no CapCut.
            has_audio (bool): O vídeo tem som.

        Returns:
            str: O identificador.
        """
        track = self.overlay_track if overlay else self.video_track
        _, model = self._model_index[track["segments"][0]["material_id"]]
        material = {
            **deepcopy(model), "id": new_id(), "duration": to_us(duration), "path": f"{PLACEHOLDER}/media/{name}", "material_name": label or name,
            "width": width, "height": height, "has_audio": has_audio, "type": "video",
        }
        self.materials["videos"].append(material)
        return material["id"]

    def video_segment(self, material_id, source, target, speed=1.0, scale=1.0, layer=0, overlay=False, volume=0.0):
        """Segmento de vídeo, mudo por padrão. `source` e `target` são intervalos do CapCut.

        Args:
            material_id (str): Identificador do material.
            source (dict): Intervalo na fonte.
            target (dict): Intervalo na linha do tempo.
            speed (float): Velocidade; 1 é a normal.
            scale (float): Fator de escala.
            layer (int): Ordem na tela.
            overlay (bool): Usa o modelo da trilha sobreposta.
            volume (float): Volume linear; 1 é o original.

        Returns:
            dict: O segmento.
        """
        model = (self.overlay_track if overlay else self.video_track)["segments"][0]
        segment = {**deepcopy(model), "clip": deepcopy(model.get("clip") or {})}
        segment["clip"]["scale"] = {"x": scale, "y": scale}
        segment.update(
            id=new_id(), material_id=material_id, extra_material_refs=self._clone_extras(model, speed), source_timerange=source, target_timerange=target,
            render_timerange=span(0, 0), volume=volume, speed=speed, render_index=layer, track_render_index=layer,
        )
        return segment

    def audio_segment(self, name, duration, target=None, volume=1.0):
        """Registra um áudio de media/ e devolve o segmento dele. `duration` e `target` em microssegundos.

        Args:
            name (str): Arquivo em media/.
            duration (int): Duração, em microssegundos.
            target (dict): Intervalo na linha do tempo.
            volume (float): Volume linear; 1 é o original.

        Returns:
            dict: O segmento.
        """
        model = self.audio_track["segments"][0]
        _, model_material = self._model_index[model["material_id"]]
        material = {**deepcopy(model_material), "id": new_id(), "duration": duration, "path": f"{PLACEHOLDER}/media/{name}", "name": name, "type": "extract_music"}
        self.materials["audios"].append(material)
        whole = target or span(0, duration)
        return {
            **deepcopy(model), "id": new_id(), "material_id": material["id"], "extra_material_refs": self._clone_extras(model),
            "source_timerange": span(0, whole["duration"]), "target_timerange": whole, "volume": volume,
        }

    def track(self, name, segments, kind="video"):
        """Trilha nova com os segmentos dados. `kind`: video, overlay ou audio.

        Args:
            name (str): Nome.
            segments (list): Segmentos.
            kind (str): Tipo.

        Returns:
            dict: A trilha.
        """
        model = {"video": self.video_track, "overlay": self.overlay_track, "audio": self.audio_track}[kind]
        return {**deepcopy(model), "id": new_id(), "name": name, "segments": segments}
