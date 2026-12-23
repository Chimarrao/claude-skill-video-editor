"""Autenticação: usuários em data/users.json (senha com PBKDF2), token assinado com HMAC (stateless). Usuário padrão: admin / admin."""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Optional

from fastapi import Depends, HTTPException, Request

from . import config

# Usuários do painel, com a senha protegida
USERS_FILE = config.DATA / "users.json"
# Chave que assina os tokens
SECRET_FILE = config.DATA / "secret.key"
ROLES = ("admin", "editor", "viewer")  # admin: tudo · editor: altera conteúdo · viewer: só leitura


def _secret() -> bytes:
    """Chave que assina os tokens; é criada na primeira vez.

    Returns:
        bytes: A chave.
    """
    if not SECRET_FILE.exists():
        SECRET_FILE.write_bytes(secrets.token_bytes(32))
        os.chmod(SECRET_FILE, 0o600)
    return SECRET_FILE.read_bytes()


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Senha protegida com PBKDF2, no formato "sal$hash".

    Args:
        password (str): Senha digitada.
        salt (Optional[str]): Sal; sem ele, um novo é sorteado.

    Returns:
        str: A senha protegida.
    """
    salt = salt or secrets.token_hex(8)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()
    return f"{salt}${h}"


def verify_password(password: str, stored: str) -> bool:
    """A senha confere com a versão guardada?

    Args:
        password (str): Senha digitada.
        stored (str): Versão guardada.

    Returns:
        bool: True se confere.
    """
    try:
        salt, _ = stored.split("$", 1)
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored)


def load_users() -> dict:
    """Usuários cadastrados; sem nenhum, cria admin/admin.

    Returns:
        dict: Dados de cada usuário, por nome.
    """
    if not USERS_FILE.exists():
        users = {"admin": dict(password=hash_password("admin"), role="admin", name="Administrador", created=time.strftime("%Y-%m-%d %H:%M"), default_password=True)}
        save_users(users)
        return users
    return json.loads(USERS_FILE.read_text(encoding="utf8"))


def save_users(users: dict) -> None:
    """Grava os usuários.

    Args:
        users (dict): Dados de cada usuário, por nome.
    """
    USERS_FILE.write_text(json.dumps(users, ensure_ascii=False, indent=1), encoding="utf8")


def make_token(username: str) -> str:
    """Token assinado, com validade.

    Args:
        username (str): Nome do usuário.

    Returns:
        str: O token.
    """
    exp = int(time.time() + config.settings().get("token_hours", 12) * 3600)
    body = base64.urlsafe_b64encode(json.dumps(dict(u=username, exp=exp)).encode()).decode().rstrip("=")
    sig = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def read_token(token: str) -> Optional[str]:
    """Usuário do token, ou None se for falso ou vencido.

    Args:
        token (str): Token recebido.

    Returns:
        Optional[str]: Nome do usuário, ou None.
    """
    try:
        body, sig = token.rsplit(".", 1)
        if not hmac.compare_digest(hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest(), sig):
            return None
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return data["u"] if data["exp"] > time.time() else None
    except Exception:
        return None


def current_user(request: Request) -> dict:
    """Dependência: exige token válido (header Authorization: Bearer … ou ?token=… para <img>/downloads).

    Args:
        request (Request): Pedido recebido.

    Returns:
        dict: Nome, papel e se a senha ainda é a padrão.
    """
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else request.query_params.get("token", "")
    username = read_token(token) if token else None
    users = load_users()
    if not username or username not in users:
        raise HTTPException(status_code=401, detail="Não autenticado")
    u = users[username]
    return dict(username=username, role=u.get("role", "viewer"), name=u.get("name", username), default_password=bool(u.get("default_password")))


def require(*roles):
    """Dependência do FastAPI que exige um dos papéis dados.

    Args:
        *roles (str): Papéis aceitos.

    Returns:
        Callable: A dependência.
    """
    def dep(user: dict = Depends(current_user)):
        """Recusa quem não tem o papel.

        Returns:
            dict: O usuário, quando tem permissão.
        """
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Sem permissão para esta ação")
        return user

    return dep


editor = require("admin", "editor")
admin_only = require("admin")
