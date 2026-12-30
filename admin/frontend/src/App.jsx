import React, {useCallback, useEffect, useState} from 'react';
import {NavLink, Navigate, Route, Routes, useLocation, useNavigate} from 'react-router-dom';
import {api, getToken, setToken} from './api.js';
import {JobProvider} from './components/job-log.jsx';
import {useToast} from './components/ui.jsx';
import Login from './pages/Login.jsx';
import Dashboard from './pages/Dashboard.jsx';
import Images from './pages/Images.jsx';
import Videos from './pages/Videos.jsx';
import Subjects from './pages/Subjects.jsx';
import Database from './pages/Database.jsx';
import Skills from './pages/Skills.jsx';
import Projects from './pages/Projects.jsx';
import Jobs from './pages/Jobs.jsx';
import Backups from './pages/Backups.jsx';
import {Users, Audit, Settings, Profile} from './pages/Admin.jsx';

const MENU = [
  ['Início', [['/', '🏠', 'Dashboard']]],
  ['Conteúdo', [['/imagens', '🖼️', 'Biblioteca de imagens'], ['/videos', '🎞️', 'Biblioteca de vídeos'], ['/assuntos', '🏷️', 'Assuntos de coleta'], ['/banco', '🗄️', 'Banco de dados']]],
  ['Skills e vídeos', [['/skills', '🧩', 'Skills'], ['/projetos', '🎬', 'Projetos de vídeo']]],
  ['Sistema', [['/tarefas', '⚙️', 'Tarefas'], ['/backups', '☁️', 'Backups'], ['/usuarios', '👥', 'Usuários', 'admin'], ['/auditoria', '📜', 'Auditoria', 'admin'], ['/config', '🔧', 'Configurações', 'admin']]],
];
const TITLES = {'/': 'Dashboard', '/imagens': 'Biblioteca de imagens', '/videos': 'Biblioteca de vídeos', '/assuntos': 'Assuntos de coleta', '/banco': 'Banco de dados', '/skills': 'Skills', '/projetos': 'Projetos de vídeo', '/tarefas': 'Tarefas', '/backups': 'Backups', '/usuarios': 'Usuários', '/auditoria': 'Auditoria', '/config': 'Configurações', '/perfil': 'Meu perfil'};

export default function App() {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);
  const nav = useNavigate();

  const load = useCallback(async () => {
    if (!getToken()) {
      setUser(null);
      setReady(true);
      return;
    }
    try {
      setUser(await api('/api/auth/me'));
    } catch {
      setUser(null);
    }
    setReady(true);
  }, []);
  useEffect(() => {
    load();
    const h = () => {
      setUser(null);
      nav('/login');
    };
    window.addEventListener('painel-logout', h);
    return () => window.removeEventListener('painel-logout', h);
  }, [load, nav]);

  if (!ready) return null;
  if (!user)
    return (
      <Routes>
        <Route path="*" element={<Login onLogin={(u) => { setUser(u); nav('/'); }} />} />
      </Routes>
    );
  return <JobProvider canEdit={user.role !== 'viewer'}><Shell user={user} reload={load} onLogout={() => { setToken(''); setUser(null); nav('/login'); }} /></JobProvider>;
}

function Shell({user, onLogout, reload}) {
  const loc = useLocation();
  const toast = useToast();
  const [theme, setTheme] = useState(document.documentElement.dataset.theme);
  const toggle = () => {
    const t = theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = t;
    localStorage.setItem('painel_theme', t);
    setTheme(t);
  };
  const base = '/' + (loc.pathname.split('/')[1] || '');
  const isAdmin = user.role === 'admin';
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand"><span>🎬</span> Painel da Skill</div>
        <nav className="nav">
          {MENU.map(([title, items]) => (
            <div key={title}>
              <div className="nav-title">{title}</div>
              {items.filter((i) => !i[3] || isAdmin).map(([to, ico, label]) => (
                <NavLink key={to} to={to} end={to === '/'} className={({isActive}) => (isActive ? 'active' : '')}>
                  <span className="ico">{ico}</span>
                  {label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="grow" />
        <div style={{padding: 14, fontSize: 11, color: '#6c7f8a'}}>animacao-narracao · porta 9123</div>
      </aside>
      <div className="main">
        <header className="topbar">
          <span className="title">{TITLES[base] || 'Painel'}</span>
          <span className="crumb">/ {loc.pathname.replace(/^\//, '') || 'início'}</span>
          <span className="grow" />
          <button className="btn ghost sm" onClick={toggle} title="Tema claro/escuro">{theme === 'dark' ? '☀️ Claro' : '🌙 Escuro'}</button>
          <NavLink to="/perfil" className="btn ghost sm">👤 {user.name} <span className="badge blue">{user.role}</span></NavLink>
          <button className="btn ghost sm" onClick={onLogout}>Sair</button>
        </header>
        <main className="content">
          {user.default_password && (
            <div className="banner">
              ⚠️ Você ainda usa a senha padrão (<code>admin</code>). <NavLink to="/perfil">Trocar a senha agora</NavLink>
            </div>
          )}
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/imagens" element={<Images user={user} />} />
            <Route path="/videos" element={<Videos user={user} />} />
            <Route path="/assuntos" element={<Subjects user={user} />} />
            <Route path="/banco" element={<Database user={user} />} />
            <Route path="/skills" element={<Skills user={user} />} />
            <Route path="/projetos" element={<Projects user={user} />} />
            <Route path="/tarefas" element={<Jobs user={user} />} />
            <Route path="/backups" element={<Backups user={user} />} />
            <Route path="/usuarios" element={isAdmin ? <Users me={user} /> : <Navigate to="/" />} />
            <Route path="/auditoria" element={isAdmin ? <Audit /> : <Navigate to="/" />} />
            <Route path="/config" element={isAdmin ? <Settings /> : <Navigate to="/" />} />
            <Route path="/perfil" element={<Profile user={user} reload={reload} />} />
            <Route path="/login" element={<Navigate to="/" />} />
            <Route path="*" element={<div className="empty">Página não encontrada.</div>} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
