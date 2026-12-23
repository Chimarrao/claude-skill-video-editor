#!/usr/bin/env python3
"""TESTE do painel (admin/): sobe o servidor numa porta de teste com um DATA temporário e confere login, permissões, travas de caminho, SQL somente leitura
e o ciclo enviar → editar → renomear → excluir de uma imagem (sem tocar na biblioteca real: usa cópias em pasta temporária).
Uso: python test_admin_api.py   (precisa de admin/backend/venv: bash admin/setup.sh)"""

import io, json, os, shutil, subprocess, sys, tempfile, time, urllib.request, uuid
from pathlib import Path

ADMIN = Path(__file__).resolve().parents[2] / "admin"
PY = Path(os.environ.get("ADMIN_PY") or ADMIN / "backend" / "venv" / "bin" / "python")
if not PY.exists():
    print("sem admin/backend/venv: rode `bash admin/setup.sh` — teste pulado")
    sys.exit(0)
tmp = Path(tempfile.mkdtemp(prefix="admin_test_"))
skill = tmp / "skill"
(skill / "images" / "private" / "originals").mkdir(parents=True)
(skill / "database").mkdir(exist_ok=True)
(skill / "scripts" / "images").mkdir(parents=True)
(skill / "scripts" / "tests").mkdir(parents=True)
(skill / "SKILL.md").write_text("---\nname: t\ndescription: teste\n---\n# t\n## A\ntexto\n")
(skill / "database" / "image_catalog.json").write_text(json.dumps(dict(images={}, subjects={})))
(skill / "scripts" / "images" / "subjects.py").write_text('X = [\n    ("a", "A", "t"),\n]\nSUBJECTS = []\n')
subprocess.run(["git", "init", "-q"], cwd=skill)
shutil.copytree(ADMIN / "backend" / "app", tmp / "admin" / "backend" / "app")
(tmp / "admin" / "data").mkdir(parents=True)
(tmp / "admin" / "frontend" / "dist").mkdir(parents=True)
(tmp / "admin" / "frontend" / "dist" / "index.html").write_text("ok")
# o config calcula SKILL_ROOT como admin/..: copiamos o admin para dentro da skill temporária
shutil.rmtree(tmp / "admin", ignore_errors=True)
shutil.copytree(ADMIN, skill / "admin", ignore=shutil.ignore_patterns("node_modules", "venv", "dist", "data", "__pycache__"))
(skill / "admin" / "frontend" / "dist").mkdir(parents=True)
(skill / "admin" / "frontend" / "dist" / "index.html").write_text("ok")
port = 9190 + os.getpid() % 50
env = dict(os.environ, ADMIN_PORT=str(port))
srv = subprocess.Popen([str(PY), "-m", "app.main"], cwd=skill / "admin" / "backend", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
B = f"http://127.0.0.1:{port}"
ok, fails = [], []


def t(name, cond, detail=""):
    """Anota o resultado de uma verificação."""
    (ok if cond else fails).append(name + (f" ({detail})" if detail and not cond else ""))


def call(path, method="GET", body=None, token=None, form=None):
    """Chama a API e devolve (código, resposta)."""
    h = {}
    if token:
        h["Authorization"] = "Bearer " + token
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    if form is not None:
        bd = "----" + uuid.uuid4().hex
        parts = []
        for k, v in form.items():
            if isinstance(v, tuple):
                parts.append(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"; filename="{v[0]}"\r\nContent-Type: image/png\r\n\r\n'.encode() + v[1] + b"\r\n")
            else:
                parts.append(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        data = b"".join(parts) + f"--{bd}--\r\n".encode()
        h["Content-Type"] = "multipart/form-data; boundary=" + bd
    try:
        r = urllib.request.urlopen(urllib.request.Request(B + path, data=data, method=method, headers=h), timeout=20)
        raw = r.read()
        return r.status, (json.loads(raw) if r.headers.get("content-type", "").startswith("application/json") else raw)
    except urllib.error.HTTPError as e:
        return e.code, e.read()


try:
    for _ in range(60):
        try:
            if call("/api/health")[0] == 200:
                break
        except Exception:
            time.sleep(0.5)
    t("A1 health", call("/api/health")[0] == 200)
    t("A2 sem token = 401", call("/api/images")[0] == 401)
    t("A3 senha errada = 401", call("/api/auth/login", "POST", {"username": "admin", "password": "x"})[0] == 401)
    s, r = call("/api/auth/login", "POST", {"username": "admin", "password": "admin"})
    T = r["token"]
    t("A4 admin/admin entra e avisa senha padrão", s == 200 and r["user"]["default_password"])
    from PIL import Image

    b = io.BytesIO()
    Image.new("RGBA", (40, 30), (255, 0, 0, 255)).save(b, "PNG")
    s, r = call("/api/images", "POST", token=T, form={"files": ("a.png", b.getvalue()), "kind": "logo", "subject": "zz", "license": "CC0"})
    name = r["results"][0].get("name") if s == 200 else None
    t("B1 upload cria imagem e arquivo", name == "logo_zz" and (skill / "images" / "private" / "originals" / "logo_zz.png").exists(), str(r))
    t("B2 vai ao GitHub (logo livre)", call(f"/api/images/{name}", token=T)[1]["public"] is True)
    call(f"/api/images/{name}", "PATCH", {"quality": "low"}, token=T)
    t("B3 qualidade low tira do GitHub", call(f"/api/images/{name}", token=T)[1]["public"] is False)
    s, r = call(f"/api/images/{name}/rename", "POST", {"new": "logo_zz2"}, token=T)
    t("B4 renomear move o arquivo", s == 200 and (skill / "images" / "private" / "originals" / "logo_zz2.png").exists() and not (skill / "images" / "private" / "originals" / "logo_zz.png").exists())
    t("B5 duplicata detectada no upload", call("/api/images", "POST", token=T, form={"files": ("b.png", b.getvalue()), "kind": "logo", "subject": "zz"})[1]["results"][0].get("duplicate_of") == "logo_zz2")
    call("/api/users", "POST", {"username": "v1", "password": "1234", "role": "viewer"}, token=T)
    V = call("/api/auth/login", "POST", {"username": "v1", "password": "1234"})[1]["token"]
    t("C1 leitura pode listar", call("/api/images", token=V)[0] == 200)
    t("C2 leitura NÃO envia/exclui/gerencia", call("/api/images/logo_zz2", "DELETE", token=V)[0] == 403 and call("/api/users", token=V)[0] == 403)
    t("D1 travessia de caminho bloqueada", call("/api/skills/skill/file?path=../../etc/passwd", token=T)[0] in (400, 404))
    s, r = call("/api/skills")
    t("D2 skills listadas", call("/api/skills", token=T)[0] == 200)
    t("E1 SQL só leitura (DELETE recusado)", call("/api/db/query", "POST", {"sql": "DELETE FROM assets"}, token=T)[0] == 400)
    t("F1 excluir remove arquivo e catálogo", call("/api/images/logo_zz2", "DELETE", token=T)[0] == 200 and not (skill / "images" / "private" / "originals" / "logo_zz2.png").exists())
    t("G1 assunto novo entra em subjects.py", call("/api/subjects", "POST", {"slug": "zz_novo", "wiki": "Zz", "tags": "t"}, token=T)[0] == 200 and "zz_novo" in (skill / "scripts/images/subjects.py").read_text())
    t("G2 assunto removido sai do subjects.py", call("/api/subjects/zz_novo", "DELETE", token=T)[0] == 200 and "zz_novo" not in (skill / "scripts/images/subjects.py").read_text())
    t("H1 auditoria registra as ações", any(x["action"] == "imagem.excluir" for x in call("/api/audit?n=100", token=T)[1]))
finally:
    srv.terminate()
    shutil.rmtree(tmp, ignore_errors=True)
print("\n".join(f"  ok    {n}" for n in ok))
if fails:
    print("\nFALHOU:\n  - " + "\n  - ".join(fails))
    sys.exit(1)
print(f"\nOK: {len(ok)} verificações do painel passaram")
