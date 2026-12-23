"""Acesso ao Telegram Drive pela API local do aplicativo, que precisa estar aberto e conectado neste computador.

Referência: https://github.com/caamer20/Telegram-Drive/blob/main/REST_API_Documentation.md
"""

import mimetypes
import sys
import urllib.parse
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))

from settings import get_setting  # noqa: E402
from web import HttpError, request_json  # noqa: E402

# Endereço padrão do aplicativo
DEFAULT_URL = "http://127.0.0.1:8550"
# Pasta padrão dos vídeos
DEFAULT_FOLDER = "claude-editor"
# Maior arquivo aceito pelo Telegram, em bytes
MAX_BYTES = 2_000_000_000
# Bytes lidos de cada vez
BLOCK = 1 << 20
# Um envio grande demora: espera de até duas horas
UPLOAD_TIMEOUT = 7200
# Arquivos por página da listagem; o máximo aceito
PAGE_SIZE = 100


class DriveError(Exception):
    """O Telegram Drive está fechado, sem chave ou recusou o pedido."""


def as_list(answer):
    """Tira a lista de uma resposta, venha ela solta ou dentro de um objeto.

    Args:
        answer (Union[list, dict]): Resposta da API.

    Returns:
        list: Os itens.
    """
    if isinstance(answer, list):
        return answer
    return next((answer[key] for key in ("data", "folders", "files") if isinstance(answer.get(key), list)), [])


class FileForm:
    """Formulário de envio lido do disco aos poucos, para um vídeo grande não encher a memória."""

    def __init__(self, path, name, fields):
        """Prepara o começo e o fim do formulário.

        Args:
            path (Path): Arquivo a enviar.
            name (str): Nome que ele terá lá.
            fields (dict): Outros campos.
        """
        boundary = uuid.uuid4().hex
        kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
        head = "".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"\r\n\r\n{value}\r\n' for field, value in fields.items())
        head += f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: {kind}\r\n\r\n'
        self.path, self.head, self.tail = Path(path), head.encode(), f"\r\n--{boundary}--\r\n".encode()
        self.headers = {"Content-Type": f"multipart/form-data; boundary={boundary}", "Content-Length": str(len(self.head) + self.path.stat().st_size + len(self.tail))}

    def __iter__(self):
        """Percorre o formulário em pedaços.

        Yields:
            bytes: O próximo pedaço.
        """
        yield self.head
        with self.path.open("rb") as handle:
            while block := handle.read(BLOCK):
                yield block
        yield self.tail


class TelegramDrive:
    """Pasta do Telegram Drive usada pela skill."""

    def __init__(self, key=None, url=None, folder=None):
        """Lê a configuração. Nenhum pedido é feito aqui.

        Args:
            key (Optional[str]): Chave da API; sem ela, vale TELEGRAM_DRIVE_KEY.
            url (Optional[str]): Endereço do aplicativo; sem ele, vale TELEGRAM_DRIVE_URL.
            folder (Optional[str]): Nome da pasta; sem ele, vale TELEGRAM_DRIVE_FOLDER.

        Raises:
            DriveError: Se faltar a chave.
        """
        self.key = key or get_setting("TELEGRAM_DRIVE_KEY")
        self.url = (url or get_setting("TELEGRAM_DRIVE_URL", DEFAULT_URL)).rstrip("/") + "/api/v1"
        self.folder = folder or get_setting("TELEGRAM_DRIVE_FOLDER", DEFAULT_FOLDER)
        self._folder_id = None
        if not self.key:
            raise DriveError("falta TELEGRAM_DRIVE_KEY no .env")

    def call(self, path, body=None, headers=None, method=None, timeout=60):
        """Faz um pedido.

        Args:
            path (str): Caminho depois de /api/v1.
            body (Union[dict, FileForm, None]): Corpo.
            headers (Optional[dict]): Cabeçalhos extras.
            method (Optional[str]): Método HTTP, quando não é o padrão.
            timeout (float): Limite de espera, em segundos.

        Returns:
            Union[dict, list]: A resposta.

        Raises:
            DriveError: Se o aplicativo não responder ou recusar.
        """
        try:
            return request_json(self.url + path, {"X-API-Key": self.key, **(headers or {})}, body, timeout, method)
        except HttpError as error:
            if error.status == 0:
                raise DriveError(f"o Telegram Drive não respondeu: confira se ele está aberto, com a API ligada ({error.body[:120]})") from error
            raise DriveError(f"o Telegram Drive recusou ({error.status}): {error.body[:200]}") from error

    def folder_id(self):
        """Número da pasta da skill. Ela não é criada sozinha, para um nome errado não espalhar arquivos.

        Returns:
            int: O número.

        Raises:
            DriveError: Se a pasta não existir, ou se houver duas com o mesmo nome.
        """
        if self._folder_id is None:
            found = [folder["id"] for folder in as_list(self.call("/folders")) if folder.get("name") == self.folder]
            if len(found) != 1:
                raise DriveError(f"há {len(found)} pastas chamadas {self.folder} no Telegram Drive: precisa ser uma")
            self._folder_id = found[0]
        return self._folder_id

    def list_files(self):
        """Arquivos da pasta.

        Returns:
            list: Dados de cada um: id, name, size e outros.

        Raises:
            DriveError: Se a lista vier incompleta.
        """
        files, page = [], 1
        while True:
            query = urllib.parse.urlencode({"folder_id": self.folder_id(), "page": page, "limit": PAGE_SIZE, "refresh": "true" if page == 1 else "false"})
            answer = self.call(f"/files?{query}")
            if isinstance(answer, dict) and answer.get("complete") is False:
                raise DriveError("o Telegram Drive devolveu uma lista incompleta: tente de novo")
            files += as_list(answer)
            if not isinstance(answer, dict) or not answer.get("pagination", {}).get("has_next"):
                return files
            page += 1

    def upload(self, path, name=None):
        """Envia um arquivo e confere o tamanho que chegou.

        Args:
            path (Path): O arquivo.
            name (Optional[str]): Nome lá; sem ele, o do arquivo.

        Returns:
            int: Número do arquivo no Telegram Drive.

        Raises:
            DriveError: Se for grande demais, se o envio falhar ou se chegar com outro tamanho.
        """
        size, name = Path(path).stat().st_size, name or Path(path).name
        if size > MAX_BYTES:
            raise DriveError(f"{name} tem {size / 1e9:.2f} GB: o Telegram aceita até 2 GB")
        form = FileForm(path, name, {"folder_id": self.folder_id()})
        answer = self.call("/files", form, form.headers, timeout=UPLOAD_TIMEOUT)
        answer = answer.get("data", answer) if isinstance(answer.get("data", answer), dict) else answer
        # cifrado pelo aplicativo, o arquivo guardado fica um pouco maior que o original
        if not answer.get("encrypted") and answer.get("size") not in (None, size):
            raise DriveError(f"{name} chegou com {answer['size']} de {size} bytes")
        if not answer.get("id"):
            raise DriveError(f"o Telegram Drive não informou o número de {name}")
        return answer["id"]

    def delete(self, file_id, folder_id=None):
        """Apaga um arquivo.

        Args:
            file_id (int): Número do arquivo.
            folder_id (Optional[int]): Pasta dele; sem ela, a da skill.
        """
        self.call(f"/files/{int(file_id)}?folder_id={int(folder_id or self.folder_id())}", method="DELETE")
