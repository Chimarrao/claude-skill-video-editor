"""Padrões de código da skill: docblocks, sintaxe, portabilidade e scripts que respondem a --help."""

import ast
import re
import shutil
import subprocess

import pytest
from helpers import ROOT, run_script

SKIPPED = ("node_modules", "/venv", "private", "_lixo", "/dist/", "/data/")


def files(suffix):
    """Arquivos da skill com a extensão dada.

    Args:
        suffix (str): A extensão.

    Returns:
        list: Os arquivos.
    """
    return sorted(path for path in ROOT.rglob(f"*{suffix}") if path.is_file() and not any(part in f"/{path.relative_to(ROOT)}" for part in SKIPPED))


PYTHON, SHELL = files(".py"), files(".sh")


def name_of(path):
    """Caminho curto, para o nome do teste.

    Args:
        path (Path): Caminho do arquivo.

    Returns:
        str: O caminho.
    """
    return str(path.relative_to(ROOT))


@pytest.mark.parametrize("path", PYTHON, ids=name_of)
def test_python_has_docblocks(path):
    """Todo módulo, classe e função tem docblock."""
    tree = ast.parse(path.read_text(encoding="utf8"))
    missing = [] if ast.get_docstring(tree) else ["(módulo)"]
    missing += [node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not ast.get_docstring(node)]
    assert not missing


def returns_value(function):
    """Diz se a função devolve algo, sem contar as funções dentro dela.

    Args:
        function (ast.FunctionDef): A função.

    Returns:
        bool: True se há um return com valor ou um yield.
    """
    pending = list(function.body)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        if isinstance(node, (ast.Yield, ast.YieldFrom)) or (isinstance(node, ast.Return) and node.value is not None):
            return True
        pending += ast.iter_child_nodes(node)
    return False


def undocumented(function):
    """O que falta no docblock de uma função, no estilo do Google.

    Args:
        function (ast.FunctionDef): A função.

    Returns:
        list: Parâmetros sem descrição, e Returns quando ele falta.
    """
    text = ast.get_docstring(function) or ""
    arguments = [*function.args.posonlyargs, *function.args.args, function.args.vararg, *function.args.kwonlyargs, function.args.kwarg]
    # o usuário conectado chega sozinho em toda rota do painel
    names = [argument.arg for argument in arguments if argument and argument.arg not in ("self", "cls", "user")]
    described = re.findall(r"^\s+\*{0,2}(\w+)(?: \([^\n]+\))?: \S", text.partition("Args:")[2], re.MULTILINE)
    missing = [name for name in names if name not in described]
    return missing + ([] if not returns_value(function) or re.search(r"^(Returns|Yields):$", text, re.MULTILINE) else ["Returns"])


@pytest.mark.parametrize("path", PYTHON, ids=name_of)
def test_docblock_describes_arguments(path):
    """Todo parâmetro e todo retorno está descrito. Ficam de fora os testes e as fixtures, cujos parâmetros são nomes do pytest."""
    problems = {}
    for node in ast.walk(ast.parse(path.read_text(encoding="utf8"))):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("test_") and "fixture" not in "".join(map(ast.dump, node.decorator_list)):
            if undocumented(node):
                problems[node.name] = undocumented(node)
    assert not problems


@pytest.mark.parametrize("path", [path for path in PYTHON if "tests" not in path.parts], ids=name_of)
def test_constants_have_comments(path):
    """Toda constante de módulo tem um comentário, na linha dela ou acima."""
    text = path.read_text(encoding="utf8")
    lines, missing = text.splitlines(), []
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign):
            names = [name.id for target in node.targets for name in getattr(target, "elts", [target]) if isinstance(name, ast.Name)]
            is_constant = bool(names) and all(re.fullmatch(r"_?[A-Z][A-Z0-9_]+", name) for name in names)
            if is_constant and "#" not in lines[node.lineno - 1] and not lines[node.lineno - 2].strip().startswith("#"):
                missing += names
    assert not missing


@pytest.mark.parametrize("path", SHELL, ids=name_of)
def test_shell_script(path):
    """Shell: sintaxe certa, comentário de uso no topo e nada que só exista num dos sistemas."""
    text = path.read_text(encoding="utf8")
    assert subprocess.run(["bash", "-n", str(path)]).returncode == 0
    assert text.startswith("#!/usr/bin/env bash\n# ")
    # readlink -f, grep -P, date -d e sed -i sem sufixo se comportam diferente no macOS e no Linux
    code = "\n".join(line for line in text.splitlines() if not line.strip().startswith("#"))
    assert not re.search(r"readlink -f|grep -[a-zA-Z]*P|date -d|sed -i [^'\"]|mapfile|readarray|declare -A", code)


@pytest.mark.skipif(not shutil.which("shellcheck"), reason="precisa do shellcheck")
def test_shellcheck():
    """O shellcheck não aponta nada."""
    result = subprocess.run(["shellcheck", "-e", "SC1091,SC2154", *map(str, SHELL)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("path", PYTHON + SHELL, ids=name_of)
def test_no_personal_path(path):
    """Nenhum caminho do computador de alguém ficou no código."""
    if path.name != "test_code_quality.py":
        assert not re.search(r"/Users/[a-z]+/|/sessions/[a-z]", path.read_text(encoding="utf8"))


COMMAND_LINE = [path for path in PYTHON if "ArgumentParser(" in path.read_text(encoding="utf8") and "tests" not in path.parts]


@pytest.mark.parametrize("path", COMMAND_LINE, ids=name_of)
def test_help(path):
    """Todo script com opções abre a ajuda, ou seja, importa tudo sem erro."""
    result = run_script(name_of(path), "--help", check=False)
    missing = re.search(r"No module named '(torch|transformers|faster_whisper|onnxruntime|soundfile|torchaudio)", result.stderr)
    if missing:
        pytest.skip(f"precisa de {missing.group(1)}")
    assert result.returncode == 0, result.stderr
    assert "usage" in result.stdout.lower()
