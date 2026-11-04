import React, {useState} from 'react';
import {api, qs} from '../api.js';
import {Badge, Box, Empty, Modal, Spinner, useAsync, useConfirm, useDebounced, useToast} from '../components/ui.jsx';

const ROLES = {admin: ['admin', 'bad'], editor: ['editor', 'blue'], viewer: ['leitura', 'gray']};

export function Users({me}) {
  const d = useAsync(() => api('/api/users'), []);
  const toast = useToast();
  const confirm = useConfirm();
  const [form, setForm] = useState(null);
  const save = async () => {
    try {
      if (form.edit) await api(`/api/users/${form.username}`, {method: 'PUT', body: {role: form.role, name: form.name, ...(form.password ? {password: form.password} : {})}});
      else await api('/api/users', {method: 'POST', body: form});
      toast.ok('Salvo');
      setForm(null);
      d.reload();
    } catch (e) { toast.err(e); }
  };
  const del = async (u) => {
    if (!(await confirm({title: 'Excluir usuário', message: `Excluir "${u}"?`, danger: true, ok: 'Excluir'}))) return;
    try { await api(`/api/users/${u}`, {method: 'DELETE'}); toast.ok('Excluído'); d.reload(); } catch (e) { toast.err(e); }
  };
  if (d.loading) return <Spinner />;
  return (
    <Box title="Usuários" flush tools={<button className="btn sm" onClick={() => setForm({username: '', name: '', role: 'editor', password: ''})}>＋ Novo usuário</button>}>
      <table className="t"><thead><tr><th>Usuário</th><th>Nome</th><th>Papel</th><th>Criado</th><th>Senha</th><th /></tr></thead>
        <tbody>{d.data.map((u) => (
          <tr key={u.username}><td className="mono"><b>{u.username}</b></td><td>{u.name}</td><td><Badge kind={ROLES[u.role]?.[1]}>{ROLES[u.role]?.[0] || u.role}</Badge></td><td className="small">{u.created}</td><td>{u.default_password ? <Badge kind="warn">padrão</Badge> : <span className="muted small">definida</span>}</td>
            <td className="row" style={{flexWrap: 'nowrap'}}><button className="btn ghost sm" onClick={() => setForm({...u, edit: true, password: ''})}>✏️</button>{u.username !== me.username && <button className="btn ghost sm" onClick={() => del(u.username)}>🗑</button>}</td></tr>
        ))}</tbody></table>
      <div className="muted small" style={{padding: 12}}><b>admin</b>: tudo, inclusive publicar e gerenciar usuários · <b>editor</b>: altera imagens, assuntos, skills e roda tarefas (menos publicar) · <b>leitura</b>: só consulta.</div>
      {form && (
        <Modal title={form.edit ? `Editar ${form.username}` : 'Novo usuário'} size="sm" onClose={() => setForm(null)} foot={<><button className="btn ghost" onClick={() => setForm(null)}>Cancelar</button><button className="btn" onClick={save} disabled={(!form.edit && (!form.username || !form.password))}>Salvar</button></>}>
          <div className="col">
            {!form.edit && <label className="f">Usuário<input value={form.username} onChange={(e) => setForm({...form, username: e.target.value})} autoFocus /></label>}
            <label className="f">Nome<input value={form.name || ''} onChange={(e) => setForm({...form, name: e.target.value})} /></label>
            <label className="f">Papel<select value={form.role} onChange={(e) => setForm({...form, role: e.target.value})}><option value="admin">admin</option><option value="editor">editor</option><option value="viewer">leitura</option></select></label>
            <label className="f">{form.edit ? 'Nova senha (vazio = manter)' : 'Senha'}<input type="password" value={form.password} onChange={(e) => setForm({...form, password: e.target.value})} /></label>
          </div>
        </Modal>
      )}
    </Box>
  );
}

export function Audit() {
  const [q, setQ] = useState('');
  const dq = useDebounced(q);
  const d = useAsync(() => api('/api/audit?' + qs({q: dq, n: 500})), [dq]);
  return (
    <Box title="Auditoria (últimas 500 ações)" flush tools={<input type="search" placeholder="Filtrar…" value={q} onChange={(e) => setQ(e.target.value)} />}>
      {d.loading && !d.data ? <div className="empty"><Spinner /></div> : d.data.length === 0 ? <Empty>Sem registros.</Empty> : (
        <table className="t"><thead><tr><th>Quando</th><th>Usuário</th><th>Ação</th><th>Alvo</th><th>Detalhe</th></tr></thead>
          <tbody>{d.data.map((r, i) => <tr key={i}><td className="mono small">{r.ts}</td><td>{r.user}</td><td><b>{r.action}</b></td><td className="small mono">{r.target}</td><td className="small muted" style={{maxWidth: 420, overflow: 'hidden', textOverflow: 'ellipsis'}}>{r.detail}</td></tr>)}</tbody></table>
      )}
    </Box>
  );
}

export function Settings() {
  const d = useAsync(() => api('/api/settings'), []);
  const toast = useToast();
  const [v, setV] = useState(null);
  React.useEffect(() => { if (d.data) setV({...d.data, skills_roots: d.data.skills_roots.join('\n'), projects_roots: d.data.projects_roots.join('\n')}); }, [d.data]);
  if (!v) return <Spinner />;
  const save = async () => {
    try {
      await api('/api/settings', {method: 'PUT', body: {skills_roots: v.skills_roots.split('\n').map((s) => s.trim()).filter(Boolean), projects_roots: v.projects_roots.split('\n').map((s) => s.trim()).filter(Boolean), page_size: +v.page_size, token_hours: +v.token_hours}});
      toast.ok('Configurações salvas');
      d.reload();
    } catch (e) { toast.err(e); }
  };
  return (
    <Box title="Configurações" foot={<button className="btn ok" onClick={save}>💾 Salvar</button>}>
      <div className="col" style={{maxWidth: 760}}>
        <label className="f">Pastas onde procurar SKILLS (uma por linha; cada uma contém subpastas com SKILL.md)<textarea rows={3} value={v.skills_roots} onChange={(e) => setV({...v, skills_roots: e.target.value})} className="code" /></label>
        <label className="f">Pastas onde procurar PROJETOS DE VÍDEO (uma por linha; varre 2 níveis atrás de animacao/plan_data.py)<textarea rows={3} value={v.projects_roots} onChange={(e) => setV({...v, projects_roots: e.target.value})} className="code" /></label>
        <div className="row"><label className="f">Itens por página (biblioteca)<input type="number" value={v.page_size} onChange={(e) => setV({...v, page_size: e.target.value})} /></label><label className="f">Validade do login (horas)<input type="number" value={v.token_hours} onChange={(e) => setV({...v, token_hours: e.target.value})} /></label></div>
        <div className="muted small">Estado do painel (usuários, auditoria, miniaturas, backups, logs das tarefas) fica em <code>admin/data/</code>, fora do git.</div>
      </div>
    </Box>
  );
}

export function Profile({user, reload}) {
  const toast = useToast();
  const [v, setV] = useState({current: '', new: '', again: ''});
  const go = async () => {
    if (v.new !== v.again) return toast.err('As senhas novas não conferem');
    try { await api('/api/auth/password', {method: 'POST', body: {current: v.current, new: v.new}}); toast.ok('Senha alterada'); setV({current: '', new: '', again: ''}); reload(); } catch (e) { toast.err(e); }
  };
  return (
    <div className="grid2">
      <Box title="Meu perfil" kind="plain"><div className="kv"><div>Usuário</div><div className="mono">{user.username}</div><div>Nome</div><div>{user.name}</div><div>Papel</div><div><Badge kind={ROLES[user.role]?.[1]}>{user.role}</Badge></div></div></Box>
      <Box title="Trocar senha" foot={<button className="btn" disabled={!v.current || !v.new} onClick={go}>Alterar senha</button>}>
        <div className="col"><label className="f">Senha atual<input type="password" value={v.current} onChange={(e) => setV({...v, current: e.target.value})} /></label><label className="f">Nova senha<input type="password" value={v.new} onChange={(e) => setV({...v, new: e.target.value})} /></label><label className="f">Repita a nova senha<input type="password" value={v.again} onChange={(e) => setV({...v, again: e.target.value})} /></label></div>
      </Box>
    </div>
  );
}
