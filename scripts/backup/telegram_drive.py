"""Acesso ao Telegram Drive pela API local do aplicativo, que precisa estar aberto e conectado neste computador.

A API falha bastante: toda operação tenta de novo sozinha, o envio confere se o arquivo já chegou antes de repetir, e o download continua de onde parou.

Referência: https://github.com/caamer20/Telegram-Drive/blob/main/REST_API_Documentation.md
"""

import http.client
import mimetypes
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))

from settings import TELEGRAM_MAX_BYTES, get_setting  # noqa: E402
from web import HttpError, request_json  # noqa: E402

# Endereço padrão do aplicativo
DEFAULT_URL = "http://127.0.0.1:8550"
# Pasta padrão dos vídeos
DEFAULT_FOLDER = "claude-editor"
# Bytes lidos de cada vez
BLOCK = 1 << 20
# Um envio grande demora: espera de até duas horas
UPLOAD_TIMEOUT = 7200
# Arquivos por página da listagem; o máximo aceito
PAGE_SIZE = 100
# Esperas entre as tentativas, em segundos
RETRY_WAITS = (2, 5, 15, 30, 60)
# O mesmo, quando o Telegram pede calma: insistir logo só prolonga o limite
COOLDOWN_WAITS = (120, 300, 600, 900, 900)
# Sinais, na resposta, de que o Telegram está limitando a conta
COOLDOWN_SIGNS = ("FLOOD", "TELEGRAM_COOLDOWN")
# Código de falha antes de publicar: o arquivo com certeza não chegou à pasta
NOT_SENT = "UPLOAD_FAILED"
# Respostas que podem dar certo na próxima vez; 0 é falta de resposta
TRANSIENT = (0, 408, 425, 429, 500, 502, 503, 504)
# Um download parado por este tempo, em segundos, é retomado
DOWNLOAD_TIMEOUT = 120
# Código de arquivo que não existe
NOT_FOUND = 404


class DriveError(Exception):
    """O Telegram Drive está fechado, sem chave ou recusou o pedido.

    Attributes:
        status (Optional[int]): Código HTTP; 0 sem resposta e None quando o erro não veio da API.
        transient (bool): Vale a pena tentar de novo.
        cooling (bool): O Telegram está limitando a conta.
        not_sent (bool): O envio falhou antes de o arquivo ser publicado.
    """

    def __init__(self, message, status=None, transient=None):
        """Guarda a mensagem e o código.

        Args:
            message (str): Texto mostrado ao usuário.
            status (Optional[int]): Código HTTP.
            transient (Optional[bool]): Vale tentar de novo; None decide pelo código.
        """
        super().__init__(message)
        self.status = status
        self.transient = status in TRANSIENT if transient is None else transient
        self.cooling = any(sign in message for sign in COOLDOWN_SIGNS)
        self.not_sent = NOT_SENT in message


def translate(error):
    """Explica um erro da API.

    Args:
        error (HttpError): O erro original.

    Returns:
        DriveError: O erro com uma mensagem clara.
    """
    if error.status == 0:
        return DriveError(f"o Telegram Drive não respondeu: confira se ele está aberto, com a API ligada ({error.body[:120]})", 0)
    return DriveError(f"o Telegram Drive recusou ({error.status}): {error.body[:200]}", error.status)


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

    def __init__(self, path, name, fields, progress=None):
        """Prepara o começo e o fim do formulário.

        Args:
            path (Path): Arquivo a enviar.
            name (str): Nome que ele terá lá.
            fields (dict): Outros campos.
            progress (Optional[Callable]): Recebe a fração já lida, de 0 a 1.
        """
        self.progress = progress or (lambda fraction: None)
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
        size, done = self.path.stat().st_size, 0
        with self.path.open("rb") as handle:
            while block := handle.read(BLOCK):
                yield block
                done += len(block)
                self.progress(done / size)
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
        # Aviso opcional antes de esperar o limite do Telegram: recebe os segundos
        self.on_wait = None
        if not self.key:
            raise DriveError("falta TELEGRAM_DRIVE_KEY no .env")

    def attempt(self, action, waits=RETRY_WAITS):
        """Repete uma ação enquanto o erro for passageiro.

        Args:
            action (Callable): A ação, sem parâmetros.
            waits (tuple): Espera antes de cada nova tentativa, em segundos.

        Returns:
            Any: O que a ação devolver.

        Raises:
            DriveError: Se o erro for definitivo, ou se todas as tentativas falharem.
        """
        for number, wait in enumerate((*waits, None)):
            try:
                return action()
            except DriveError as error:
                if wait is None or not error.transient:
                    raise
                if error.cooling:
                    wait = COOLDOWN_WAITS[min(number, len(COOLDOWN_WAITS) - 1)]
                    if self.on_wait:
                        self.on_wait(wait)
                    print(f"   o Telegram limitou a velocidade desta conta: nova tentativa em {wait // 60} min ({error})", flush=True)
                else:
                    print(f"   tentando de novo em {wait} s: {error}", flush=True)
                time.sleep(wait)
        return None

    def call(self, path, body=None, headers=None, method=None, timeout=60, waits=RETRY_WAITS):
        """Faz um pedido, com novas tentativas.

        Args:
            path (str): Caminho depois de /api/v1.
            body (Union[dict, FileForm, None]): Corpo.
            headers (Optional[dict]): Cabeçalhos extras.
            method (Optional[str]): Método HTTP, quando não é o padrão.
            timeout (float): Limite de espera, em segundos.
            waits (tuple): Espera antes de cada nova tentativa; vazia tenta uma vez só.

        Returns:
            Union[dict, list]: A resposta.

        Raises:
            DriveError: Se o aplicativo não responder ou recusar.
        """

        def request():
            """Um pedido.

            Returns:
                Union[dict, list]: A resposta.
            """
            try:
                return request_json(self.url + path, {"X-API-Key": self.key, **(headers or {})}, body, timeout, method)
            except HttpError as error:
                raise translate(error) from error

        return self.attempt(request, waits)

    def is_open(self):
        """Diz se o aplicativo responde neste computador.

        Returns:
            bool: True se responde.
        """
        try:
            self.call("/health", timeout=5, waits=())
        except DriveError:
            return False
        return True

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
                raise DriveError("o Telegram Drive devolveu uma lista incompleta: tente de novo", transient=True)
            files += as_list(answer)
            if not isinstance(answer, dict) or not answer.get("pagination", {}).get("has_next"):
                return files
            page += 1

    def get(self, file_id, folder_id=None):
        """Dados de um arquivo, perguntados na hora.

        Args:
            file_id (int): Número do arquivo.
            folder_id (Optional[int]): Pasta dele; sem ela, a da skill.

        Returns:
            Optional[dict]: Os dados, ou None se ele não existir mais.
        """
        try:
            return self.call(f"/files/{int(file_id)}?folder_id={int(folder_id or self.folder_id())}")
        except DriveError as error:
            if error.status == NOT_FOUND:
                return None
            raise

    def find(self, name, size):
        """Procura um arquivo inteiro na pasta.

        Args:
            name (str): Nome dele.
            size (int): Tamanho, em bytes.

        Returns:
            Optional[int]: O número do arquivo, ou None.
        """
        return next((file["id"] for file in self.list_files() if (file["name"], file["size"]) == (name, size)), None)

    def upload(self, path, name=None, progress=None):
        """Envia um arquivo e confere se ele chegou inteiro.

        Args:
            path (Path): O arquivo.
            name (Optional[str]): Nome lá; sem ele, o do arquivo.
            progress (Optional[Callable]): Recebe a fração enviada, de 0 a 1.

        Returns:
            int: Número do arquivo no Telegram Drive.

        Raises:
            DriveError: Se for grande demais ou se nenhuma tentativa der certo.
        """
        size, name = Path(path).stat().st_size, name or Path(path).name
        if size > TELEGRAM_MAX_BYTES:
            raise DriveError(f"{name} tem {size / 1e9:.2f} GB: o limite de envio ao Telegram é de 2 GB")
        folder, doubtful = self.folder_id(), []

        def send():
            """Uma tentativa. Se a anterior pode ter chegado, confere antes, para não duplicar.

            Returns:
                int: Número do arquivo.
            """
            arrived = self.find(name, size) if doubtful else None
            if arrived:
                return arrived
            form = FileForm(path, name, {"folder_id": folder}, progress)
            doubtful[:] = [True]
            try:
                answer = self.call("/files", form, form.headers, timeout=UPLOAD_TIMEOUT, waits=())
            except DriveError as error:
                if error.not_sent:
                    doubtful.clear()
                raise
            stored = self.get(answer["id"], folder) if answer.get("id") else None
            if not stored:
                raise DriveError(f"{name} não apareceu na pasta depois do envio", transient=True)
            # cifrado pelo aplicativo, o arquivo guardado fica um pouco maior que o original
            if not stored.get("encrypted") and stored["size"] != size:
                self.delete(stored["id"], folder)
                raise DriveError(f"{name} chegou com {stored['size']} de {size} bytes", transient=True)
            return stored["id"]

        return self.attempt(send)

    def download(self, file_id, folder_id, target, size, progress=None):
        """Baixa um arquivo, continuando de onde parou se a conexão cair.

        Args:
            file_id (int): Número do arquivo.
            folder_id (int): Pasta dele.
            target (Path): Onde gravar. Um pedaço já baixado é aproveitado.
            size (int): Tamanho esperado, em bytes.
            progress (Optional[Callable]): Recebe a fração baixada, de 0 a 1.

        Raises:
            DriveError: Se as tentativas acabarem sem nenhum avanço.
        """
        failures = 0
        while True:
            done = target.stat().st_size if target.exists() else 0
            if done == size:
                return
            if done > size:
                target.unlink()
                done = 0
            try:
                self.download_part(file_id, folder_id, target, done, lambda received: (progress or (lambda fraction: None))(received / size))
                error = DriveError("o download terminou antes da hora", transient=True)
            except DriveError as problem:
                error = problem
            advanced = target.exists() and target.stat().st_size > done
            if target.exists() and target.stat().st_size == size:
                return
            failures = 0 if advanced else failures + 1
            if not error.transient or failures > len(RETRY_WAITS):
                raise error
            wait = RETRY_WAITS[max(failures - 1, 0)]
            print(f"   download interrompido, continuando em {wait} s: {error}", flush=True)
            time.sleep(wait)

    def download_part(self, file_id, folder_id, target, done, received):
        """Baixa o que falta em uma conexão.

        Args:
            file_id (int): Número do arquivo.
            folder_id (int): Pasta dele.
            target (Path): Arquivo parcial.
            done (int): Bytes que já estão nele.
            received (Callable): Recebe o total de bytes já gravados.

        Raises:
            DriveError: Se a conexão falhar.
        """
        request = urllib.request.Request(f"{self.url}/files/{int(file_id)}/download?folder_id={int(folder_id)}", headers={"X-API-Key": self.key, "Range": f"bytes={done}-"})
        try:
            with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT) as response:
                # quem ignora o Range responde 200 e manda tudo de novo
                resumed = response.status == 206
                total = done if resumed else 0
                with target.open("ab" if resumed else "wb") as handle:
                    while block := response.read(BLOCK):
                        handle.write(block)
                        total += len(block)
                        received(total)
        except urllib.error.HTTPError as error:
            raise translate(HttpError(error.code, error.read().decode("utf8", "replace"))) from error
        except (OSError, http.client.HTTPException) as error:
            raise translate(HttpError(0, str(error))) from error

    def delete(self, file_id, folder_id=None):
        """Apaga um arquivo.

        Args:
            file_id (int): Número do arquivo.
            folder_id (Optional[int]): Pasta dele; sem ela, a da skill.
        """
        self.call(f"/files/{int(file_id)}?folder_id={int(folder_id or self.folder_id())}", method="DELETE")
