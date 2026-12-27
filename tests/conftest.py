"""Prepara o caminho de importação antes de qualquer teste."""

import os

# Os testes conferem os padrões do código, não as preferências que o usuário puser no config.json
os.environ.setdefault("CHANNEL_CONFIG", "/nao-existe/config.json")

import helpers  # noqa: E402, F401
