"""Chaves e opções da skill, lidas do ambiente ou do arquivo .env na raiz dela."""

import os
from pathlib import Path

# Maior arquivo que vai para o Telegram (2 GB, em bytes). Vale também para entrar na biblioteca, senão o vídeo ficaria sem backup
TELEGRAM_MAX_BYTES = 2_000_000_000

# Arquivo com as chaves; fica fora do git, e o .env.example mostra os nomes
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def read_env(path=ENV_FILE):
    """Lê um arquivo de linhas NOME=valor.

    Args:
        path (Path): O arquivo. Pode não existir.

    Returns:
        dict: Os valores por nome, sem as linhas vazias e os comentários.
    """
    if not Path(path).exists():
        return {}
    lines = (line.strip() for line in Path(path).read_text(encoding="utf8").splitlines())
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {name.strip(): value.strip().strip("\"'") for name, value in pairs}


def get_setting(name, default=None):
    """Valor de uma opção. A variável de ambiente vale mais que o .env.

    Args:
        name (str): Nome da opção, como GROQ_API_KEY.
        default (Optional[str]): Valor usado quando ela não existe ou está vazia.

    Returns:
        Optional[str]: O valor encontrado.
    """
    return os.environ.get(name) or read_env(ENV_FILE).get(name) or default
