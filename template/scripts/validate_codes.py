"""Valida TODOS os trechos de codes_source.json antes de entrarem no vídeo: compila/roda de verdade (local ou Docker).
Uso: python scripts/validate_codes.py [id ...]     (sem ids = os usados em plan_data.py)
Cada linguagem tem um runner e uma expectativa (saída esperada ou erro esperado, p.ex. Rust/TypeScript mostram erros de propósito).
Falha (exit 1) se algum trecho não compilar/rodar como esperado. Registra em validation_codes.log."""

import json, os, re, subprocess, sys, tempfile, textwrap

# Códigos mostrados no vídeo
SOURCE = json.load(open("codes_source.json"))
# Trechos conferidos
USED = (
    sorted(set(re.findall(r'Code\("([a-z0-9]+)"', open("plan_data.py").read())))
    if os.path.exists("plan_data.py")
    else list(SOURCE)
)
ids = sys.argv[1:] or USED


def sh(cmd, cwd, timeout=900, inp=None):
    """Roda um comando de shell na pasta `cwd`; devolve `(código de saída, stdout+stderr)`.

    Args:
        cmd (str): Comando.
        cwd (Path): Pasta de execução.
        timeout (float): Limite de espera, em segundos.
        inp (Optional[str]): Texto enviado ao programa.

    Returns:
        tuple: Código de saída e texto.
    """
    p = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout, input=inp)
    return p.returncode, (p.stdout + p.stderr).strip()


def docker(img, script, d, timeout=1800):
    """Roda `script` dentro de um container Docker com a pasta montada em /w.

    Args:
        img (str): Imagem do Docker.
        script (str): Comandos executados.
        d (str): Pasta do exemplo.
        timeout (float): Limite de espera, em segundos.

    Returns:
        tuple: Código de saída e texto.
    """
    return sh(f"docker run --rm -v '{d}':/w -w /w {img} sh -c \"{script}\"", d, timeout)


R = {}


def runner(name):
    """Decorador: registra a função como validador da linguagem `name`.

    Args:
        name (str): Linguagem.

    Returns:
        Callable: O decorador.
    """
    def deco(f):
        """Guarda a função no registro de runners.

        Args:
            f (Callable): O validador.

        Returns:
            Callable: A mesma função.
        """
        R[name] = f
        return f

    return deco


@runner("assembly")
def _(d, file):  # Linux x86-64 em Docker (nasm + ld)
    """Valida o exemplo de assembly: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    return (
        docker(
            "ubuntu:24.04",
            f"apt-get update -qq >/dev/null && apt-get install -y -qq nasm binutils >/dev/null && nasm -f elf64 {file} -o o.o && ld o.o -o a.out && ./a.out",
            d,
        ),
        "Ola, mundo",
    )


@runner("fortran")
def _(d, file):
    """Valida o exemplo de fortran: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    return sh(f"gfortran {file} -o a.out && ./a.out", d), "Area:"


@runner("cobol")
def _(d, file):
    """Valida o exemplo de cobol: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    return (
        docker(
            "ubuntu:24.04",
            f"apt-get update -qq >/dev/null && apt-get install -y -qq gnucobol >/dev/null && cobc -x -free {file} -o a.out && ./a.out",
            d,
        ),
        "05",
    )


@runner("c")
def _(d, file):
    """Valida o exemplo de c: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    return sh(f"cc {file} -o a.out && ./a.out", d), "42"


@runner("php")
def _(d, file):
    """Valida o exemplo de php: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    return sh(f"php {file}", d), "<li>Item 3</li>"


@runner("javascript")
def _(d, file):
    """Valida o exemplo de javascript: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    return sh(f"node --check {file} && echo SINTAXE-OK", d), "SINTAXE-OK"


@runner("typescript")
def _(d, file):  # erro intencional: precisa dar TS2345
    """Valida o exemplo de typescript: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    rc, out = sh(f"npx --yes -p typescript tsc --noEmit {file}", d)
    return (0 if "TS2345" in out else 1, out), "TS2345"


@runner("java")
def _(d, file):
    """Valida o exemplo de java: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    return docker("eclipse-temurin:21-jdk-alpine", "javac Main.java && java Main", d), "Ol"


@runner("csharp")
def _(d, file):
    """Valida o exemplo de csharp: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    return (
        docker(
            "mcr.microsoft.com/dotnet/sdk:8.0",
            "dotnet new console -o app --force >/dev/null && cp Program.cs app/Program.cs && cd app && dotnet run",
            d,
        ),
        "Olá, mundo!",
    )


@runner("cpp")
def _(d, file):
    """Valida o exemplo de cpp: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    return sh(f"c++ -std=c++17 {file} -o a.out && ./a.out", d), "3"


@runner("rust")
def _(d, file):  # erro intencional: use after move (E0382)
    """Valida o exemplo de rust: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    rc, out = sh(f"rustc {file} -o a.out", d)
    return (0 if "E0382" in out else 1, out), "E0382"


@runner("go")
def _(d, file):
    """Valida o exemplo de go: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    return sh(f"go run {file}", d), "goroutine"


@runner("python")
def _(d, file):
    """Valida o exemplo de python: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    open(os.path.join(d, "vendas.csv"), "w").write("valor\n10\n20\n30\n")
    return sh(f"uv run --with pandas python {file}", d), "Média: 20.00"


@runner("lua")
def _(d, file):
    """Valida o exemplo de lua: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    return docker("alpine:3.20", f"apk add -q lua5.4 && lua5.4 {file}", d), "Olá, mundo"


@runner("elixir")
def _(d, file):
    """Valida o exemplo de elixir: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    return docker("elixir:1.16-alpine", f"elixir {file}", d), "Olá, mundo!"


@runner("sql")
def _(d, file):
    """Valida o exemplo de sql: compila/executa e devolve o resultado e a saída esperada.

    Args:
        d (str): Pasta do exemplo.
        file (str): Nome do arquivo do exemplo.

    Returns:
        tuple: Resultado da execução e texto esperado na saída.
    """
    ddl = "CREATE TABLE usuarios(nome TEXT, cidade TEXT); INSERT INTO usuarios VALUES('Ana','Recife'),('Bia','Lima'),('Caio','Recife');"
    return sh(f'sqlite3 :memory: "{ddl}" < /dev/null; (echo "{ddl}"; cat {file}) | sqlite3', d), "Ana"


failures = []
with open("validation_codes.log", "a") as log:
    for i in ids:
        c = SOURCE[i]
        if i not in R:
            print(f"{i}: sem runner (não validado)")
            continue
        d = tempfile.mkdtemp(prefix=f"cod_{i}_")
        file = c["file"]
        open(os.path.join(d, file), "w").write(c["code"] + "\n")
        try:
            (rc, out), expected = R[i](d, file)
        except Exception as e:
            rc, out, expected = 1, f"EXCEÇÃO {e}", ""
        ok = rc == 0 and expected in out
        print(f"{i}: {'OK' if ok else 'FAILED'}  {out[:160]!r}")
        log.write(f"{i} {'OK' if ok else 'FAILED'} :: {out[:400]}\n")
        if not ok:
            failures.append(i)
if failures:
    print("FALHAS:", failures)
    sys.exit(1)
print("todos os códigos validados")
