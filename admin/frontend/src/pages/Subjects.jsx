import React, {useMemo, useState} from 'react';
import {Link} from 'react-router-dom';
import {api, qs} from '../api.js';
import {Badge, Box, Empty, Modal, Spinner, fmtNum, useAsync, useConfirm, useDebounced, useToast} from '../components/ui.jsx';
import {useStartJob} from '../components/job-log.jsx';

export default function Subjects({user}) {
  const toast = useToast();
  const confirm = useConfirm();
  const canEdit = user.role !== 'viewer';
  const [q, setQ] = useState('');
  const dq = useDebounced(q);
  const [status, setStatus] = useState('');
  const [group, setGroup] = useState('');
  const d = useAsync(() => api('/api/subjects?' + qs({q: dq, status})), [dq, status]);
  const start = useStartJob(d.reload);
  const [sel, setSel] = useState(new Set());
  const [modal, setModal] = useState(null);
  const groups = useMemo(() => [...new Set((d.data?.items || []).map((i) => i.group))], [d.data]);
  const items = (d.data?.items || []).filter((i) => !group || i.group === group);
  const toggle = (s) => setSel((x) => { const n = new Set(x); n.has(s) ? n.delete(s) : n.add(s); return n; });
  const harvest = (slugs) => start('harvest', {only: slugs.join(',')});
  const remove = async (s) => {
    if (!(await confirm({title: 'Remover assunto', message: `Remover "${s}" do subjects.py? (as imagens já colhidas continuam na biblioteca)`, danger: true, ok: 'Remover'}))) return;
    try { await api(`/api/subjects/${s}`, {method: 'DELETE'}); toast.ok('Removido'); d.reload(); } catch (e) { toast.err(e); }
  };
  return (
    <div className="fade-in">
      <Box title={`Assuntos de coleta${d.data ? ` · ${d.data.total} (${d.data.pending} pendentes)` : ''}`} flush
        tools={canEdit && <div className="row"><button className="btn sm" onClick={() => setModal({type: 'add'})}>＋ Novo assunto</button><button className="btn sm ghost" onClick={() => setModal({type: 'steam'})}>🎮 Arte de jogos (Steam)</button></div>}>
        <div className="row" style={{padding: 14, borderBottom: '1px solid var(--line)'}}>
          <input type="search" placeholder="Buscar slug, título, tag, grupo…" style={{minWidth: 280}} value={q} onChange={(e) => setQ(e.target.value)} />
          <select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Todos</option><option value="pendente">Pendentes (não colhidos)</option><option value="colhido">Colhidos</option></select>
          <select value={group} onChange={(e) => setGroup(e.target.value)}><option value="">Todos os grupos</option>{groups.map((g) => <option key={g}>{g}</option>)}</select>
          <span className="grow" />
          {sel.size > 0 && canEdit && <><b>{sel.size} selecionado(s)</b><button className="btn ok sm" onClick={() => { harvest([...sel]); }}>⬇ Colher selecionados</button><button className="btn ghost sm" onClick={() => setSel(new Set())}>limpar</button></>}
          {canEdit && d.data?.pending > 0 && <button className="btn warn sm" onClick={async () => { if (await confirm({title: 'Colher todos os pendentes', message: `Colher ${d.data.pending} assunto(s) pendentes? Pode levar vários minutos (1 requisição por vez, educado com os servidores).`, ok: 'Colher'})) start('harvest', {}); }}>⬇ Colher todos os pendentes</button>}
        </div>
        {d.loading && !d.data ? <div className="empty"><Spinner /></div> : items.length === 0 ? <Empty>Nenhum assunto.</Empty> : (
          <table className="t">
            <thead><tr><th style={{width: 30}} /><th>Slug</th><th>Título (Wikipédia)</th><th>Tags</th><th>Grupo</th><th className="num">Imagens</th><th>Status</th><th /></tr></thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.slug}>
                  <td><input type="checkbox" checked={sel.has(i.slug)} onChange={() => toggle(i.slug)} /></td>
                  <td className="mono"><b>{i.slug}</b></td>
                  <td>{i.wiki}</td>
                  <td className="small muted">{i.tags}</td>
                  <td className="small" style={{maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'}} title={i.group}>{i.group}</td>
                  <td className="num">{i.images > 0 ? <Link to={`/imagens?subject=${i.slug}`}>{fmtNum(i.images)}</Link> : '0'}</td>
                  <td>{i.status === 'colhido' ? <Badge kind="ok">colhido {i.done || ''}</Badge> : <Badge kind="warn">pendente</Badge>}</td>
                  <td className="row" style={{flexWrap: 'nowrap', gap: 4}}>
                    {canEdit && <button className="btn ghost sm" title="Colher agora" onClick={() => harvest([i.slug])}>⬇</button>}
                    {canEdit && <button className="btn ghost sm" title="Editar" onClick={() => setModal({type: 'edit', item: i})}>✏️</button>}
                    {canEdit && <button className="btn ghost sm" title="Remover" onClick={() => remove(i.slug)}>🗑</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Box>
      {d.data?.orphan_subjects?.length > 0 && (
        <Box title={`Assuntos só no catálogo (${d.data.orphan_subjects.length}) — sem linha em subjects.py`} kind="plain">
          <div className="row small">{d.data.orphan_subjects.map((s) => <Link key={s} className="badge gray" to={`/imagens?subject=${s}`}>{s}</Link>)}</div>
        </Box>
      )}
      {modal?.type === 'add' && <SubjectForm onClose={() => setModal(null)} onDone={d.reload} />}
      {modal?.type === 'edit' && <SubjectForm item={modal.item} onClose={() => setModal(null)} onDone={d.reload} />}
      {modal?.type === 'steam' && <SteamModal onClose={() => setModal(null)} start={start} />}
    </div>
  );
}

function SubjectForm({item, onClose, onDone}) {
  const toast = useToast();
  const [v, setV] = useState({slug: item?.slug || '', wiki: item?.wiki || '', tags: item?.tags || ''});
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      if (item) await api(`/api/subjects/${item.slug}`, {method: 'PUT', body: v});
      else await api('/api/subjects', {method: 'POST', body: v});
      toast.ok('Salvo em subjects.py');
      onDone();
      onClose();
    } catch (e) { toast.err(e); }
    setBusy(false);
  };
  return (
    <Modal title={item ? `Editar ${item.slug}` : 'Novo assunto'} size="md" onClose={onClose} foot={<><button className="btn ghost" onClick={onClose}>Cancelar</button><button className="btn" disabled={!v.slug || !v.wiki || busy} onClick={save}>Salvar</button></>}>
      <div className="col">
        <label className="f">Slug (identificador, vira o prefixo dos arquivos)<input value={v.slug} disabled={!!item} onChange={(e) => setV({...v, slug: e.target.value})} placeholder="ex.: lenovo_thinkpad" /></label>
        <label className="f">Título exato do artigo na Wikipédia (en)<input value={v.wiki} onChange={(e) => setV({...v, wiki: e.target.value})} placeholder="ex.: ThinkPad" /></label>
        <label className="f">Tags (separadas por espaço)<input value={v.tags} onChange={(e) => setV({...v, tags: e.target.value})} placeholder="notebook lenovo" /></label>
        <div className="muted small">O arquivo scripts/images/subjects.py é editado (com backup em admin/data/backups). Depois clique em ⬇ para colher.</div>
      </div>
    </Modal>
  );
}

function SteamModal({onClose, start}) {
  const [items, setItems] = useState('');
  const [term, setTerm] = useState('');
  const [found, setFound] = useState(null);
  const toast = useToast();
  const search = async () => {
    try {
      // a busca usa a própria API pública da loja pelo navegador não é possível (CORS): pedimos ao backend via tarefa? usamos fetch direto à loja através do servidor
      const r = await api('/api/subjects/steam-search?term=' + encodeURIComponent(term));
      setFound(r);
    } catch (e) { toast.err(e); }
  };
  return (
    <Modal title="Arte oficial de jogos (Steam)" size="md" onClose={onClose} foot={<><button className="btn ghost" onClick={onClose}>Fechar</button><button className="btn" disabled={!items.trim()} onClick={() => { start('steam_art', {items}); onClose(); }}>⬇ Baixar arte</button></>}>
      <div className="col">
        <div className="row"><input style={{flex: 1}} placeholder="Buscar jogo na Steam (ex.: Cyberpunk 2077)" value={term} onChange={(e) => setTerm(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && search()} /><button className="btn ghost" onClick={search}>Buscar</button></div>
        {found && <div className="col small">{found.map(([id, name]) => <div key={id}><button className="btn ghost sm" onClick={() => setItems((x) => `${x} ${name.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '')}:${id}`.trim())}>＋</button> {name} <span className="muted">({id})</span></div>)}</div>}
        <label className="f">Itens (slug:appid separados por espaço)<input value={items} onChange={(e) => setItems(e.target.value)} placeholder="cyberpunk:1091500 rdr2:1174180" /></label>
        <div className="muted small">Baixa capa vertical, hero e banner pela CDN pública da Steam para a biblioteca (uso editorial → marcadas como nonfree, não sobem ao GitHub).</div>
      </div>
    </Modal>
  );
}
