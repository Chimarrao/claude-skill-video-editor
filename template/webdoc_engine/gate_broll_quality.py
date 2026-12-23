#!/usr/bin/env python3
"""Gate de resolução: todo B-roll usado no vídeo tem que ter exatamente 1080p.

- abaixo de 1080p reprova, e nunca se amplia: baixar de novo com download_1080.sh ou trocar a fonte;
- acima (1440p, 4K) reprova até converter com convert_to_1080.sh;
- exceção (só existe em 720p) é declarada em blocks.LOWRES_OK = {letra ou ID: motivo} e aparece no relatório.
"""

import project

# Altura exigida, em pixels
REQUIRED_HEIGHT = 1080


def classify_height(height, reason=None):
    """Devolve (situação, explicação): `ok`, `exception` ou `bad`.

    Args:
        height (int): Altura, em pixels.
        reason (Optional[str]): Justificativa da exceção.

    Returns:
        tuple: Situação e explicação.
    """
    if height == REQUIRED_HEIGHT:
        return "ok", ""
    if height > REQUIRED_HEIGHT:
        return "bad", f"{height}p: converter com convert_to_1080.sh"
    if reason:
        return "exception", f"{height}p aceito: {reason}"
    return "bad", f"{height}p: baixar em 1080p (download_1080.sh) ou trocar a fonte; nunca ampliar"


def check(sources, used, exceptions, height_of):
    """Confere as fontes `used`. `height_of` recebe o ID do vídeo e devolve a altura. Devolve (reprovadas, exceções).

    Args:
        sources (dict): Fontes de vídeo, por letra.
        used (set): Letras usadas no plano.
        exceptions (dict): Justificativa por letra.
        height_of (Callable): Devolve a altura de um vídeo.

    Returns:
        tuple: Reprovadas e exceções.
    """
    failed, accepted = [], []
    for letter in sorted(used):
        video_id = sources[letter]
        status, detail = classify_height(height_of(video_id), exceptions.get(letter) or exceptions.get(video_id))
        if status == "bad":
            failed.append((letter, video_id, detail))
        elif status == "exception":
            accepted.append((letter, video_id, detail))
    return failed, accepted


def main():
    """Confere as fontes usadas no plano (ou todas, se ainda não há plano).

    Returns:
        int: 1 se algo reprovar.
    """
    import blocks as config

    plan = project.read_json(project.ANIMATION_DIR / "plan.json")
    used = {clip["src"] for clip in plan["clips"]} if plan else set(config.SRC)
    failed, accepted = check(config.SRC, used, config.LOWRES_OK, lambda video_id: project.video_height(project.find_source(video_id)))
    for item in accepted:
        print("  exceção de qualidade:", *item)
    for item in failed:
        print("  !!", *item)
    print("GATE QUALIDADE B-ROLL:", "REPROVADO" if failed else "ok (1080p)")
    return 1 if failed else 0


if __name__ == "__main__":
    project.run_cli(main)
