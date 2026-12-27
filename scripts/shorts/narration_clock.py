"""Liga o tempo da narração original ao tempo do vídeo montado, mesmo depois de o usuário cortar e deslocar trechos no CapCut."""

from dataclasses import dataclass

# Microssegundos por segundo, a unidade do CapCut
MICROSECONDS = 1_000_000
# Volume abaixo do qual o trecho está mudo
SILENT = 0.01
# Arquivo da narração dentro do rascunho
NARRATION = "voice_narration"


@dataclass
class Piece:
    """Um trecho da narração na linha do tempo; tudo em segundos."""

    start: float  # no vídeo
    end: float  # no vídeo
    source: float  # começo na narração original


class NarrationClock:
    """Converte instantes da narração para instantes do vídeo."""

    def __init__(self, draft):
        """Lê a trilha de narração de um rascunho.

        Args:
            draft (dict): JSON do rascunho.
        """
        paths = {item["id"]: item.get("path") or "" for item in draft["materials"].get("audios", [])}
        self.pieces, self.foreign = [], []
        for track in draft["tracks"]:
            if track["type"] != "audio" or track.get("name") in ("music", "SFX", "SFX hits"):
                continue
            for segment in track["segments"]:
                span, source = segment["target_timerange"], segment.get("source_timerange") or {"start": 0}
                start, end = span["start"] / MICROSECONDS, (span["start"] + span["duration"]) / MICROSECONDS
                if NARRATION not in paths.get(segment["material_id"], ""):
                    # Outra voz no meio da narração: a propaganda
                    self.foreign.append((start, end))
                elif segment.get("volume", 1) > SILENT:
                    self.pieces.append(Piece(start, end, source["start"] / MICROSECONDS))
        self.pieces.sort(key=lambda piece: piece.start)

    def to_video(self, moment):
        """Instante do vídeo em que uma parte da narração é ouvida.

        Args:
            moment (float): Instante na narração original.

        Returns:
            Optional[float]: O instante, ou None se o trecho foi cortado.
        """
        for piece in self.pieces:
            if piece.source - 0.02 <= moment <= piece.source + piece.end - piece.start + 0.02:
                return piece.start + moment - piece.source
        return None

    def words(self, transcription):
        """Palavras que ficaram no vídeo, já no tempo dele.

        Args:
            transcription (dict): Transcrição da narração original.

        Returns:
            list: Dicionários com w, s e e, em ordem.
        """
        kept = []
        for segment in transcription["segments"]:
            for word in segment.get("words", []):
                start, end = self.to_video(word["s"]), self.to_video(word["e"])
                if start is not None and end is not None and end >= start:
                    kept.append({"w": word["w"], "s": round(start, 3), "e": round(end, 3)})
        return sorted(kept, key=lambda word: word["s"])

    def has_foreign_voice(self, start, end):
        """True se outra voz (a propaganda) toca nesse trecho.

        Args:
            start (float): Começo, em segundos do vídeo.
            end (float): Fim.

        Returns:
            bool: True se toca.
        """
        return any(first < end and last > start for first, last in self.foreign)
