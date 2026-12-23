"""Cliente do Backblaze B2 com o que o backup precisa: listar, enviar e apagar. De propósito, não baixa nada."""

import base64
import hashlib
import sys
import threading
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))

from web import HttpError, request_json  # noqa: E402

# Endereço do pedido de acesso
AUTHORIZE_URL = "https://api.backblazeb2.com/b2api/v3/b2_authorize_account"
# Informação guardada em cada arquivo: a data de modificação, em milissegundos
MODIFIED = "src_last_modified_millis"
# Arquivos por página da listagem
PAGE = 1000
# Tentativas de cada pedido
MAX_ATTEMPTS = 6
# Segundos de espera antes da segunda tentativa; dobra a cada uma
FIRST_WAIT = 1
# Códigos em que vale tentar de novo; 401 é o endereço de envio que venceu
TEMPORARY = (0, 401, 408, 429, 500, 502, 503, 504)


@dataclass(frozen=True)
class RemoteFile:
    """Uma versão de um arquivo no bucket.

    Attributes:
        file_id (str): Identificador da versão.
        name (str): Caminho no bucket.
        size (int): Tamanho em bytes.
        sha1 (str): Hash do conteúdo.
        modified (int): Data de modificação do original, em milissegundos.
    """

    file_id: str
    name: str
    size: int
    sha1: str
    modified: int


class B2Client:
    """Acesso a um bucket. O envio pode ser feito por várias threads ao mesmo tempo."""

    def __init__(self, key_id, application_key):
        """Autoriza a chave.

        Args:
            key_id (str): Identificador da chave.
            application_key (str): A chave.

        Raises:
            HttpError: Se a chave for recusada.
        """
        credentials = base64.b64encode(f"{key_id}:{application_key}".encode()).decode()
        account = request_json(AUTHORIZE_URL, {"Authorization": f"Basic {credentials}"})
        storage = account["apiInfo"]["storageApi"]
        self.api_url, self.token = storage["apiUrl"], account["authorizationToken"]
        self.bucket_id, self.bucket_name = storage["bucketId"], storage["bucketName"]
        self.upload_target = threading.local()

    def call(self, operation, body):
        """Chama uma operação da API, com novas tentativas.

        Args:
            operation (str): Nome da operação, como b2_list_file_versions.
            body (dict): Parâmetros.

        Returns:
            dict: A resposta.

        Raises:
            HttpError: Se a operação falhar em todas as tentativas.
        """
        return retry(lambda: request_json(f"{self.api_url}/b2api/v3/{operation}", {"Authorization": self.token}, body))

    def list_versions(self):
        """Lista todas as versões guardadas, porque as antigas também ocupam espaço.

        Yields:
            RemoteFile: Cada versão; de um mesmo arquivo, a mais nova vem primeiro.
        """
        cursor = {}
        while cursor is not None:
            page = self.call("b2_list_file_versions", {"bucketId": self.bucket_id, "maxFileCount": PAGE, **cursor})
            for entry in page["files"]:
                info = entry.get("fileInfo") or {}
                yield RemoteFile(entry["fileId"], entry["fileName"], entry.get("contentLength") or 0, entry.get("contentSha1") or "", int(info.get(MODIFIED, 0)))
            cursor = {"startFileName": page["nextFileName"], "startFileId": page["nextFileId"]} if page.get("nextFileName") else None

    def upload(self, path, name):
        """Envia um arquivo. O serviço confere o hash e recusa se algo mudou no caminho.

        Args:
            path (Path): Arquivo local.
            name (str): Caminho no bucket.

        Returns:
            int: Bytes enviados.

        Raises:
            HttpError: Se o envio falhar em todas as tentativas.
        """
        data = Path(path).read_bytes()
        headers = {
            "X-Bz-File-Name": urllib.parse.quote(name),
            "Content-Type": "b2/x-auto",
            "X-Bz-Content-Sha1": hashlib.sha1(data).hexdigest(),
            f"X-Bz-Info-{MODIFIED}": str(modified_millis(path)),
        }

        def send():
            """Envia pelo endereço desta thread, pedindo um novo se o anterior falhou."""
            if not getattr(self.upload_target, "value", None):
                self.upload_target.value = request_json(f"{self.api_url}/b2api/v3/b2_get_upload_url", {"Authorization": self.token}, {"bucketId": self.bucket_id})
            target, self.upload_target.value = self.upload_target.value, None
            request_json(target["uploadUrl"], {**headers, "Authorization": target["authorizationToken"]}, data, timeout=300)
            self.upload_target.value = target

        retry(send)
        return len(data)

    def delete(self, file):
        """Apaga uma versão de vez, liberando o espaço dela.

        Args:
            file (RemoteFile): A versão.
        """
        self.call("b2_delete_file_version", {"fileId": file.file_id, "fileName": file.name})


def modified_millis(path):
    """Data de modificação de um arquivo local.

    Args:
        path (Path): O arquivo.

    Returns:
        int: Milissegundos desde 1970.
    """
    return int(Path(path).stat().st_mtime * 1000)


def retry(action):
    """Repete uma ação enquanto o erro for passageiro, esperando cada vez mais.

    Args:
        action (Callable): O que fazer.

    Returns:
        Any: O que a ação devolver.

    Raises:
        HttpError: O último erro, quando ele não é passageiro ou as tentativas acabam.
    """
    for attempt in range(MAX_ATTEMPTS):
        try:
            return action()
        except HttpError as error:
            if error.status not in TEMPORARY or attempt == MAX_ATTEMPTS - 1:
                raise
            time.sleep(FIRST_WAIT * 2**attempt)
    return None
