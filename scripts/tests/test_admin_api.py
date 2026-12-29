#!/usr/bin/env python3
"""TESTE do painel (admin/): sobe o servidor numa porta de teste com um DATA temporário e confere login, permissões, travas de caminho, SQL somente leitura
e o ciclo enviar → editar → renomear → excluir de uma imagem (sem tocar na biblioteca real: usa cópias em pasta temporária).
Uso: python test_admin_api.py   (precisa de admin/backend/venv: bash admin/setup.sh)"""

import io, json, os, shutil, sqlite3, subprocess, sys, tempfile, time, urllib.request, uuid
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
for module in ("asset_store", "common", "backup"):
    shutil.copytree(ADMIN.parent / "scripts" / module, skill / "scripts" / module, ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy(ADMIN.parent / "scripts" / "git_push.sh", skill / "scripts" / "git_push.sh")
(skill / "images/private/variations").mkdir(parents=True)
(skill / "images/private/variations/V01.png").write_bytes(b"imagem")
database = sqlite3.connect(skill / "database/assets.db")
sys.path.insert(0, str(ADMIN.parent / "scripts"))
from asset_store.store import ASSET_COLUMNS  # noqa: E402

database.execute(f"CREATE TABLE assets({', '.join(f'{column} {kind}' for column, kind in ASSET_COLUMNS.items())})")
database.execute("CREATE TABLE list_variations(id TEXT, thumb_file TEXT)")
database.execute("INSERT INTO list_variations VALUES('V01', 'images/private/variations/V01.png')")
database.commit()
database.close()
(skill / "SKILL.md").write_text("---\nname: t\ndescription: teste\n---\n# t\n## A\ntexto\n")
(skill / "database" / "image_catalog.json").write_text(json.dumps(dict(images={}, subjects={})))
(skill / "scripts" / "images" / "subjects.py").write_text('X = [\n    ("a", "A", "t"),\n]\nSUBJECTS = []\n')
for name in ("curate_images.py", "similar_images.py"):
    shutil.copy(ADMIN.parent / "scripts" / "images" / name, skill / "scripts" / "images" / name)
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
    """Anota o resultado de uma verificação.

    Args:
        name (str): Nome.
        cond (bool): Condição que precisa ser verdadeira.
        detail (str): Detalhe.
    """
    (ok if cond else fails).append(name + (f" ({detail})" if detail and not cond else ""))


def call(path, method="GET", body=None, token=None, form=None):
    """Chama a API e devolve (código, resposta).

    Args:
        path (str): Caminho da API.
        method (str): Método HTTP.
        body (Optional[dict]): Corpo em JSON.
        token (Optional[str]): Token do usuário.
        form (Optional[dict]): Campos de formulário.

    Returns:
        tuple: Código e resposta.
    """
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
    dups = call("/api/images/duplicates", token=T)[1]
    t("F0 duplicatas trazem a ficha e uma sugestão", any(any(i.get("name") == "logo_zz2" for i in g.get("images", [])) for g in dups.get("groups", [])) and all(g.get("keep") for g in dups.get("groups", [])), str(dups)[:240])
    call("/api/users", "POST", {"username": "v1", "password": "1234", "role": "viewer"}, token=T)
    V = call("/api/auth/login", "POST", {"username": "v1", "password": "1234"})[1]["token"]
    t("C1 leitura pode listar", call("/api/images", token=V)[0] == 200)
    t("C2 leitura NÃO envia/exclui/gerencia", call("/api/images/logo_zz2", "DELETE", token=V)[0] == 403 and call("/api/users", token=V)[0] == 403)
    (skill / ".env").write_text("CHAVE=segredo_do_teste", encoding="utf8")
    t("D0 arquivo de chaves não abre, não grava e não aparece na busca", call("/api/skills/skill/file?path=.env", token=T)[0] == 403 and call("/api/skills/skill/file", "PUT", dict(path=".env", content="x"), token=T)[0] == 403 and not call("/api/skills/skill/search?q=segredo_do_teste", token=T)[1])
    t("D1 travessia de caminho bloqueada", call("/api/skills/skill/file?path=../../etc/passwd", token=T)[0] in (400, 404))
    s, r = call("/api/skills")
    t("D2 skills listadas", call("/api/skills", token=T)[0] == 200)
    kept = skill / "crlf.md"
    kept.write_bytes(b"um\r\ndois\r\n")
    s, got = call("/api/skills/skill/file?path=crlf.md", token=T)
    same = dict(path="crlf.md", content=got["content"], newline=got["newline"], encoding=got["encoding"], expected_modified=got["modified"])
    t("D3 leitura não converte o final de linha", s == 200 and got["content"] == "um\ndois\n" and got["newline"] == "\r\n" and got["encoding"] == "utf-8")
    s, saved = call("/api/skills/skill/file", "PUT", same, token=T)
    t("D4 salvar sem editar não muda um byte", s == 200 and kept.read_bytes() == b"um\r\ndois\r\n")
    t("D5 editar preserva o final de linha", call("/api/skills/skill/file", "PUT", dict(same, content="UM\ndois\n", expected_modified=saved["modified"]), token=T)[0] == 200 and kept.read_bytes() == b"UM\r\ndois\r\n")
    t("D6 cada salvamento guarda cópia", any((skill / "admin" / "data" / "backups").rglob("crlf.md.*.bak")))
    plain = skill / "sem_quebra.txt"
    raw_latin = "café".encode("latin-1")
    plain.write_bytes(raw_latin)
    s, got = call("/api/skills/skill/file?path=sem_quebra.txt", token=T)
    untouched = dict(path="sem_quebra.txt", content=got["content"], newline=got["newline"], encoding=got["encoding"], expected_modified=got["modified"])
    t("D7 latin-1 sem quebra final volta idêntico", got["encoding"] == "latin-1" and got["content"] == "café" and not got["content"].endswith("\n") and call("/api/skills/skill/file", "PUT", untouched, token=T)[0] == 200 and plain.read_bytes() == raw_latin)
    bom = skill / "bom.md"
    bom.write_bytes(b"\xef\xbb\xbfabc\n")
    s, got = call("/api/skills/skill/file?path=bom.md", token=T)
    t("D8 BOM permanece ao salvar sem editar", got["encoding"] == "utf-8-sig" and call("/api/skills/skill/file", "PUT", dict(path="bom.md", content=got["content"], newline=got["newline"], encoding=got["encoding"], expected_modified=got["modified"]), token=T)[0] == 200 and bom.read_bytes() == b"\xef\xbb\xbfabc\n")
    rejected = dict(untouched, content=untouched["content"] + "😀")
    rejected.pop("expected_modified")
    t("D9 caractere fora da codificação não grava", call("/api/skills/skill/file", "PUT", rejected, token=T)[0] == 400 and plain.read_bytes() == raw_latin)
    plain.write_bytes(b"outro\n")
    t("D10 arquivo mudado no disco é recusado", call("/api/skills/skill/file", "PUT", untouched, token=T)[0] == 409 and plain.read_bytes() == b"outro\n")
    t("D11 leitura não grava", call("/api/skills/skill/file", "PUT", dict(path="crlf.md", content="x\n"), token=V)[0] == 403)
    s, got = call("/api/skills/skill/file?path=SKILL.md", token=T)
    t("D12 cabeçalho válido do SKILL.md", s == 200 and got["frontmatter"]["ok"] and got["frontmatter"]["name"] == "t")
    (skill / "extra").mkdir()
    (skill / "extra" / "SKILL.md").write_text("---\nname: Errado\n---\n", encoding="utf8")
    bad = call("/api/skills/skill/file?path=extra/SKILL.md", token=T)[1]
    t("D13 cabeçalho inválido avisa", bad["frontmatter"]["ok"] is False and any("name" in item or "description" in item for item in bad["frontmatter"]["issues"]), str(bad))
    t("E1 SQL só leitura (DELETE recusado)", call("/api/db/query", "POST", {"sql": "DELETE FROM assets"}, token=T)[0] == 400)
    original = (skill / "images" / "private" / "originals" / "logo_zz2.png").read_bytes()
    t("F1 excluir remove arquivo e catálogo", call("/api/images/logo_zz2", "DELETE", token=T)[0] == 200 and not (skill / "images" / "private" / "originals" / "logo_zz2.png").exists())
    trash = call("/api/images/trash", token=T)[1]
    t("F2 a exclusão fica guardada para desfazer", trash.get("available") and "logo_zz2" in trash.get("names", []), str(trash))
    t("F2b leitura não desfaz", call("/api/images/trash/undo", "POST", token=V)[0] == 403 and not (skill / "images" / "private" / "originals" / "logo_zz2.png").exists())
    s, r = call("/api/images/trash/undo", "POST", token=T)
    restored = skill / "images" / "private" / "originals" / "logo_zz2.png"
    t("F3 desfazer traz o mesmo arquivo", s == 200 and "logo_zz2" in r.get("restored", []) and restored.read_bytes() == original and call("/api/images/logo_zz2", token=T)[0] == 200, str(r))
    t("F4 desfazer de novo não tem o que fazer", call("/api/images/trash/undo", "POST", token=T)[0] == 404)
    blue = io.BytesIO()
    Image.new("RGBA", (48, 48), (0, 40, 220, 255)).save(blue, "PNG")
    s, r = call("/api/images", "POST", token=T, form={"files": ("c.png", blue.getvalue()), "kind": "foto", "subject": "yy", "license": "CC0"})
    other = r["results"][0].get("name") if s == 200 else ""
    sha_a = call("/api/images/logo_zz2", token=T)[1]["entry"]["sha1"]
    sha_b = call(f"/api/images/{other}", token=T)[1]["entry"]["sha1"]
    report = {"built": 10, "scanned": 2, "pairs": [{"a": "logo_zz2", "b": other, "sha": [sha_a, sha_b], "shape": 1, "color": 2, "aspect": 0.01}]}
    (skill / "admin" / "data").mkdir(parents=True, exist_ok=True)
    (skill / "admin" / "data" / "similar.json").write_text(json.dumps(report), encoding="utf8")
    got = call("/api/images/similar?rigor=rigoroso", token=T)[1]
    t("M1 similares mostram o par e a ficha", got.get("total_groups") == 1 and {i["name"] for i in got["groups"][0]["images"]} == {"logo_zz2", other} and got["groups"][0]["images"][0].get("format"), str(got)[:300])
    t("M2 filtro de assunto esconde o par", call("/api/images/similar?subject=naoexiste", token=T)[1]["total_groups"] == 0)
    t("M3 leitura não dispensa o par", call("/api/images/similar/dismiss", "POST", {"a": "logo_zz2", "b": other}, token=V)[0] == 403)
    t("M4 dispensar tira o par para sempre", call("/api/images/similar/dismiss", "POST", {"a": "logo_zz2", "b": other}, token=T)[0] == 200 and call("/api/images/similar", token=T)[1]["total_groups"] == 0)
    green, yellow = io.BytesIO(), io.BytesIO()
    Image.new("RGB", (20, 20), (1, 2, 3)).save(green, "PNG")
    Image.new("RGB", (20, 20), (4, 5, 6)).save(yellow, "PNG")
    n1 = call("/api/images", "POST", token=T, form={"files": ("d.png", green.getvalue()), "kind": "tela", "subject": "qq"})[1]["results"][0]["name"]
    n2 = call("/api/images", "POST", token=T, form={"files": ("e.png", yellow.getvalue()), "kind": "tela", "subject": "qq"})[1]["results"][0]["name"]
    call("/api/images/bulk", "POST", {"names": [n1, n2], "action": "delete"}, token=T)
    back = call("/api/images/trash/undo", "POST", token=T)[1]
    t("F5 desfazer o lote traz as duas", set(back.get("restored", [])) == {n1, n2} and (skill / "images" / "private" / "originals" / f"{n1}.png").exists(), str(back))
    t("G1 assunto novo entra em subjects.py", call("/api/subjects", "POST", {"slug": "zz_novo", "wiki": "Zz", "tags": "t"}, token=T)[0] == 200 and "zz_novo" in (skill / "scripts/images/subjects.py").read_text())
    t("G2 assunto removido sai do subjects.py", call("/api/subjects/zz_novo", "DELETE", token=T)[0] == 200 and "zz_novo" not in (skill / "scripts/images/subjects.py").read_text())
    t("I1 miniatura da variação de lista abre", call("/api/db/variations/V01/thumb", token=T) == (200, b"imagem"))
    presets = call("/api/jobs/presets", token=T)[1]
    t("I2 painel oferece o Backblaze e o Telegram Drive", {"backup_sync", "backup_check", "videos_upload", "videos_download", "videos_free"} <= set(presets))
    t("M5 a busca de similares é uma tarefa", "similar_images" in presets)
    clip = tmp / "Data Center.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1920x1080:rate=10:duration=1", "-pix_fmt", "yuv420p", str(clip)], check=True)
    s, r = call("/api/videos", "POST", token=T, form={"file": (clip.name, clip.read_bytes()), "subject": "Servidores", "license": "CC0"})
    t("J1 vídeo entra com nome e pasta certos", s == 200 and r["file"] == "videos/stock/servidores/data_center.mp4", str(r))
    t("J2 nenhum resto do envio", not list((skill / "videos/stock").glob(".envio-*")))
    t("J3b quadros para o mouse", call("/api/videos/data_center/frame/8", token=T)[0] == 200 and call("/api/videos/data_center/frame/9", token=T)[0] == 404)
    t("J3 miniatura e vídeo abrem", call("/api/videos/data_center/thumb", token=T)[0] == call("/api/videos/data_center/preview", token=T)[0] == 200 and call("/api/videos/data_center/file", token=T)[1] == clip.read_bytes())
    t("J4 repetido é recusado", call("/api/videos", "POST", token=T, form={"file": (clip.name, clip.read_bytes()), "subject": "x"})[0] == 400)
    t("J5 editar e buscar", call("/api/videos/data_center", "PATCH", {"tags": "nuvem", "file": "../x"}, token=T)[0] == 200 and len(call("/api/videos?q=NUVEM&state=local", token=T)[1]["items"]) == 1)
    t("J6 não existe rota que apague um vídeo sem passar pela conferência", call("/api/videos/data_center", "DELETE", token=T)[0] in (404, 405))
    free = {"preset": "videos_free", "params": {"names": ["data_center"]}}
    t("J7 só o administrador apaga do Mac", call("/api/jobs/run", "POST", free, token=V)[0] == 403)
    t("J8 nome estranho não chega ao comando", call("/api/jobs/run", "POST", {"preset": "videos_free", "params": {"names": ["--help"]}}, token=T)[0] == 400)
    s, r = call("/api/jobs/run", "POST", free, token=T)
    for _ in range(60):
        if call(f"/api/jobs/{r['id']}", token=T)[1]["job"]["status"] != "running":
            break
        time.sleep(0.5)
    job = call(f"/api/jobs/{r['id']}", token=T)[1]
    t("J9 sem backup, o vídeo fica no Mac", job["job"]["status"] == "error" and "não foi apagado" in job["text"] and (skill / "videos/stock/servidores/data_center.mp4").exists(), job["text"])
    t("J10 totais por situação", call("/api/videos", token=T)[1]["totals"]["local"]["count"] == 1)
    s, r = call("/api/backups", token=T)
    t("L1 backups: situação dos dois serviços", s == 200 and r["backblaze"]["last"] is None and r["telegram"]["totals"]["local"]["count"] == 1, str(r))
    bare = tmp / "bare.git"
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    subprocess.run(["git", "-C", str(skill), "remote", "add", "origin", str(bare)], check=True)
    (skill / "nota.txt").write_text("ok\n", encoding="utf8")
    git = ["git", "-C", str(skill), "-c", "user.email=t@test", "-c", "user.name=t"]
    subprocess.run([*git, "add", "nota.txt"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "nota de teste"], check=True)
    s, r = call("/api/git/status", token=T)
    t("L2 status mostra o que falta enviar, sem a URL do remoto", s == 200 and r["ahead"] >= 1 and r["commits"][0]["subject"] == "nota de teste" and r["dirty"] and "url" not in r and "remote" not in r, str(r)[:300])
    t("L2b o painel só tem push, sem commit nem publicar", "git_push" in presets and not {"git_commit", "publish"} & set(presets))
    call("/api/users", "POST", {"username": "ed1", "password": "1234", "role": "editor"}, token=T)
    editor = call("/api/auth/login", "POST", {"username": "ed1", "password": "1234"})[1]["token"]
    t("L2c só o administrador envia", call("/api/jobs/run", "POST", {"preset": "git_push"}, token=editor)[0] == 403)
    s, r = call("/api/jobs/run", "POST", {"preset": "git_push"}, token=T)
    for _ in range(40):
        if call(f"/api/jobs/{r['id']}", token=T)[1]["job"]["status"] != "running":
            break
        time.sleep(0.25)
    pushed = call(f"/api/jobs/{r['id']}", token=T)[1]
    arrived = subprocess.run(["git", "--git-dir", str(bare), "rev-parse", "--verify", "HEAD"], capture_output=True).returncode == 0
    t("L2d o push vai para o repositório de teste", s == 200 and pushed["job"]["status"] == "done" and "Enviado" in pushed["text"] and arrived, pushed["text"][-400:])
    t("L2e depois do push não falta nada", call("/api/git/status", token=T)[1]["ahead"] == 0)
    (skill / "videos" / "stock").mkdir(parents=True, exist_ok=True)
    (skill / "videos" / "stock" / ".upload.json").write_text(json.dumps({"status": "running", "file_percent": 40, "batch_percent": 10}), encoding="utf8")
    t("L3 o painel lê o progresso do envio", call("/api/videos/upload-progress", token=T)[1]["file_percent"] == 40)
    t("K1 rota desconhecida é 404, e não a página", call("/api/nada", token=T)[0] == 404)
    t("H1 auditoria registra as ações", any(x["action"] == "imagem.excluir" for x in call("/api/audit?n=100", token=T)[1]))
finally:
    srv.terminate()
    shutil.rmtree(tmp, ignore_errors=True)
print("\n".join(f"  ok    {n}" for n in ok))
if fails:
    print("\nFALHOU:\n  - " + "\n  - ".join(fails))
    sys.exit(1)
print(f"\nOK: {len(ok)} verificações do painel passaram")
