"""Servidor do painel (FastAPI): API em /api/* e o front React compilado na raiz. Rodar: python -m app.main  (porta 9123)."""

import mimetypes

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import auth, config, backups, database, gitinfo, images, jobs, projects, skills, subjects, system, videos

mimetypes.add_type("application/javascript", ".js")
app = FastAPI(title="Painel da skill animacao-narracao", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://127.0.0.1:9123", "http://localhost:9123"], allow_methods=["*"], allow_headers=["*"], allow_credentials=True)

for r in (system.router, images.router, subjects.router, database.router, skills.router, projects.router, backups.router, jobs.router, videos.router, gitinfo.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    """Diz que o servidor está no ar.

    Returns:
        dict: Pasta da skill e porta.
    """
    return dict(ok=True, skill=str(config.SKILL_ROOT), port=config.PORT)


@app.exception_handler(Exception)
async def unhandled(request, exc):
    """Erro não previsto vira uma resposta legível.

    Args:
        request (Request): Pedido que falhou.
        exc (Exception): O erro.

    Returns:
        JSONResponse: A mensagem, com código 500.
    """
    return JSONResponse(status_code=500, content=dict(detail=f"Erro interno: {type(exc).__name__}: {exc}"))


# front compilado (SPA): qualquer rota que não seja /api cai no index.html
@app.get("/{path:path}")
def spa(path: str):
    """Entrega o front; caminhos desconhecidos caem na página principal.

    Args:
        path (str): Caminho pedido.

    Returns:
        Response: O arquivo ou a página principal.
    """
    if path.startswith("api/"):
        return JSONResponse(status_code=404, content=dict(detail="Rota desconhecida: feche e abra o painel para usar a versão nova"))
    dist = config.FRONT_DIST
    if not dist.exists():
        return JSONResponse(status_code=503, content=dict(detail="Front não compilado: rode `npm run build` em admin/frontend"))
    f = (dist / path).resolve()
    if path and config.inside(f, dist) and f.is_file():
        return FileResponse(f)
    return FileResponse(dist / "index.html")


def main():
    """Sobe o servidor."""
    import threading

    auth.load_users()  # cria admin/admin na primeira execução
    threading.Thread(target=system.storage, args=(True,), daemon=True).start()  # aquece o cache do dashboard
    threading.Thread(target=videos.serve_downloads, daemon=True).start()  # vídeos pedidos pela skill
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level="info")


if __name__ == "__main__":
    main()
