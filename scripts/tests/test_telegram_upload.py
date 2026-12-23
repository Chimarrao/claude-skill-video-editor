#!/usr/bin/env python3
"""TESTE DE VERDADE do Telegram Drive: envia uma imagem pequena para a pasta da skill e confere se ela chegou inteira. Não apaga nada.

Uso: python test_telegram_upload.py [imagem]     sem imagem, usa uma logo da biblioteca pública
Roda no computador onde o Telegram Drive está aberto. Fica fora da suíte automática, porque envia um arquivo.
"""

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "backup"))

from telegram_drive import DriveError, TelegramDrive  # noqa: E402

# Imagem enviada quando nenhuma é dada
SAMPLE = ROOT / "images/public/logos/debian"
# Tentativas de achar o arquivo na listagem, que demora a se atualizar
CHECKS = 5


def main():
    """Envia a imagem e procura por ela na pasta.

    Returns:
        int: 0 se ela chegou, 1 se não.
    """
    image = Path(sys.argv[1]) if len(sys.argv) > 1 else min(SAMPLE.glob("*.png"), key=lambda path: path.stat().st_size)
    name, size = f"teste_{image.name}", image.stat().st_size
    try:
        drive = TelegramDrive()
        print(f"pasta {drive.folder} encontrada; enviando {name} ({size / 1000:.0f} KB)...", flush=True)
        number = drive.upload(image, name)
        for _ in range(CHECKS):
            if any(file["id"] == number for file in drive.list_files()):
                print(f"OK: {name} chegou inteira, com o número {number}")
                return 0
            time.sleep(3)
    except DriveError as error:
        print("!!", error)
        return 1
    print(f"!! {name} foi aceita, com o número {number}, mas não apareceu na listagem")
    return 1


if __name__ == "__main__":
    sys.exit(main())
