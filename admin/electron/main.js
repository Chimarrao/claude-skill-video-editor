// Casca Electron do painel: sobe (se preciso) o servidor Python na porta 9123 e abre a interface numa janela.
const {app, BrowserWindow, Menu, shell, dialog} = require('electron');
const {spawn} = require('child_process');
const http = require('http');
const path = require('path');
const fs = require('fs');

const PORT = process.env.ADMIN_PORT || 9123;
const URL = `http://127.0.0.1:${PORT}`;
const BACKEND = path.join(__dirname, '..', 'backend');
let server = null; // processo Python iniciado por esta janela (se já houver um rodando, reaproveita)
let win = null;

function ping() {
  return new Promise((res) => {
    const r = http.get(`${URL}/api/health`, (resp) => { resp.resume(); res(resp.statusCode === 200); });
    r.on('error', () => res(false));
    r.setTimeout(1500, () => { r.destroy(); res(false); });
  });
}

async function ensureServer() {
  if (await ping()) return true;
  const py = path.join(BACKEND, 'venv', 'bin', 'python');
  if (!fs.existsSync(py)) {
    dialog.showErrorBox('Painel', 'Ambiente Python não encontrado. Rode `bash setup.sh` na pasta admin/ (cria o venv, instala dependências e compila o front).');
    return false;
  }
  server = spawn(py, ['-m', 'app.main'], {cwd: BACKEND, env: {...process.env, ADMIN_PORT: String(PORT)}, stdio: 'ignore'});
  server.on('exit', () => { server = null; });
  for (let i = 0; i < 60; i++) {
    if (await ping()) return true;
    await new Promise((r) => setTimeout(r, 500));
  }
  dialog.showErrorBox('Painel', 'O servidor Python não respondeu na porta ' + PORT);
  return false;
}

async function createWindow() {
  if (!(await ensureServer())) return app.quit();
  win = new BrowserWindow({width: 1560, height: 980, minWidth: 1100, minHeight: 700, title: 'Painel da Skill', backgroundColor: '#ecf0f5', webPreferences: {contextIsolation: true}});
  win.webContents.setWindowOpenHandler(({url}) => { shell.openExternal(url); return {action: 'deny'}; });
  win.loadURL(URL);
  win.on('closed', () => (win = null));
}

app.whenReady().then(() => {
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    {label: 'Painel', submenu: [{role: 'reload'}, {role: 'forceReload'}, {role: 'toggleDevTools'}, {type: 'separator'}, {role: 'quit'}]},
    {label: 'Editar', submenu: [{role: 'undo'}, {role: 'redo'}, {type: 'separator'}, {role: 'cut'}, {role: 'copy'}, {role: 'paste'}, {role: 'selectAll'}]},
    {label: 'Janela', submenu: [{role: 'minimize'}, {role: 'zoom'}, {role: 'togglefullscreen'}]},
  ]));
  createWindow();
});
app.on('window-all-closed', () => app.quit());
app.on('before-quit', () => { if (server) server.kill(); });
