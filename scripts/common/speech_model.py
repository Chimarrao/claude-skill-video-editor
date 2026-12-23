"""Modelo de transcrição usado neste computador. A qualidade vale mais que a velocidade: só entram os modelos large."""

# Modelo padrão
LOCAL_MODEL = "large-v3"


def pick_local_model(requested=None):
    """Escolhe o modelo local.

    Args:
        requested (Optional[str]): Modelo pedido, como large-v2. Um menor que large é trocado pelo padrão, com um aviso.

    Returns:
        str: Nome do modelo.
    """
    if not requested:
        return LOCAL_MODEL
    is_full_large = "large" in requested and "turbo" not in requested and "distil" not in requested
    if is_full_large:
        return requested
    print(f"modelo {requested} ignorado: a transcrição usa sempre o {LOCAL_MODEL}")
    return LOCAL_MODEL
