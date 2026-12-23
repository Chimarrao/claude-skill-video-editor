"""Pedidos HTTP com a biblioteca padrão do Python."""

import http.client
import json
import ssl
import urllib.error
import urllib.request
from functools import lru_cache
from pathlib import Path

# Identificação enviada aos servidores; o Wikimedia recusa quem não informa um contato
USER_AGENT = "claude-skill-video-editor/1.0 (https://github.com/Chimarrao/claude-skill-video-editor)"
# Certificados do sistema: o Python instalado pelo site oficial não os encontra sozinho no macOS
SYSTEM_CERTIFICATES = Path("/etc/ssl/cert.pem")


class HttpError(Exception):
    """Resposta de erro de um serviço.

    Attributes:
        status (int): Código HTTP; 0 quando não houve resposta.
        body (str): Começo do texto devolvido pelo serviço.
    """

    def __init__(self, status, body):
        """Guarda o código e o texto.

        Args:
            status (int): Código HTTP; 0 quando não houve resposta.
            body (str): Texto devolvido.
        """
        super().__init__(f"HTTP {status}: {body[:300]}")
        self.status, self.body = status, body


@lru_cache
def ssl_context():
    """Contexto de conexão segura, criado uma vez só porque é lento.

    Returns:
        ssl.SSLContext: Contexto que confere os certificados.
    """
    context = ssl.create_default_context()
    if not context.get_ca_certs() and SYSTEM_CERTIFICATES.exists():
        context.load_verify_locations(SYSTEM_CERTIFICATES)
    return context


def request_json(url, headers=None, body=None, timeout=60, method=None):
    """Faz um pedido e lê a resposta em JSON.

    Args:
        url (str): Endereço.
        headers (Optional[dict]): Cabeçalhos extras.
        body (Union[dict, bytes, Iterable[bytes], None]): Corpo; um dicionário vai como JSON. Sem corpo, o pedido é GET.
        timeout (float): Limite de espera, em segundos.
        method (Optional[str]): Método HTTP, quando não é GET nem POST.

    Returns:
        dict: A resposta; vazia quando o serviço não devolve nada.

    Raises:
        HttpError: Se o serviço recusar o pedido ou não responder.
    """
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    request = urllib.request.Request(url, data, {"User-Agent": USER_AGENT, **(headers or {})}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=ssl_context()) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        raise HttpError(error.code, error.read().decode("utf8", "replace")) from error
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise HttpError(0, str(error)) from error
