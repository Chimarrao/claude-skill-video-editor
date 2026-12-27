"""Corte da propaganda: onde a voz para, onde retoma e quanto o resto do vídeo desloca.

A propaganda entra no silêncio depois da frase `promo_apos`. A voz termina um respiro depois da última palavra e retoma um
pouco antes da próxima; o silêncio entre os dois pontos é removido, então não sobra "som vazio". Os tempos vêm do config.json.
"""

from dataclasses import dataclass

import anchors
import project

# Preferências do canal para a propaganda
_SILENCE = project.channel_config()["montagem"]["propaganda"]
# Respiro depois da última palavra, em segundos
TAIL = _SILENCE["silencio_antes"]
# Antecedência com que a voz retoma, em segundos
LEAD = _SILENCE["silencio_depois"]
# Limites do gate: silêncio máximo antes e depois da propaganda
MAX_TAIL = _SILENCE["maximo_antes"]
# Maior silêncio antes da fala que retoma, em segundos
MAX_LEAD = _SILENCE["maximo_depois"]
# Instante "infinito" usado quando o vídeo não tem propaganda: nada vem depois dele
NEVER = 1e6


@dataclass(frozen=True)
class PromoCut:
    """Pontos do corte, em segundos do áudio original."""

    stop: float  # a voz para aqui e a propaganda começa
    resume: float  # a voz retoma daqui
    last_word_end: float  # fim da última palavra antes do corte
    next_word_start: float  # início da primeira palavra depois do corte
    duration: float = 0.0  # duração da propaganda

    @property
    def exists(self):
        """True se o vídeo tem propaganda.

        Returns:
            bool: True se tem.
        """
        return self.stop < NEVER

    @property
    def shift(self):
        """Quanto tudo que vem depois do corte anda para a frente.

        Returns:
            float: Segundos.
        """
        return self.duration - (self.resume - self.stop) if self.exists else 0.0

    def to_final(self, time):
        """Converte um instante do áudio original para o tempo do vídeo final.

        Args:
            time (float): Instante, em segundos.

        Returns:
            float: O instante no vídeo final.
        """
        return time if time <= self.stop else time + self.shift


# Corte de um vídeo sem propaganda
NO_PROMO = PromoCut(NEVER, NEVER, NEVER, NEVER)


def phrase_end(words, phrase):
    """Instante em que termina a primeira ocorrência de `phrase` na lista de palavras.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        phrase (str): Frase falada.

    Returns:
        float: O instante.
    """
    position = anchors.find_phrase([anchors.normalize(word["w"]) for word in words], phrase)
    if position is None:
        raise project.ProjectError(f"frase promo_apos não achada na transcrição: {phrase}")
    return words[position + len(anchors.phrase_tokens(phrase)) - 1]["e"]


def compute_cut(words, phrase, duration=0.0):
    """Calcula o corte a partir das palavras da transcrição e da frase falada antes da propaganda.

    Args:
        words (list): Palavras da transcrição, com texto e tempos.
        phrase (str): Frase falada.
        duration (float): Duração, em segundos.

    Returns:
        PromoCut: O corte.
    """
    split = phrase_end(words, phrase)
    before = [word for word in words if word["e"] <= split + 0.02]
    after = [word for word in words if word["s"] >= split - 0.001]
    if not after:
        raise project.ProjectError("a propaganda não pode ficar no fim do vídeo: não há fala depois dela")
    last_end = before[-1]["e"]
    next_start = after[0]["s"]
    # Silêncio curto: divide ao meio em vez de avançar sobre a próxima palavra
    stop = round(min(last_end + TAIL, (last_end + next_start) / 2), 2)
    resume = round(max(next_start - LEAD, stop), 2)
    return PromoCut(stop, resume, last_end, next_start, duration)


def cut_problems(cut):
    """Gate do silêncio em volta da propaganda: lista de problemas (vazia = certo).

    Args:
        cut (PromoCut): Corte da propaganda.

    Returns:
        list: Os problemas.
    """
    if not cut.exists:
        return []
    problems = []
    if cut.stop - cut.last_word_end > MAX_TAIL + 1e-6:
        problems.append(f"sobram {cut.stop - cut.last_word_end:.2f}s de silêncio antes da propaganda (máx {MAX_TAIL})")
    if cut.next_word_start - cut.resume > MAX_LEAD + 1e-6:
        problems.append(f"sobram {cut.next_word_start - cut.resume:.2f}s de silêncio ao retomar a voz (máx {MAX_LEAD})")
    return problems


def project_cut():
    """Corte do projeto atual, com a duração real da peça do patrocinador.

    Returns:
        PromoCut: O corte.
    """
    config = project.load_config()
    piece = config.get("promo")
    if not piece:
        return NO_PROMO
    if not config.get("promo_apos"):
        raise project.ProjectError("projeto.json tem promo mas não tem promo_apos (frase falada antes dela)")
    duration = project.media_duration(project.promo_files(piece)["video"])
    return compute_cut(anchors.load_words(), config["promo_apos"], duration)


def main():
    """Mostra o corte calculado e o resultado do gate.

    Returns:
        int: 1 se houver problema.
    """
    cut = project_cut()
    if not cut.exists:
        print("vídeo sem propaganda")
        return 0
    problems = cut_problems(cut)
    print(f"voz para em {cut.stop}s, retoma em {cut.resume}s; propaganda de {cut.duration:.1f}s; resto desloca {cut.shift:.2f}s")
    print("\n".join(f"!! {problem}" for problem in problems) or "GATE CORTE DA PROPAGANDA: ok")
    return 1 if problems else 0


if __name__ == "__main__":
    project.run_cli(main)
