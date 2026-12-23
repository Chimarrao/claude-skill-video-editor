#!/usr/bin/env python3
"""Gera o banco PÚBLICO (database/assets.publico.db) a partir do privado (database/assets.db).

O banco público só tem as linhas das imagens de images/public (versionadas no git) e as variações de lista.
Transcrições, vídeos e tudo que mora em images/private ficam de fora. Nenhuma imagem é criada, movida ou apagada aqui.
"""

import os
import shutil
import sqlite3
import sys
import tempfile

# Raiz da skill
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Banco privado (origem) e público (destino)
PRIVATE_DB = os.path.join(ROOT, "database", "assets.db")
# Banco que vai para o GitHub
PUBLIC_DB = os.path.join(ROOT, "database", "assets.publico.db")
# Tabelas que nunca vão para o repositório
PRIVATE_TABLES = ("transcripts", "videos")


def build(private_db=PRIVATE_DB, public_db=PUBLIC_DB):
    """Copia o banco privado, remove o que é privado e grava o público. Devolve quantas imagens ficaram.

    Args:
        private_db (Path): Banco privado.
        public_db (Path): Banco público a gravar.

    Returns:
        int: Quantidade de imagens.
    """
    with tempfile.TemporaryDirectory() as folder:
        # Trabalha numa cópia temporária: o banco privado nunca é alterado
        work_db = os.path.join(folder, "public.db")
        shutil.copyfile(private_db, work_db)
        connection = sqlite3.connect(work_db)
        for table in PRIVATE_TABLES:
            connection.execute(f"DROP TABLE IF EXISTS {table}")
        connection.execute("DELETE FROM assets WHERE COALESCE(file, '') NOT LIKE 'images/public/%'")
        connection.commit()
        connection.execute("VACUUM")
        count = connection.execute("SELECT COUNT(*) FROM assets").fetchone()[0]
        connection.close()
        shutil.copyfile(work_db, public_db)
    return count


def main():
    """Linha de comando; sem banco privado não há o que fazer (clone novo do repositório).

    Returns:
        int: Código de saída.
    """
    if not os.path.exists(PRIVATE_DB):
        print("build_public_db: sem database/assets.db (nada a fazer)")
        return 0
    count = build()
    print(f"build_public_db: {count} imagens públicas; {os.path.getsize(PUBLIC_DB) / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
