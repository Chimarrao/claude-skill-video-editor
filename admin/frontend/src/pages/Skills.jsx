import React, {useCallback, useEffect, useMemo, useRef, useState} from 'react';
import {useSearchParams} from 'react-router-dom';
import {diffLines} from 'diff';
import {marked} from 'marked';
import {api, qs} from '../api.js';
import {Badge, Box, Empty, Modal, Spinner, Tabs, fmtBytes, fmtNum, useAsync, useConfirm, useToast} from '../components/ui.jsx';

export default function Skills({user}) {
  const [sp, setSp] = useSearchParams();
  const sid = sp.get('skill');
  if (sid) return <SkillDetail id={sid} user={user} sp={sp} setSp={setSp} />;
  return <SkillList setSp={setSp} />;
}

function SkillList({setSp}) {
  const d = useAsync(() => api('/api/skills'), []);
  if (d.loading) return <Spinner />;
  return (
    <div className="fade-in">
      <div className="grid2" style={{gridTemplateColumns: 'repeat(auto-fill,minmax(420px,1fr))'}}>
        {d.data.map((s) => (
          <Box key={s.path} title={`🧩 ${s.name}`} kind="purple" foot={<button className="btn" onClick={() => setSp({skill: s.id})}>Abrir e editar →</button>}>
            <div className="muted small" style={{marginBottom: 10, display: '-webkit-box', WebkitLineClamp: 5, WebkitBoxOrient: 'vertical', overflow: 'hidden'}}>{s.description || 'Sem descrição.'}</div>
            <div className="kv small"><div>Pasta</div><div className="mono" style={{wordBreak: 'break-all'}}>{s.path}</div><div>Arquivos</div><div>{fmtNum(s.files)} · {fmtBytes(s.bytes)}</div><div>SKILL.md</div><div>{fmtBytes(s.skill_md_bytes)} · alterado {s.modified}</div></div>
          </Box>
        ))}
        {d.data.length === 0 && <Empty>Nenhuma skill encontrada nas pastas configuradas (Configurações → skills_roots).</Empty>}
      </div>
    </div>
  );
}

function SkillDetail({id, user, sp, setSp}) {
  const [tab, setTab] = useState('files');
  const info = useAsync(async () => (await api('/api/skills')).find((s) => s.id === id), [id]);
  return (
    <div className="fade-in">
      <div className="row" style={{marginBottom: 10}}>
        <button className="btn ghost sm" onClick={() => setSp({})}>← Skills</button>
        <h2>🧩 {id}</h2>
        {info.data && <span className="muted small">{fmtNum(info.data.files)} arquivos · {fmtBytes(info.data.bytes)}</span>}
      </div>
      <Tabs tabs={[['files', '📁 Arquivos e editor'], ['outline', '🧭 Seções do SKILL.md'], ['search', '🔎 Busca']]} value={tab} onChange={setTab} />
      {tab === 'files' && <Files id={id} user={user} sp={sp} setSp={setSp} />}
      {tab === 'outline' && <Outline id={id} onOpen={() => { setTab('files'); setSp({skill: id, file: 'SKILL.md'}); }} />}
      {tab === 'search' && <Search id={id} onOpen={(p) => { setTab('files'); setSp({skill: id, file: p}); }} />}
    </div>
  );
}

function Files({id, user, sp, setSp}) {
  const toast = useToast();
  const confirm = useConfirm();
  const canEdit = user.role !== 'viewer';
  const [dir, setDir] = useState('');
  const tree = useAsync(() => api(`/api/skills/${id}/tree?` + qs({path: dir})), [id, dir]);
  const filePath = sp.get('file') || '';
  const [file, setFile] = useState(null); // {path, content, orig, modified}
  const [loadingFile, setLoadingFile] = useState(false);
  const [preview, setPreview] = useState(false);
  const [hist, setHist] = useState(false);
  const ta = useRef();
  const dirty = file && file.content !== file.orig;

  const openFile = useCallback(async (path) => {
    if (dirty && !(await confirm({title: 'Alterações não salvas', message: 'Descartar as alterações do arquivo aberto?', danger: true, ok: 'Descartar'}))) return;
    setLoadingFile(true);
    try {
      const r = await api(`/api/skills/${id}/file?` + qs({path}));
      setFile({path, content: r.content, orig: r.content, modified: r.modified});
      setSp({skill: id, file: path});
      setPreview(false);
    } catch (e) { toast.err(e); setFile(null); }
    setLoadingFile(false);
  }, [id, dirty]); // eslint-disable-line
  useEffect(() => { if (filePath && (!file || file.path !== filePath)) { const parts = filePath.split('/'); parts.pop(); setDir(parts.join('/')); openFile(filePath); } /* eslint-disable-next-line */ }, [filePath]);

  const save = async () => {
    try {
      const r = await api(`/api/skills/${id}/file`, {method: 'PUT', body: {path: file.path, content: file.content, expected_modified: file.modified}});
      setFile({...file, orig: file.content, modified: r.modified});
      toast.ok('Salvo (backup anterior guardado em admin/data/backups)');
    } catch (e) { toast.err(e); }
  };
  useEffect(() => {
    const h = (e) => { if ((e.metaKey || e.ctrlKey) && e.key === 's' && file && canEdit) { e.preventDefault(); if (dirty) save(); } };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }); // eslint-disable-line
  useEffect(() => {
    const h = (e) => dirty && (e.preventDefault(), (e.returnValue = ''));
    window.addEventListener('beforeunload', h);
    return () => window.removeEventListener('beforeunload', h);
  }, [dirty]);

  const newFile = async () => {
    const name = prompt('Nome do novo arquivo (relativo a ' + (dir || 'raiz') + '):');
    if (!name) return;
    const path = (dir ? dir + '/' : '') + name;
    try { await api(`/api/skills/${id}/file`, {method: 'PUT', body: {path, content: ''}}); toast.ok('Criado'); tree.reload(); openFile(path); } catch (e) { toast.err(e); }
  };
  const newDir = async () => {
    const name = prompt('Nome da nova pasta:');
    if (!name) return;
    try { await api(`/api/skills/${id}/mkdir`, {method: 'POST', body: {path: (dir ? dir + '/' : '') + name}}); tree.reload(); } catch (e) { toast.err(e); }
  };
  const del = async () => {
    if (!(await confirm({title: 'Excluir arquivo', message: `Excluir ${file.path}? Uma cópia fica em admin/data/backups/_excluidos.`, danger: true, ok: 'Excluir'}))) return;
    try { await api(`/api/skills/${id}/file?` + qs({path: file.path}), {method: 'DELETE'}); toast.ok('Excluído'); setFile(null); setSp({skill: id}); tree.reload(); } catch (e) { toast.err(e); }
  };
  const crumbs = dir ? dir.split('/') : [];
  const html = useMemo(() => (file && preview && file.path.endsWith('.md') ? marked.parse(file.content) : ''), [file, preview]);

  return (
    <div className="grid2" style={{gridTemplateColumns: 'minmax(260px,320px) minmax(0,1fr)', alignItems: 'start'}}>
      <Box title="Arquivos" flush tools={canEdit && <div className="row" style={{gap: 4}}><button className="btn ghost sm" onClick={newFile}>＋ arquivo</button><button className="btn ghost sm" onClick={newDir}>＋ pasta</button></div>}>
        <div className="small" style={{padding: '8px 12px', borderBottom: '1px solid var(--line)'}}>
          <a onClick={() => setDir('')} style={{cursor: 'pointer'}}>🏠 raiz</a>
          {crumbs.map((c, i) => <span key={i}> / <a style={{cursor: 'pointer'}} onClick={() => setDir(crumbs.slice(0, i + 1).join('/'))}>{c}</a></span>)}
        </div>
        <div className="tree" style={{padding: 6, maxHeight: '68vh', overflow: 'auto'}}>
          {dir && <div className="it" onClick={() => setDir(crumbs.slice(0, -1).join('/'))}>⬆️ ..</div>}
          {tree.loading && <Spinner />}
          {tree.data?.items.map((it) => (
            <div key={it.name} className={`it ${file?.path === (dir ? dir + '/' : '') + it.name ? 'on' : ''}`} style={{opacity: it.skipped ? 0.45 : 1}}
              onClick={() => (it.dir ? !it.skipped && setDir((dir ? dir + '/' : '') + it.name) : it.editable && openFile((dir ? dir + '/' : '') + it.name))}>
              <span>{it.dir ? '📁' : it.editable ? '📄' : '▫️'}</span><span style={{flex: 1, wordBreak: 'break-all'}}>{it.name}</span>
              <span className="muted small">{it.dir ? (it.skipped ? 'oculta' : it.children) : fmtBytes(it.size)}</span>
            </div>
          ))}
        </div>
      </Box>
      <Box title={file ? <><code>{file.path}</code> {dirty && <Badge kind="warn">não salvo</Badge>}</> : 'Editor'} flush
        tools={file && <div className="row" style={{gap: 6}}>
          {file.path.endsWith('.md') && <button className="btn ghost sm" onClick={() => setPreview((p) => !p)}>{preview ? '✏️ Editar' : '👁 Visualizar'}</button>}
          <button className="btn ghost sm" onClick={() => setHist(true)}>🕘 Histórico</button>
          {canEdit && dirty && <button className="btn ghost sm" onClick={() => setFile({...file, content: file.orig})}>↩ Reverter</button>}
          {canEdit && <button className="btn ok sm" disabled={!dirty} onClick={save}>💾 Salvar (⌘S)</button>}
          {user.role === 'admin' && <button className="btn bad sm" onClick={del}>🗑</button>}
        </div>}>
        {loadingFile ? <div className="empty"><Spinner /></div> : !file ? <Empty>Escolha um arquivo de texto à esquerda (SKILL.md, scripts, templates…).</Empty> : preview ? (
          <div className="md" style={{padding: 18, maxHeight: '72vh', overflow: 'auto'}} dangerouslySetInnerHTML={{__html: html}} />
        ) : (
          <textarea ref={ta} className="code editor" spellCheck={false} readOnly={!canEdit} value={file.content}
            onChange={(e) => setFile({...file, content: e.target.value})}
            onKeyDown={(e) => { if (e.key === 'Tab') { e.preventDefault(); const t = e.target; const s = t.selectionStart; const v = file.content; setFile({...file, content: v.slice(0, s) + '  ' + v.slice(t.selectionEnd)}); requestAnimationFrame(() => (t.selectionStart = t.selectionEnd = s + 2)); } }}
            style={{border: 0, borderRadius: 0, minHeight: '68vh', maxHeight: '72vh', width: '100%'}} />
        )}
        {file && <div className="pager"><span className="info">{fmtNum(file.content.split('\n').length)} linhas · {fmtNum(file.content.length)} caracteres · {fmtBytes(new Blob([file.content]).size)}</span></div>}
      </Box>
      {hist && file && <History id={id} file={file} onClose={() => setHist(false)} onRestore={(content) => { setFile({...file, content}); setHist(false); toast.ok('Versão carregada no editor — clique em Salvar para aplicar'); }} />}
    </div>
  );
}

function History({id, file, onClose, onRestore}) {
  const list = useAsync(() => api(`/api/skills/${id}/backups?` + qs({path: file.path})), [file.path]);
  const [sel, setSel] = useState(null);
  const [old, setOld] = useState('');
  const pick = async (b) => { setSel(b); const r = await api(`/api/skills/${id}/backups/read?` + qs({path: file.path, file: b.file})); setOld(r.content); };
  const parts = useMemo(() => (sel ? diffLines(old, file.orig) : []), [old, sel, file.orig]);
  return (
    <Modal title={`Histórico · ${file.path}`} size="xl" onClose={onClose} foot={sel && <button className="btn" onClick={() => onRestore(old)}>↩ Carregar esta versão no editor</button>}>
      <div className="grid2" style={{gridTemplateColumns: '280px minmax(0,1fr)', alignItems: 'start'}}>
        <div>
          {list.loading ? <Spinner /> : list.data.length === 0 ? <div className="muted">Sem versões anteriores (cada salvamento guarda a anterior).</div> : list.data.map((b) => (
            <div key={b.file} className={`tree`}><div className={`it ${sel?.file === b.file ? 'on' : ''}`} onClick={() => pick(b)}>🕘 {b.when}<span className="muted small">{fmtBytes(b.bytes)}</span></div></div>
          ))}
        </div>
        <div className="logbox" style={{background: 'var(--card)', color: 'var(--text)', border: '1px solid var(--line)'}}>
          {!sel ? 'Escolha uma versão para comparar com a atual (salva).' : parts.map((p, i) => <div key={i} className={p.added ? 'diff-add' : p.removed ? 'diff-del' : ''} style={{opacity: !p.added && !p.removed && p.count > 12 ? 0.5 : 1}}>{(p.added ? '+ ' : p.removed ? '− ' : '  ') + (!p.added && !p.removed && p.value.split('\n').length > 14 ? p.value.split('\n').slice(0, 3).join('\n') + '\n   … (' + (p.count - 6) + ' linhas iguais) …\n' + p.value.split('\n').slice(-4).join('\n') : p.value)}</div>)}
        </div>
      </div>
      <div className="muted small" style={{marginTop: 6}}>Vermelho: só na versão antiga · verde: só na atual.</div>
    </Modal>
  );
}

function Outline({id, onOpen}) {
  const d = useAsync(() => api(`/api/skills/${id}/outline`), [id]);
  if (d.loading) return <Spinner />;
  const max = Math.max(...d.data.sections.map((s) => s.lines), 1);
  return (
    <Box title={`Seções (##) do SKILL.md · ${fmtNum(d.data.total_lines)} linhas`} flush tools={<button className="btn sm" onClick={onOpen}>Abrir SKILL.md</button>}>
      <table className="t"><thead><tr><th>Seção</th><th className="num">Linha</th><th className="num">Linhas</th><th style={{width: '30%'}}>Tamanho</th></tr></thead>
        <tbody>{d.data.sections.map((s) => <tr key={s.start}><td>{s.title}</td><td className="num">{s.start}</td><td className="num">{s.lines}</td><td><div className="bar"><i style={{width: `${(100 * s.lines) / max}%`, background: s.lines > 120 ? '#f39c12' : '#3c8dbc'}} /></div></td></tr>)}</tbody></table>
    </Box>
  );
}

function Search({id, onOpen}) {
  const [q, setQ] = useState('');
  const [r, setR] = useState(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const go = async () => { if (q.length < 2) return; setBusy(true); try { setR(await api(`/api/skills/${id}/search?` + qs({q}))); } catch (e) { toast.err(e); } setBusy(false); };
  return (
    <Box title="Buscar no conteúdo dos arquivos" flush>
      <div className="row" style={{padding: 14}}><input style={{flex: 1}} placeholder="Texto (mín. 2 letras)…" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && go()} autoFocus /><button className="btn" onClick={go} disabled={busy}>Buscar</button></div>
      {r && (r.length === 0 ? <Empty>Nada encontrado.</Empty> : (
        <table className="t"><tbody>{r.map((h, i) => <tr key={i} style={{cursor: 'pointer'}} onClick={() => onOpen(h.path)}><td className="mono small">{h.path}:{h.line}</td><td className="small">{h.text}</td></tr>)}</tbody></table>
      ))}
      {r?.length >= 150 && <div className="muted small" style={{padding: 10}}>Mostrando as primeiras 150 ocorrências.</div>}
    </Box>
  );
}
