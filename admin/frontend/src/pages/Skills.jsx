import React, {useCallback, useEffect, useMemo, useRef, useState} from 'react';
import {useSearchParams} from 'react-router-dom';
import {diffLines} from 'diff';
import {api, qs} from '../api.js';
import {Badge, Box, Empty, Modal, Spinner, Tabs, fmtBytes, fmtNum, useAsync, useConfirm, useToast} from '../components/ui.jsx';
import CodeEditor from '../components/code-editor.jsx';
import {MarkdownPreview, frontmatterOf, headingsOf} from '../components/markdown-preview.jsx';

function usePaused(value, key) {
  const [shown, setShown] = useState(value);
  const keyRef = useRef(key);
  useEffect(() => {
    if (keyRef.current !== key) {
      keyRef.current = key;
      setShown(value);
      return;
    }
    const timer = setTimeout(() => setShown(value), 350);
    return () => clearTimeout(timer);
  }, [value, key]);
  return shown;
}

const MODES = [['edit', 'Editor'], ['split', 'Lado a lado'], ['read', 'Leitura']];
const FORMAT = [
  ['heading', 'Título', ''], ['bold', 'N', 'Negrito (⌘B)'], ['italic', 'I', 'Itálico (⌘I)'], ['code', 'código', ''],
  ['codeblock', 'bloco', ''], ['link', 'link', 'Link (⌘K)'], ['list', 'lista', ''], ['task', 'tarefa', ''],
  ['table', 'tabela', ''], ['quote', 'citação', ''],
];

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
  const openAt = (file, line) => {
    setTab('files');
    const next = {skill: id, file};
    if (line) next.line = String(line);
    setSp(next);
  };
  return (
    <div className="fade-in">
      <div className="row" style={{marginBottom: 10}}>
        <button className="btn ghost sm" onClick={() => setSp({})}>← Skills</button>
        <h2>🧩 {id}</h2>
        {info.data && <span className="muted small">{fmtNum(info.data.files)} arquivos · {fmtBytes(info.data.bytes)}</span>}
      </div>
      <Tabs tabs={[['files', '📁 Arquivos e editor'], ['outline', '🧭 Seções do SKILL.md'], ['search', '🔎 Busca']]} value={tab} onChange={setTab} />
      <div style={{display: tab === 'files' ? 'block' : 'none'}}><Files id={id} user={user} sp={sp} setSp={setSp} active={tab === 'files'} /></div>
      {tab === 'outline' && <Outline id={id} onOpen={(line) => openAt('SKILL.md', line)} />}
      {tab === 'search' && <Search id={id} onOpen={openAt} />}
    </div>
  );
}

function Files({id, user, sp, setSp, active}) {
  const toast = useToast();
  const confirm = useConfirm();
  const canEdit = user.role !== 'viewer';
  const [dir, setDir] = useState('');
  const tree = useAsync(() => api(`/api/skills/${id}/tree?` + qs({path: dir})), [id, dir]);
  const filePath = sp.get('file') || '';
  const wantLine = sp.get('line') || '';
  const [file, setFile] = useState(null);
  const [loadingFile, setLoadingFile] = useState(false);
  const [mode, setMode] = useState('edit');
  const [wrapLines, setWrapLines] = useState(false);
  const [cursor, setCursor] = useState(null);
  const [hist, setHist] = useState(false);
  const editorRef = useRef(null);
  const previewRef = useRef(null);
  const lock = useRef(false);
  const saving = useRef(false);
  const fileRef = useRef(file);
  const pathRef = useRef(filePath);
  fileRef.current = file;
  pathRef.current = filePath;
  const dirty = file && file.content !== file.orig;
  const isMd = !!file?.path.endsWith('.md');
  const isSkill = !!file && (file.path === 'SKILL.md' || file.path.endsWith('/SKILL.md'));
  const previewSource = usePaused(file?.content || '', file?.path || '');
  const front = useMemo(() => (isSkill ? frontmatterOf(file?.content || '') : null), [isSkill, file?.content]);
  const headings = useMemo(() => (isMd ? headingsOf(file?.content || '') : []), [isMd, file?.content]);

  const openFile = useCallback(async (path) => {
    const current = fileRef.current;
    if (current && current.content !== current.orig && !(await confirm({title: 'Alterações não salvas', message: 'Descartar as alterações do arquivo aberto?', danger: true, ok: 'Descartar'}))) return;
    setLoadingFile(true);
    try {
      const got = await api(`/api/skills/${id}/file?` + qs({path}));
      setFile({path, content: got.content, orig: got.content, modified: got.modified, encoding: got.encoding, newline: got.newline});
      if (pathRef.current !== path) setSp({skill: id, file: path});
      setCursor(null);
    } catch (e) { toast.err(e); setFile(null); }
    setLoadingFile(false);
  }, [id, setSp, confirm, toast]);
  useEffect(() => {
    if (filePath && fileRef.current?.path !== filePath) {
      const parts = filePath.split('/');
      parts.pop();
      setDir(parts.join('/'));
      openFile(filePath);
    }
  }, [filePath, openFile]);
  useEffect(() => {
    if (!loadingFile && file?.path === filePath && wantLine) editorRef.current?.goto(Number(wantLine));
  }, [loadingFile, file?.path, filePath, wantLine, active]);

  const save = async () => {
    const current = fileRef.current;
    if (saving.current || !canEdit || !current || current.content === current.orig) return;
    saving.current = true;
    try {
      const got = await api(`/api/skills/${id}/file`, {method: 'PUT', body: {path: current.path, content: current.content, expected_modified: current.modified, encoding: current.encoding, newline: current.newline}});
      setFile({...current, orig: current.content, modified: got.modified});
      toast.ok('Salvo (backup anterior guardado em admin/data/backups)');
    } catch (e) { toast.err(e); }
    saving.current = false;
  };
  useEffect(() => {
    const onKey = (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key === 's' && canEdit) { event.preventDefault(); save(); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }); // eslint-disable-line
  useEffect(() => {
    const onLeave = (event) => dirty && (event.preventDefault(), (event.returnValue = ''));
    window.addEventListener('beforeunload', onLeave);
    return () => window.removeEventListener('beforeunload', onLeave);
  }, [dirty]);
  useEffect(() => { if (active) editorRef.current?.measure(); }, [active, mode]);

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
  const jump = (line) => {
    if (mode !== 'read') editorRef.current?.goto(line);
    else if (previewRef.current && file) {
      const ratio = (line - 1) / Math.max(1, file.content.split('\n').length - 1);
      previewRef.current.scrollTop = ratio * Math.max(0, previewRef.current.scrollHeight - previewRef.current.clientHeight);
    }
  };
  const onEditorScroll = (ratio) => {
    if (lock.current || mode !== 'split' || !previewRef.current) return;
    lock.current = true;
    const pane = previewRef.current;
    pane.scrollTop = ratio * Math.max(0, pane.scrollHeight - pane.clientHeight);
    lock.current = false;
  };
  const onPreviewScroll = () => {
    if (lock.current || mode !== 'split' || !previewRef.current) return;
    const pane = previewRef.current;
    const max = pane.scrollHeight - pane.clientHeight;
    lock.current = true;
    editorRef.current?.scrollToRatio(max > 0 ? pane.scrollTop / max : 0);
    lock.current = false;
  };
  const crumbs = dir ? dir.split('/') : [];

  return (
    <div className="skill-layout">
      <Box title="Arquivos" flush tools={canEdit && <div className="row" style={{gap: 4}}><button className="btn ghost sm" onClick={newFile}>＋ arquivo</button><button className="btn ghost sm" onClick={newDir}>＋ pasta</button></div>}>
        <div className="small" style={{padding: '8px 12px', borderBottom: '1px solid var(--line)'}}>
          <a onClick={() => setDir('')} style={{cursor: 'pointer'}}>🏠 raiz</a>
          {crumbs.map((c, i) => <span key={i}> / <a style={{cursor: 'pointer'}} onClick={() => setDir(crumbs.slice(0, i + 1).join('/'))}>{c}</a></span>)}
        </div>
        <div className="tree tree-scroll" style={{padding: 6}}>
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
          <button className="btn ghost sm" onClick={() => setHist(true)}>🕘 Histórico</button>
          {canEdit && dirty && <button className="btn ghost sm" onClick={() => setFile({...file, content: file.orig})}>↩ Reverter</button>}
          {canEdit && <button className="btn ok sm" disabled={!dirty} onClick={save}>💾 Salvar (⌘S)</button>}
          {user.role === 'admin' && <button className="btn bad sm" onClick={del}>🗑</button>}
        </div>}>
        {loadingFile ? <div className="empty"><Spinner /></div> : !file ? <Empty>Escolha um arquivo de texto à esquerda (SKILL.md, scripts, templates…).</Empty> : <>
          <div className="editor-bar">
            {isMd && <div className="seg">{MODES.map(([key, label]) => <button key={key} className={mode === key ? 'on' : ''} onClick={() => setMode(key)}>{label}</button>)}</div>}
            {isMd && canEdit && FORMAT.map(([key, label, title]) => <button key={key} className={`btn ghost sm ${key === 'bold' ? 'strong' : key === 'italic' ? 'em' : ''}`} title={title || label} onClick={() => editorRef.current?.command(key)}>{label}</button>)}
            <button className="btn ghost sm" onClick={() => { if (mode === 'read') setMode('split'); requestAnimationFrame(() => editorRef.current?.find()); }}>Localizar</button>
            <button className="btn ghost sm" title="⌘⌥G" onClick={() => editorRef.current?.gotoLine()}>Ir para a linha</button>
            <button className={`btn ghost sm ${wrapLines ? 'on' : ''}`} onClick={() => setWrapLines((value) => !value)}>{wrapLines ? 'Quebra ligada' : 'Quebra de linha'}</button>
          </div>
          {front && !front.ok && <div className="banner">Cabeçalho inválido: a skill deixa de carregar. {front.issues.join(' ')}</div>}
          <div className="editor-shell">
          <div className={`editor-work ${isMd ? mode : 'edit'} ${isMd ? 'with-outline' : ''}`}>
            {isMd && <nav className="md-outline">{headings.length === 0 ? <div className="muted small" style={{padding: 8}}>Sem títulos</div> : headings.map((item) => <button key={`${item.line}-${item.title}`} style={{paddingLeft: 8 + (item.level - 1) * 10}} onClick={() => jump(item.line)}>{item.title}</button>)}</nav>}
            <div className="editor-pane" style={{display: mode === 'read' ? 'none' : undefined}}>
              <CodeEditor ref={editorRef} path={file.path} value={file.content} readOnly={!canEdit} wrapLines={wrapLines} visible={active && mode !== 'read'} onChange={(content) => setFile((current) => (current && current.path === file.path ? {...current, content} : current))} onSave={save} onScroll={onEditorScroll} onCursor={setCursor} />
            </div>
            {isMd && mode !== 'edit' && <div className="preview-pane" ref={previewRef} onScroll={onPreviewScroll}><MarkdownPreview text={previewSource} skill={isSkill} /></div>}
          </div>
          </div>
        </>}
        {file && <div className="pager"><span className="info">{cursor ? `Ln ${cursor.line}, Col ${cursor.col} · ` : ''}{fmtNum(file.content.split('\n').length)} linhas · {fmtNum(file.content.length)} caracteres · {fmtBytes(new Blob([file.content]).size)} · {(file.encoding || 'utf-8').toUpperCase()} · {file.newline === '\r\n' ? 'CRLF' : file.newline === '\r' ? 'CR' : 'LF'}</span></div>}
      </Box>
      {hist && file && <History id={id} file={file} onClose={() => setHist(false)} onRestore={(content) => { setFile({...file, content}); setHist(false); toast.ok('Versão carregada no editor — clique em Salvar para aplicar'); }} />}
    </div>
  );
}

function History({id, file, onClose, onRestore}) {
  const list = useAsync(() => api(`/api/skills/${id}/backups?` + qs({path: file.path})), [file.path]);
  const [sel, setSel] = useState(null);
  const [old, setOld] = useState('');
  const pick = async (item) => { setSel(item); const got = await api(`/api/skills/${id}/backups/read?` + qs({path: file.path, file: item.file})); setOld(got.content); };
  const parts = useMemo(() => (sel ? diffLines(old, file.orig) : []), [old, sel, file.orig]);
  return (
    <Modal title={`Histórico · ${file.path}`} size="xl" onClose={onClose} foot={sel && <button className="btn" onClick={() => onRestore(old)}>↩ Carregar esta versão no editor</button>}>
      <div className="grid2" style={{gridTemplateColumns: '280px minmax(0,1fr)', alignItems: 'start'}}>
        <div>
          {list.loading ? <Spinner /> : list.data.length === 0 ? <div className="muted">Sem versões anteriores (cada salvamento guarda a anterior).</div> : list.data.map((item) => (
            <div key={item.file} className="tree"><div className={`it ${sel?.file === item.file ? 'on' : ''}`} onClick={() => pick(item)}>🕘 {item.when}<span className="muted small">{fmtBytes(item.bytes)}</span></div></div>
          ))}
        </div>
        <div className="logbox" style={{background: 'var(--card)', color: 'var(--text)', border: '1px solid var(--line)'}}>
          {!sel ? 'Escolha uma versão para comparar com a atual (salva).' : parts.map((part, i) => <div key={i} className={part.added ? 'diff-add' : part.removed ? 'diff-del' : ''} style={{opacity: !part.added && !part.removed && part.count > 12 ? 0.5 : 1}}>{(part.added ? '+ ' : part.removed ? '− ' : '  ') + (!part.added && !part.removed && part.value.split('\n').length > 14 ? part.value.split('\n').slice(0, 3).join('\n') + '\n   … (' + (part.count - 6) + ' linhas iguais) …\n' + part.value.split('\n').slice(-4).join('\n') : part.value)}</div>)}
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
    <Box title={`Seções (##) do SKILL.md · ${fmtNum(d.data.total_lines)} linhas`} flush tools={<button className="btn sm" onClick={() => onOpen(1)}>Abrir SKILL.md</button>}>
      <table className="t"><thead><tr><th>Seção</th><th className="num">Linha</th><th className="num">Linhas</th><th style={{width: '30%'}}>Tamanho</th></tr></thead>
        <tbody>{d.data.sections.map((s) => <tr key={s.start} style={{cursor: 'pointer'}} onClick={() => onOpen(s.start)}><td>{s.title}</td><td className="num">{s.start}</td><td className="num">{s.lines}</td><td><div className="bar"><i style={{width: `${(100 * s.lines) / max}%`, background: s.lines > 120 ? '#f39c12' : '#3c8dbc'}} /></div></td></tr>)}</tbody></table>
    </Box>
  );
}

function Search({id, onOpen}) {
  const [q, setQ] = useState('');
  const [found, setFound] = useState(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const go = async () => { if (q.length < 2) return; setBusy(true); try { setFound(await api(`/api/skills/${id}/search?` + qs({q}))); } catch (e) { toast.err(e); } setBusy(false); };
  return (
    <Box title="Buscar no conteúdo dos arquivos" flush>
      <div className="row" style={{padding: 14}}><input style={{flex: 1}} placeholder="Texto (mín. 2 letras)…" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && go()} autoFocus /><button className="btn" onClick={go} disabled={busy}>Buscar</button></div>
      {found && (found.length === 0 ? <Empty>Nada encontrado.</Empty> : (
        <table className="t"><tbody>{found.map((hit, i) => <tr key={i} style={{cursor: 'pointer'}} onClick={() => onOpen(hit.path, hit.line)}><td className="mono small">{hit.path}:{hit.line}</td><td className="small">{hit.text}</td></tr>)}</tbody></table>
      ))}
      {found?.length >= 150 && <div className="muted small" style={{padding: 10}}>Mostrando as primeiras 150 ocorrências.</div>}
    </Box>
  );
}
