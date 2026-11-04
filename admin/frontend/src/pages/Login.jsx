import React, {useState} from 'react';
import {api, setToken} from '../api.js';

export default function Login({onLogin}) {
  const [u, setU] = useState('admin');
  const [p, setP] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErr('');
    try {
      const r = await api('/api/auth/login', {method: 'POST', body: {username: u, password: p}});
      setToken(r.token);
      onLogin(r.user);
    } catch (ex) {
      setErr(ex.message);
    }
    setBusy(false);
  };
  return (
    <div className="login-wrap">
      <form className="login-box fade-in" onSubmit={submit}>
        <div style={{textAlign: 'center', marginBottom: 18}}>
          <div style={{fontSize: 40}}>🎬</div>
          <h2>Painel da Skill</h2>
          <div className="muted small">animacao-narracao · skills, biblioteca e banco</div>
        </div>
        <div className="col">
          <label className="f">Usuário<input value={u} onChange={(e) => setU(e.target.value)} autoFocus autoComplete="username" /></label>
          <label className="f">Senha<input type="password" value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password" /></label>
          {err && <div style={{color: 'var(--bad)'}}>{err}</div>}
          <button className="btn" disabled={busy || !u || !p}>{busy ? 'Entrando…' : 'Entrar'}</button>
          <div className="muted small" style={{textAlign: 'center'}}>Padrão: admin / admin</div>
        </div>
      </form>
    </div>
  );
}
