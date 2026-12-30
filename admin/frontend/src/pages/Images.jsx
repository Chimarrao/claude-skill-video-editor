import React, {useCallback, useEffect, useMemo, useRef, useState} from 'react';
import {useSearchParams} from 'react-router-dom';
import {api, authUrl, fileUrl, qs, thumbUrl} from '../api.js';
import {Badge, Box, Empty, Modal, Spinner, Tabs, copy, fmtBytes, fmtNum, useAsync, useConfirm, useDebounced, useToast} from '../components/ui.jsx';
import {ImageGroups, UndoBar} from '../components/image-groups.jsx';
import {LoadMore, ViewOptions, gridStyle, rowThumb, usePages, useView} from '../components/browse.jsx';
import {useStartJob} from '../components/job-log.jsx';

const KIND = {logo: ['Logo', 'blue'], tela: ['Tela', 'purple'], foto: ['Foto', 'teal'], obj: ['Objeto', 'warn']};
// imagens pedidas de cada vez
const PAGE_SIZE = 120;
const QUAL = {ok: 'ok', check: 'warn', low: 'bad'};

export default function Images({user}) {
  const [tab, setTab] = useState('lib');
  return (
    <div className="fade-in">
      <Tabs tabs={[['lib', '🖼️ Biblioteca'], ['dup', '👯 Duplicatas'], ['sim', '🔎 Similares'], ['files', '🧪 Conferir arquivos']]} value={tab} onChange={setTab} />
      {tab === 'lib' && <Library user={user} />}
      {tab === 'dup' && <Duplicates user={user} />}
      {tab === 'sim' && <Similars user={user} />}
      {tab === 'files' && <FileCheck user={user} />}
    </div>
  );
}

function Library({user}) {
  const toast = useToast();
  const confirm = useConfirm();
  const [sp, setSp] = useSearchParams();
  const canEdit = user.role !== 'viewer';
  const f = {q: sp.get('q') || '', kind: sp.get('kind') || '', quality: sp.get('quality') || '', nonfree: sp.get('nonfree') || '', public: sp.get('public') || '', subject: sp.get('subject') || '', license: sp.get('license') || '', missing: sp.get('missing') || '', desc: sp.get('desc') || '', sort: sp.get('sort') || 'name', order: sp.get('order') || 'asc'};
  const set = (patch) => {
    const n = new URLSearchParams(sp);
    Object.entries(patch).forEach(([k, v]) => (v === '' || v === null || v === undefined ? n.delete(k) : n.set(k, v)));
    setSp(n, {replace: true});
  };
  const [qText, setQText] = useState(f.q);
  const dq = useDebounced(qText);
  useEffect(() => { if (dq !== f.q) set({q: dq}); /* eslint-disable-next-line */ }, [dq]);
  const [view, setView] = useView('images', {mode: 'grid', size: 150});
  const [sel, setSel] = useState(new Set());
  const [open, setOpen] = useState(null);
  const [modal, setModal] = useState(null); // 'upload' | 'url' | 'bulk-subject' | ...
  const key = JSON.stringify(f);
  const list = usePages((page) => api('/api/images?' + qs({...f, page, size: PAGE_SIZE})), key);
  const facets = useAsync(() => api('/api/images/facets'), []);
  const items = list.items;
  const toggle = (n) => setSel((s) => { const x = new Set(s); x.has(n) ? x.delete(n) : x.add(n); return x; });
  const selAll = () => setSel(new Set(items.map((i) => i.name)));
  const bulk = async (action, value, label) => {
    const names = [...sel];
    if (action === 'delete' && !(await confirm({title: 'Excluir imagens', message: `Excluir ${names.length} imagem(ns)?\n\n${names.slice(0, 40).join('\n')}${names.length > 40 ? `\n… e mais ${names.length - 40}` : ''}\n\nRemove arquivo, catálogo e banco. Dá para desfazer só a última exclusão.`, danger: true, ok: 'Excluir'}))) return;
    try {
      const r = await api('/api/images/bulk', {method: 'POST', body: {names, action, value}});
      toast.ok(`${label || action}: ${r.done} imagem(ns)`);
      setSel(new Set());
      if (action === 'delete') window.dispatchEvent(new Event('painel-trash'));
      list.reload();
      facets.reload();
    } catch (e) { toast.err(e); }
  };
  const exportZip = async () => {
    const r = await fetch('/api/images/export', {method: 'POST', headers: {'Content-Type': 'application/json', Authorization: `Bearer ${localStorage.getItem('painel_token')}`}, body: JSON.stringify({names: [...sel]})});
    const b = await r.blob();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(b);
    a.download = 'imagens.zip';
    a.click();
  };
  const sortTh = (k, label) => (
    <th className="sort" onClick={() => set({sort: k, order: f.sort === k && f.order === 'asc' ? 'desc' : 'asc'})}>
      {label} {f.sort === k ? (f.order === 'asc' ? '▲' : '▼') : ''}
    </th>
  );

  return (
    <>
      <UndoBar onDone={() => { list.reload(); facets.reload(); }} />
      <Box title={`Biblioteca${list.total !== null ? ` · ${fmtNum(list.total)} resultado(s)` : ''}`} flush
        tools={
          <div className="row">
            {canEdit && <button className="btn sm" onClick={() => setModal('upload')}>⬆️ Enviar imagens</button>}
            {canEdit && <button className="btn sm ghost" onClick={() => setModal('url')}>🔗 Baixar por URL</button>}
            <ViewOptions view={view} onChange={setView} />
          </div>
        }>
        <div className="row" style={{padding: 14, borderBottom: '1px solid var(--line)'}}>
          <input type="search" placeholder="Buscar nome, assunto, tag, licença, autor…" style={{minWidth: 280}} value={qText} onChange={(e) => setQText(e.target.value)} />
          <select value={f.kind} onChange={(e) => set({kind: e.target.value})}><option value="">Todos os tipos</option>{Object.entries(KIND).map(([k, [l]]) => <option key={k} value={k}>{l}s{facets.data ? ` (${facets.data.kinds[k] || 0})` : ''}</option>)}</select>
          <select value={f.quality} onChange={(e) => set({quality: e.target.value})}><option value="">Qualidade</option><option value="ok">ok</option><option value="check">check</option><option value="low">low (descartadas)</option></select>
          <select value={f.desc} onChange={(e) => set({desc: e.target.value})}><option value="">Descrição</option><option value="none">sem descrição</option><option value="auto">automática</option><option value="visual">visual (revisada)</option><option value="manual">manual</option></select>
          <select value={f.nonfree} onChange={(e) => set({nonfree: e.target.value})}><option value="">Licença livre/nonfree</option><option value="0">Só livres</option><option value="1">Só uso justo</option></select>
          <select value={f.public} onChange={(e) => set({public: e.target.value})}><option value="">GitHub: todas</option><option value="1">Vão para o GitHub</option><option value="0">Ficam fora do GitHub</option></select>
          <input list="subjects-dl" placeholder="Assunto" style={{width: 150}} value={f.subject} onChange={(e) => set({subject: e.target.value})} />
          <datalist id="subjects-dl">{(facets.data?.subjects || []).map(([s, n]) => <option key={s} value={s}>{n}</option>)}</datalist>
          <select value={f.license} onChange={(e) => set({license: e.target.value})}><option value="">Licença</option>{(facets.data?.licenses || []).map(([l, n]) => <option key={l} value={l}>{l} ({n})</option>)}</select>
          <label className="check"><input type="checkbox" checked={f.missing === '1'} onChange={(e) => set({missing: e.target.checked ? '1' : ''})} /> Sem arquivo</label>
          {view.mode === 'grid' && (
            <select value={`${f.sort}:${f.order}`} onChange={(e) => { const [s, o] = e.target.value.split(':'); set({sort: s, order: o}); }}>
              <option value="name:asc">Nome A→Z</option><option value="name:desc">Nome Z→A</option><option value="bytes:desc">Maiores</option><option value="bytes:asc">Menores</option><option value="width:desc">Mais largas</option><option value="subject:asc">Assunto</option>
            </select>
          )}
          {(sp.toString() !== '') && <button className="btn ghost sm" onClick={() => { setSp({}); setQText(''); }}>Limpar filtros</button>}
        </div>

        {sel.size > 0 && (
          <div className="row" style={{padding: '9px 14px', background: 'rgba(60,141,188,.12)', borderBottom: '1px solid var(--line)'}}>
            <b>{sel.size} selecionada(s)</b>
            <button className="btn ghost sm" onClick={selAll}>Selecionar as carregadas</button>
            <button className="btn ghost sm" onClick={() => setSel(new Set())}>Limpar</button>
            <span className="grow" />
            {canEdit && <>
              <button className="btn ok sm" onClick={() => bulk('set_quality', 'ok', 'Marcadas como ok')}>✔ ok</button>
              <button className="btn warn sm" onClick={() => bulk('set_quality', 'check', 'Marcadas como check')}>? check</button>
              <button className="btn sm" style={{background: '#8795a1'}} onClick={() => bulk('set_quality', 'low', 'Marcadas como low')}>✖ low</button>
              <button className="btn ghost sm" onClick={() => setModal('bulk-subject')}>Assunto…</button>
              <button className="btn ghost sm" onClick={() => setModal('bulk-tag')}>+ Tag…</button>
              <button className="btn ghost sm" onClick={() => setModal('bulk-license')}>Licença…</button>
              <button className="btn ghost sm" onClick={() => bulk('set_nonfree', true, 'Marcadas nonfree')}>© nonfree</button>
              <button className="btn ghost sm" onClick={() => bulk('set_nonfree', false, 'Marcadas livres')}>livre</button>
            </>}
            <button className="btn ghost sm" onClick={exportZip}>📦 ZIP</button>
            {canEdit && <button className="btn bad sm" onClick={() => bulk('delete')}>🗑 Excluir</button>}
          </div>
        )}

        {list.error ? <Empty>{list.error.message}</Empty> : list.loading && !items.length ? <div className="empty"><Spinner /></div> : items.length === 0 ? <Empty>Nenhuma imagem com esses filtros.</Empty> : view.mode === 'grid' ? (
          <div className="igrid" style={gridStyle(view)}>
            {items.map((i) => (
              <div key={i.name} className={`icard ${sel.has(i.name) ? 'sel' : ''}`} onClick={() => setOpen(i.name)}>
                <input type="checkbox" className="chk" checked={sel.has(i.name)} onClick={(e) => e.stopPropagation()} onChange={() => toggle(i.name)} />
                <div className="tags">
                  {i.public && <Badge kind="ok">git</Badge>}
                  {i.nonfree && <Badge kind="warn">©</Badge>}
                  {i.quality !== 'ok' && <Badge kind={QUAL[i.quality.split(':')[0]] || 'gray'}>{i.quality.split(':')[0]}</Badge>}
                </div>
                <div className="pic" style={{height: view.size * 0.8}}><img loading="lazy" src={thumbUrl(i.name, view.size > 200 ? 640 : 320)} alt={i.name} onError={(e) => (e.currentTarget.style.opacity = 0.2)} /></div>
                <div className="meta"><div className="nm">{i.name}</div><div className="muted">{i.width}×{i.height} · {fmtBytes(i.bytes)}</div><div className="muted small" title={i.description} style={{overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'}}>{i.description}</div></div>
              </div>
            ))}
          </div>
        ) : (
          <table className="t">
            <thead><tr><th style={{width: 30}}><input type="checkbox" checked={items.length > 0 && sel.size >= items.length} onChange={(e) => (e.target.checked ? selAll() : setSel(new Set()))} /></th><th style={{width: 64}}>Prévia</th>{sortTh('name', 'Nome')}{sortTh('kind', 'Tipo')}{sortTh('subject', 'Assunto')}{sortTh('quality', 'Qualidade')}<th>Licença</th>{sortTh('width', 'Dimensão')}{sortTh('bytes', 'Tamanho')}<th>GitHub</th></tr></thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.name} className={sel.has(i.name) ? 'sel' : ''} style={{cursor: 'pointer'}} onClick={() => setOpen(i.name)}>
                  <td onClick={(e) => e.stopPropagation()}><input type="checkbox" checked={sel.has(i.name)} onChange={() => toggle(i.name)} /></td>
                  <td><div style={{width: rowThumb(view) * 1.35, height: rowThumb(view), background: 'var(--checker)', display: 'flex', alignItems: 'center', justifyContent: 'center'}}><img src={thumbUrl(i.name, 200)} style={{maxWidth: '100%', maxHeight: '100%'}} alt="" loading="lazy" /></div></td>
                  <td className="mono">{i.name}<div className="muted small" style={{maxWidth: 380, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontFamily: 'inherit'}} title={i.description}>{i.description}</div></td>
                  <td><Badge kind={KIND[i.kind]?.[1]}>{KIND[i.kind]?.[0] || i.kind}</Badge></td>
                  <td>{i.subject}</td>
                  <td><Badge kind={QUAL[(i.quality || 'ok').split(':')[0]] || 'gray'}>{i.quality}</Badge></td>
                  <td className="small">{i.license}{i.nonfree && ' ©'}</td>
                  <td className="num">{i.width}×{i.height}</td>
                  <td className="num">{fmtBytes(i.bytes)}</td>
                  <td>{i.public ? <Badge kind="ok">sobe</Badge> : <span className="muted small">fora</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <LoadMore list={list} />
      </Box>

      {open && <ImageDetail name={open} user={user} onClose={() => setOpen(null)} onChanged={() => { list.reload(); facets.reload(); }} onNav={(d) => { const idx = items.findIndex((i) => i.name === open); const nx = items[idx + d]; if (nx) setOpen(nx.name); }} />}
      {modal === 'upload' && <UploadModal facets={facets.data} onClose={() => setModal(null)} onDone={() => { list.reload(); facets.reload(); }} />}
      {modal === 'url' && <UrlModal facets={facets.data} onClose={() => setModal(null)} onDone={() => { list.reload(); facets.reload(); }} />}
      {modal === 'bulk-subject' && <PromptModal title="Definir assunto" label="Assunto (slug)" list="subjects-dl" onClose={() => setModal(null)} onOk={(v) => { setModal(null); bulk('set_subject', v, 'Assunto definido'); }} />}
      {modal === 'bulk-tag' && <PromptModal title="Adicionar tag" label="Tag" onClose={() => setModal(null)} onOk={(v) => { setModal(null); bulk('add_tag', v, 'Tag adicionada'); }} />}
      {modal === 'bulk-license' && <PromptModal title="Definir licença" label="Licença (ex.: CC BY-SA 4.0)" onClose={() => setModal(null)} onOk={(v) => { setModal(null); bulk('set_license', v, 'Licença definida'); }} />}
    </>
  );
}

function PromptModal({title, label, list, onOk, onClose}) {
  const [v, setV] = useState('');
  return (
    <Modal title={title} size="sm" onClose={onClose} foot={<><button className="btn ghost" onClick={onClose}>Cancelar</button><button className="btn" disabled={!v.trim()} onClick={() => onOk(v.trim())}>Aplicar</button></>}>
      <label className="f">{label}<input list={list} value={v} onChange={(e) => setV(e.target.value)} autoFocus onKeyDown={(e) => e.key === 'Enter' && v.trim() && onOk(v.trim())} /></label>
    </Modal>
  );
}

function MetaFields({m, setM, facets}) {
  return (
    <div className="col">
      <div className="row">
        <label className="f" style={{flex: 1}}>Tipo<select value={m.kind} onChange={(e) => setM({...m, kind: e.target.value})}>{Object.entries(KIND).map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}</select></label>
        <label className="f" style={{flex: 2}}>Assunto (slug)<input list="subjects-dl2" value={m.subject} onChange={(e) => setM({...m, subject: e.target.value})} placeholder="ex.: cachyos" /></label>
        <datalist id="subjects-dl2">{(facets?.subjects || []).map(([s]) => <option key={s} value={s} />)}</datalist>
      </div>
      <div className="row">
        <label className="f" style={{flex: 2}}>Licença<input value={m.license} onChange={(e) => setM({...m, license: e.target.value})} placeholder="CC BY-SA 4.0, GPL, uso editorial…" /></label>
        <label className="f" style={{flex: 2}}>Tags (vírgula)<input value={m.tags} onChange={(e) => setM({...m, tags: e.target.value})} /></label>
        <label className="check" style={{marginTop: 18}}><input type="checkbox" checked={m.nonfree} onChange={(e) => setM({...m, nonfree: e.target.checked})} /> uso justo (nonfree)</label>
      </div>
    </div>
  );
}
const blankMeta = {kind: 'tela', subject: '', license: '', tags: '', nonfree: false};

function UploadModal({facets, onClose, onDone}) {
  const toast = useToast();
  const [files, setFiles] = useState([]);
  const [m, setM] = useState(blankMeta);
  const [name, setName] = useState('');
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);
  const inp = useRef();
  const add = (fl) => setFiles((x) => [...x, ...[...fl].filter((f) => f.type.startsWith('image/') || /\.(svg|png|jpe?g|webp|gif)$/i.test(f.name))]);
  const go = async () => {
    setBusy(true);
    const fd = new FormData();
    files.forEach((f) => fd.append('files', f));
    Object.entries({kind: m.kind, subject: m.subject, license: m.license, tags: m.tags, nonfree: m.nonfree, name}).forEach(([k, v]) => fd.append(k, v));
    try {
      const r = await api('/api/images', {method: 'POST', form: fd});
      setRes(r.results);
      const ok = r.results.filter((x) => x.ok).length;
      toast.ok(`${ok} de ${r.results.length} enviada(s)`);
      onDone();
    } catch (e) { toast.err(e); }
    setBusy(false);
  };
  return (
    <Modal title="Enviar imagens" size="md" onClose={onClose} foot={res ? <button className="btn" onClick={onClose}>Fechar</button> : <><button className="btn ghost" onClick={onClose}>Cancelar</button><button className="btn" disabled={!files.length || busy} onClick={go}>{busy ? 'Enviando…' : `Enviar ${files.length || ''}`}</button></>}>
      {res ? (
        <table className="t"><tbody>{res.map((r, i) => <tr key={i}><td>{r.name || r.file}</td><td>{r.ok ? <Badge kind="ok">ok{r.duplicate_of ? ` · duplicata de ${r.duplicate_of}` : ''}</Badge> : <Badge kind="bad">{r.error}</Badge>}</td></tr>)}</tbody></table>
      ) : (
        <div className="col">
          <div className={`drop ${over ? 'over' : ''}`} onClick={() => inp.current.click()} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files); }}>
            📥 Arraste imagens aqui ou clique para escolher (PNG, JPG, WEBP, SVG, GIF · até 40 MB)
            <input ref={inp} type="file" multiple accept="image/*" hidden onChange={(e) => add(e.target.files)} />
          </div>
          {files.length > 0 && <div className="small muted">{files.map((f) => f.name).join(' · ')} <button className="btn ghost sm" onClick={() => setFiles([])}>limpar</button></div>}
          <MetaFields m={m} setM={setM} facets={facets} />
          {files.length === 1 && <label className="f">Nome (opcional; padrão: tipo_assunto)<input value={name} onChange={(e) => setName(e.target.value)} placeholder="ex.: logo_meu_app" /></label>}
        </div>
      )}
    </Modal>
  );
}

function UrlModal({facets, onClose, onDone}) {
  const toast = useToast();
  const [url, setUrl] = useState('');
  const [m, setM] = useState(blankMeta);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    try {
      const r = await api('/api/images/from-url', {method: 'POST', body: {url, kind: m.kind, subject: m.subject, license: m.license, nonfree: m.nonfree, tags: m.tags.split(',').map((t) => t.trim()).filter(Boolean)}});
      toast.ok(`Adicionada: ${r.name}${r.duplicate_of ? ` (duplicata de ${r.duplicate_of})` : ''}`);
      onDone();
      onClose();
    } catch (e) { toast.err(e); }
    setBusy(false);
  };
  return (
    <Modal title="Baixar imagem por URL" size="md" onClose={onClose} foot={<><button className="btn ghost" onClick={onClose}>Cancelar</button><button className="btn" disabled={!url || busy} onClick={go}>{busy ? 'Baixando…' : 'Baixar e adicionar'}</button></>}>
      <div className="col">
        <label className="f">URL direta da imagem<input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…/arquivo.png" autoFocus /></label>
        <MetaFields m={m} setM={setM} facets={facets} />
        <div className="muted small">Use só imagens que você pode usar (licença livre ou uso editorial). A fonte (URL) fica registrada no catálogo.</div>
      </div>
    </Modal>
  );
}

function ImageDetail({name, user, onClose, onChanged, onNav}) {
  const toast = useToast();
  const confirm = useConfirm();
  const canEdit = user.role !== 'viewer';
  const d = useAsync(() => api(`/api/images/${encodeURIComponent(name)}`), [name]);
  const [m, setM] = useState(null);
  const [zoom, setZoom] = useState(false);
  useEffect(() => {
    if (d.data) {
      const e = d.data.entry;
      setM({kind: e.kind, subject: e.subject || '', license: e.license || '', tags: (e.tags || []).join(', '), nonfree: !!e.nonfree, quality: (e.quality || 'ok').split(':')[0], source_url: e.source_url || '', artist: e.artist || '', description: e.description || ''});
    }
  }, [d.data]);
  useEffect(() => {
    const h = (e) => { if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.tagName === 'SELECT') return; if (e.key === 'ArrowRight') onNav(1); if (e.key === 'ArrowLeft') onNav(-1); };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [onNav]);
  if (!d.data || !m) return <Modal title={name} onClose={onClose}><Spinner /></Modal>;
  const e = d.data.entry;
  const save = async () => {
    try {
      const r = await api(`/api/images/${encodeURIComponent(name)}`, {method: 'PATCH', body: {...m, tags: m.tags.split(',').map((t) => t.trim()).filter(Boolean)}});
      toast.ok(Object.keys(r.changed).length ? 'Salvo' : 'Nada mudou');
      onChanged();
      d.reload();
    } catch (x) { toast.err(x); }
  };
  const del = async () => {
    const use = d.data.usages.length ? `\n\n⚠️ Usada em: ${d.data.usages.join(', ')}` : '';
    if (!(await confirm({title: 'Excluir imagem', message: `Excluir "${name}"? Remove arquivo, catálogo, banco e cópia pública. Dá para desfazer só esta última exclusão.${use}`, danger: true, ok: 'Excluir'}))) return;
    try { await api(`/api/images/${encodeURIComponent(name)}`, {method: 'DELETE'}); toast.ok('Excluída'); window.dispatchEvent(new Event('painel-trash')); onChanged(); onClose(); } catch (x) { toast.err(x); }
  };
  const rename = async () => {
    const nn = prompt('Novo nome (a-z, 0-9, _):', name);
    if (!nn || nn === name) return;
    try { const r = await api(`/api/images/${encodeURIComponent(name)}/rename`, {method: 'POST', body: {new: nn}}); toast.ok(`Renomeada para ${r.new}${r.warn_usages.length ? ' — ATENÇÃO: usada em ' + r.warn_usages.join(', ') : ''}`); onChanged(); onClose(); } catch (x) { toast.err(x); }
  };
  return (
    <Modal title={<span className="mono">{name}</span>} size="xl" onClose={onClose}
      foot={<>
        <span className="muted small" style={{marginRight: 'auto'}}>← → navega entre as imagens</span>
        {canEdit && <button className="btn bad" onClick={del}>🗑 Excluir</button>}
        {canEdit && <button className="btn ghost" onClick={rename}>✏️ Renomear</button>}
        <button className="btn ghost" onClick={() => copy(name, toast)}>📋 Copiar nome</button>
        <a className="btn ghost" href={fileUrl(name)} target="_blank" rel="noreferrer">↗ Abrir arquivo</a>
        {canEdit && <button className="btn ok" onClick={save}>💾 Salvar</button>}
      </>}>
      <div className="grid2" style={{gridTemplateColumns: 'minmax(0,1.3fr) minmax(0,1fr)'}}>
        <div>
          <div className="pic-big" style={{cursor: 'zoom-in'}} onClick={() => setZoom(true)}>{d.data.file_exists ? <img src={thumbUrl(name, 1000)} alt={name} /> : <span className="muted">Arquivo ausente na images/private/originals/</span>}</div>
          <div className="row small" style={{marginTop: 8}}>
            <Badge kind={KIND[e.kind]?.[1]}>{KIND[e.kind]?.[0] || e.kind}</Badge>
            <span className="muted">{e.width}×{e.height} · {fmtBytes(d.data.file_bytes ?? e.bytes)} · proporção {e.aspect} ({e.aspect_class})</span>
          </div>
          <div style={{marginTop: 10, padding: 10, border: '1px solid var(--line)', borderRadius: 4}} className="small">
            <b>{d.data.public ? '🌐 ' : '🔒 '}GitHub:</b> {d.data.public_reason}
            {d.data.public_copy && <div className="muted">Há cópia pública em images/public.</div>}
          </div>
        </div>
        <div className="col">
          {canEdit ? (
            <>
              <label className="f">Descrição (o que a imagem mostra){e.description_by && <span className="muted small"> · {e.description_by}</span>}<textarea rows={4} value={m.description} onChange={(x) => setM({...m, description: x.target.value})} placeholder="Ex.: Foto de um homem de barba e jaqueta escura (Guillaume Gallet), em evento sobre IA" /></label>
              <MetaFields m={m} setM={setM} facets={null} />
              <div className="row">
                <label className="f" style={{flex: 1}}>Qualidade<select value={m.quality} onChange={(x) => setM({...m, quality: x.target.value})}><option value="ok">ok</option><option value="check">check (conferir)</option><option value="low">low (descartar)</option></select></label>
                <label className="f" style={{flex: 2}}>Autor<input value={m.artist} onChange={(x) => setM({...m, artist: x.target.value})} /></label>
              </div>
              <label className="f">Fonte (URL)<input value={m.source_url} onChange={(x) => setM({...m, source_url: x.target.value})} /></label>
            </>
          ) : (
            <div className="kv"><div>Descrição</div><div>{e.description}</div><div>Assunto</div><div>{e.subject}</div><div>Licença</div><div>{e.license}</div><div>Qualidade</div><div>{e.quality}</div></div>
          )}
          <div className="kv small">
            <div>sha1</div><div className="mono" style={{wordBreak: 'break-all'}}>{e.sha1}</div>
            <div>Fonte</div><div>{e.source_url ? <a href={e.source_url} target="_blank" rel="noreferrer">{e.source_url}</a> : e.source_key}</div>
            <div>Banco privado</div><div>{d.data.db ? `${d.data.db.file} · ${fmtBytes(d.data.db.bytes)}` : <span className="muted">fora do banco (use Sincronizar)</span>}</div>
            <div>Usada em</div><div>{d.data.usages.length ? d.data.usages.join(', ') : <span className="muted">nenhum plan_data.py encontrado</span>}</div>
          </div>
        </div>
      </div>
      {zoom && (
        <div className="overlay" style={{zIndex: 70, alignItems: 'center'}} onClick={() => setZoom(false)}>
          <div style={{background: 'var(--checker)', maxWidth: '96vw', maxHeight: '92vh', display: 'flex'}}><img src={fileUrl(name)} style={{maxWidth: '96vw', maxHeight: '92vh', objectFit: 'contain'}} alt="" /></div>
        </div>
      )}
    </Modal>
  );
}

function Duplicates({user}) {
  const d = useAsync(() => api('/api/images/duplicates'), []);
  return (
    <>
      <UndoBar onDone={d.reload} />
      <ImageGroups title={`Duplicatas (mesmo sha1) · ${d.data ? d.data.total_groups : '…'} grupo(s)`} data={d.data} loading={d.loading} canEdit={user.role !== 'viewer'} onReload={d.reload} empty="Nenhuma duplicata." />
    </>
  );
}

function Similars({user}) {
  const [rigor, setRigor] = useState('rigoroso');
  const [subject, setSubject] = useState('');
  const [kind, setKind] = useState('');
  const subjectQuery = useDebounced(subject);
  const d = useAsync(() => api('/api/images/similar?' + qs({rigor, subject: subjectQuery, kind})), [rigor, subjectQuery, kind]);
  const start = useStartJob(d.reload);
  const canEdit = user.role !== 'viewer';
  const tools = (
    <div className="row">
      <select value={rigor} onChange={(e) => setRigor(e.target.value)} aria-label="Rigor">
        <option value="rigoroso">Rigoroso</option>
        <option value="normal">Normal</option>
        <option value="solto">Solto</option>
      </select>
      <select value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Tipo">
        <option value="">Todos os tipos</option>
        {Object.entries(KIND).map(([k, [label]]) => <option key={k} value={k}>{label}</option>)}
      </select>
      <input list="sim-subjects" placeholder="Assunto" style={{width: 150}} value={subject} onChange={(e) => setSubject(e.target.value)} aria-label="Assunto" />
      <datalist id="sim-subjects">{(d.data?.subjects || []).map((item) => <option key={item} value={item} />)}</datalist>
      {canEdit && <button className="btn sm" onClick={() => start('similar_images')}>Procurar similares</button>}
      <button className="btn ghost sm" onClick={d.reload}>Atualizar</button>
    </div>
  );
  const when = d.data?.built ? ` · busca ${new Date(d.data.built * 1000).toLocaleString('pt-BR')}` : '';
  const empty = d.data?.built ? 'Nenhum grupo neste rigor. Tente um rigor mais solto.' : 'Ainda não houve uma busca. Ela roda em segundo plano e não apaga nada.';
  return (
    <>
      <UndoBar onDone={d.reload} />
      <ImageGroups title={`Similares · ${d.data ? d.data.total_groups : '…'} grupo(s)${when}`} data={d.data} loading={d.loading} canEdit={canEdit} onReload={d.reload} tools={tools} showDismiss empty={empty} />
    </>
  );
}

function FileCheck({user}) {
  const toast = useToast();
  const confirm = useConfirm();
  const [r, setR] = useState(null);
  const [busy, setBusy] = useState(false);
  const run = async () => { setBusy(true); try { setR(await api('/api/images/check-files', {method: 'POST'})); } catch (e) { toast.err(e); } setBusy(false); };
  const purge = async () => {
    if (!(await confirm({title: 'Remover entradas sem arquivo', message: `Excluir do catálogo/banco as ${r.missing_total} entradas cujo arquivo não existe mais na images/private/originals/?`, danger: true, ok: 'Remover'}))) return;
    try { const x = await api('/api/images/bulk', {method: 'POST', body: {names: r.missing, action: 'delete'}}); toast.ok(`${x.done} entradas removidas`); run(); } catch (e) { toast.err(e); }
  };
  return (
    <Box title="Catálogo × disco" tools={<button className="btn sm" onClick={run} disabled={busy}>{busy ? 'Conferindo…' : 'Conferir agora'}</button>}>
      {!r ? <div className="muted">Compara o catálogo com a pasta images/private/originals/: acha entradas sem arquivo e arquivos soltos sem entrada.</div> : (
        <div className="grid2">
          <div>
            <h4>Entradas sem arquivo ({r.missing_total})</h4>
            {r.missing.length ? <><pre className="small" style={{maxHeight: 280, overflow: 'auto'}}>{r.missing.join('\n')}</pre>{user.role !== 'viewer' && <button className="btn bad sm" style={{marginTop: 8}} onClick={purge}>Remover essas entradas</button>}</> : <div className="muted">✅ Todas as entradas têm arquivo.</div>}
          </div>
          <div>
            <h4>Arquivos soltos na images/private/originals/ ({r.orphans_total})</h4>
            {r.orphans.length ? <pre className="small" style={{maxHeight: 280, overflow: 'auto'}}>{r.orphans.join('\n')}</pre> : <div className="muted">✅ Nenhum arquivo solto.</div>}
          </div>
        </div>
      )}
    </Box>
  );
}
