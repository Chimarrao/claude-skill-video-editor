"""Login, perfil, usuários, configurações, auditoria e dashboard (números gerais da skill)."""

import os
import time

from fastapi import APIRouter, Body, Depends, HTTPException

from . import audit, auth, catalog, config, jobs

router = APIRouter(prefix="/api", tags=["system"])
_dash = dict(t=0, data=None)


@router.post("/auth/login")
def login(body: dict = Body(...)):
    """Confere a senha e devolve um token.

    Args:
        body (dict): Dados enviados pelo navegador.

    Returns:
        dict: Token e dados do usuário.
    """
    users = auth.load_users()
    u = str(body.get("username", "")).strip()
    rec = users.get(u)
    if not rec or not auth.verify_password(str(body.get("password", "")), rec["password"]):
        audit.log(u or "?", "login.falhou", "")
        time.sleep(0.6)
        raise HTTPException(401, "Usuário ou senha inválidos")
    audit.log(u, "login", "")
    return dict(token=auth.make_token(u), user=dict(username=u, role=rec.get("role"), name=rec.get("name", u), default_password=bool(rec.get("default_password"))))


@router.get("/auth/me")
def me(user=Depends(auth.current_user)):
    """Usuário atual.

    Returns:
        dict: Dados do usuário.
    """
    return user


@router.post("/auth/password")
def change_password(body: dict = Body(...), user=Depends(auth.current_user)):
    """Troca a senha do usuário atual.

    Args:
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Confirmação.
    """
    users = auth.load_users()
    rec = users[user["username"]]
    if not auth.verify_password(str(body.get("current", "")), rec["password"]):
        raise HTTPException(400, "Senha atual incorreta")
    new = str(body.get("new", ""))
    if len(new) < 4:
        raise HTTPException(400, "A nova senha precisa de pelo menos 4 caracteres")
    rec["password"] = auth.hash_password(new)
    rec["default_password"] = False
    auth.save_users(users)
    audit.log(user["username"], "senha.alterar", user["username"])
    return dict(ok=True)


@router.get("/users")
def list_users(user=Depends(auth.admin_only)):
    """Usuários cadastrados, sem as senhas.

    Returns:
        list: Dados de cada usuário.
    """
    return [dict(username=k, role=v.get("role"), name=v.get("name"), created=v.get("created"), default_password=bool(v.get("default_password"))) for k, v in auth.load_users().items()]


@router.post("/users")
def create_user(body: dict = Body(...), user=Depends(auth.admin_only)):
    """Cria um usuário.

    Args:
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Confirmação.
    """
    users = auth.load_users()
    u = str(body.get("username", "")).strip().lower()
    if not u or not u.replace("_", "").replace(".", "").isalnum():
        raise HTTPException(400, "Nome de usuário inválido")
    if u in users:
        raise HTTPException(409, "Usuário já existe")
    if body.get("role") not in auth.ROLES:
        raise HTTPException(400, "Papel inválido")
    if len(str(body.get("password", ""))) < 4:
        raise HTTPException(400, "Senha muito curta")
    users[u] = dict(password=auth.hash_password(body["password"]), role=body["role"], name=body.get("name") or u, created=time.strftime("%Y-%m-%d %H:%M"))
    auth.save_users(users)
    audit.log(user["username"], "usuario.criar", u, body["role"])
    return dict(ok=True)


@router.put("/users/{u}")
def update_user(u: str, body: dict = Body(...), user=Depends(auth.admin_only)):
    """Altera papel, nome ou senha de um usuário.

    Args:
        u (str): Nome do usuário.
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: Confirmação.
    """
    users = auth.load_users()
    if u not in users:
        raise HTTPException(404)
    if "role" in body:
        if body["role"] not in auth.ROLES:
            raise HTTPException(400, "Papel inválido")
        if u == user["username"] and body["role"] != "admin":
            raise HTTPException(400, "Você não pode rebaixar a si mesmo")
        users[u]["role"] = body["role"]
    if body.get("name"):
        users[u]["name"] = body["name"]
    if body.get("password"):
        if len(body["password"]) < 4:
            raise HTTPException(400, "Senha muito curta")
        users[u]["password"] = auth.hash_password(body["password"])
        users[u]["default_password"] = False
    auth.save_users(users)
    audit.log(user["username"], "usuario.editar", u, ",".join(k for k in body if k != "password"))
    return dict(ok=True)


@router.delete("/users/{u}")
def delete_user(u: str, user=Depends(auth.admin_only)):
    """Exclui um usuário, menos o próprio.

    Args:
        u (str): Nome do usuário.
        user (dict): Usuário conectado.

    Returns:
        dict: Confirmação.
    """
    users = auth.load_users()
    if u == user["username"]:
        raise HTTPException(400, "Você não pode excluir a si mesmo")
    if u not in users:
        raise HTTPException(404)
    users.pop(u)
    auth.save_users(users)
    audit.log(user["username"], "usuario.excluir", u)
    return dict(ok=True)


@router.get("/settings")
def get_settings(user=Depends(auth.current_user)):
    """Configurações atuais.

    Returns:
        dict: As configurações.
    """
    return config.settings()


@router.put("/settings")
def put_settings(body: dict = Body(...), user=Depends(auth.admin_only)):
    """Grava as configurações.

    Args:
        body (dict): Dados enviados pelo navegador.
        user (dict): Usuário conectado.

    Returns:
        dict: As configurações gravadas.
    """
    s = config.save_settings(body)
    audit.log(user["username"], "config.salvar", "", str(list(body)))
    return s


@router.get("/audit")
def get_audit(q: str = "", n: int = 300, user=Depends(auth.admin_only)):
    """Registro de auditoria.

    Args:
        q (str): Texto procurado.
        n (int): Quantidade.
        user (dict): Usuário conectado.

    Returns:
        list: Linhas do registro.
    """
    return audit.tail(min(n, 2000), q)


def _du(path, limit_files=200000):
    """Tamanho e quantidade de arquivos de uma pasta.

    Args:
        path (Path): A pasta.
        limit_files (int): Para de contar depois deste número.

    Returns:
        tuple: Bytes e quantidade de arquivos.
    """
    total = n = 0
    if not path.exists():
        return 0, 0
    for d, _, fs in os.walk(path):
        for f in fs:
            try:
                total += os.path.getsize(os.path.join(d, f))
                n += 1
            except OSError:
                pass
            if n > limit_files:
                return total, n
    return total, n


_store = dict(t=0, data=None, lock=None)


def storage(force: bool = False) -> dict:
    """Tamanhos das pastas pesadas (varrer 5.500 arquivos de 2 GB leva ~2 s): cache de 5 min, aquecido em segundo plano ao iniciar.

    Args:
        force (bool): Ignora o resultado guardado.

    Returns:
        dict: Bytes de cada pasta.
    """
    import threading as _t

    if _store["lock"] is None:
        _store["lock"] = _t.Lock()
    if not force and _store["data"] and time.time() - _store["t"] < 300:
        return _store["data"]
    with _store["lock"]:
        lib_b, lib_n = _du(config.LIB)
        _store["data"] = dict(library_bytes=lib_b, library_files=lib_n, db_bytes=config.ASSETS_DB.stat().st_size if config.ASSETS_DB.exists() else 0, public_db_bytes=config.PUBLIC_DB.stat().st_size if config.PUBLIC_DB.exists() else 0, public_images_bytes=_du(config.PUBLIC_IMG)[0], images_dir_bytes=_du(config.IMG_DIR)[0])
        _store["t"] = time.time()
        return _store["data"]


@router.get("/dashboard")
def dashboard(user=Depends(auth.current_user)):
    """Números gerais, com cache de 20 segundos.

    Returns:
        dict: Os números.
    """
    if _dash["data"] and time.time() - _dash["t"] < 20:
        return _dash["data"]
    imgs = catalog.images()
    kinds, quals = {}, {}
    pub = nonfree = missing = 0
    by_month = {}
    for e in imgs.values():
        kinds[e.get("kind")] = kinds.get(e.get("kind"), 0) + 1
        q = (e.get("quality") or "ok").split(":")[0]
        quals[q] = quals.get(q, 0) + 1
        pub += catalog.is_public(e)
        nonfree += bool(e.get("nonfree"))
    st = storage()
    from . import skills as sk

    skills_n = len(sk.list_skills(user))
    tests = len(list((config.SKILL_ROOT / "scripts" / "tests").glob("test_*.py")))
    running = [j for j in jobs.JOBS.values() if j["status"] == "running"]
    data = dict(
        images=dict(total=len(imgs), kinds=kinds, qualities=quals, public=pub, nonfree=nonfree, subjects=len({e.get("subject") for e in imgs.values()})),
        storage=st,
        skills=skills_n,
        tests=tests,
        jobs=dict(running=len(running), total=len(jobs.JOBS)),
        recent_audit=audit.tail(8),
    )
    _dash.update(t=time.time(), data=data)
    return data
