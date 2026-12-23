import React, {useEffect, useRef, useState} from 'react';
import {api, authUrl, qs} from '../api.js';
import {Badge, Box, Empty, Modal, Spinner, copy, fmtBytes, fmtDur, fmtNum, useAsync, useConfirm, useDebounced, useToast} from '../components/ui.jsx';
import {useStartJob} from './Jobs.jsx';

const FIELDS = [['subject', 'Assunto *', 'ex.: servidores'], ['description', 'Descrição (o que aparece no vídeo)', ''], ['tags', 'Tags (vírgula)', ''], ['source', 'Banco de origem', 'Pexels, Pixabay…'], ['source_url', 'Página de origem', 'https://…'], ['artist', 'Autor', ''], ['license', 'Licença', 'Pexels License, CC0…']];
const BLANK = Object.fromEntries([...FIELDS.map(([key]) => [key, '']), ['exception', '']]);
const videoUrl = (name, kind) => authUrl(`/api/videos/${encodeURIComponent(name)}/${kind}`);

function CloudBadge({video}) {
  if (video.remote_id) return <Badge kind="ok">na nuvem</Badge>;
  return <Badge kind="warn">{video.local ? 'falta enviar' : 'arquivo sumiu'}</Badge>;
}

function DataFields({data, setData}) {
  return FIELDS.map(([key, label, placeholder]) => (
    <label className="f" key={key}>{label}<input value={data[key] || ''} placeholder={placeholder} onChange={(e) => setData({...data, [key]: e.target.value})} /></label>
  ));
}

export default function Videos({user}) {
  const canEdit = user.role !== 'viewer';
  const start = useStartJob();
  const confirm = useConfirm();
  const [filters, setFilters] = useState({q: '', subject: '', place: ''});
  const [open, setOpen] = useState(null);
  const [sending, setSending] = useState(false);
  const q = useDebounced(filters.q);
  const list = useAsync(() => api('/api/videos?' + qs({...filters, q})), [q, filters.subject, filters.place]);
  const items = list.data?.items || [];
  const send = async () => {
    if (await confirm({title: 'Enviar ao Telegram Drive', message: 'Envia todos os vídeos que ainda não estão na nuvem. O Telegram Drive precisa estar aberto neste computador. Continuar?', ok: 'Enviar'})) start('videos_send');
  };
  return (
    <div className="fade-in">
      <Box flush title={`Vídeos de stock${list.data ? ` · ${fmtNum(items.length)} · ${fmtBytes(list.data.bytes)}` : ''}`} tools={
        <div className="row">
          {canEdit && <button className="btn sm" onClick={() => setSending(true)}>⬆️ Adicionar vídeo</button>}
          {user.role === 'admin' && <button className="btn sm purple" onClick={send}>☁️ Enviar ao Telegram Drive</button>}
        </div>
      }>
        <div className="row" style={{padding: 14, borderBottom: '1px solid var(--line)'}}>
          <input type="search" placeholder="Buscar nome, assunto, descrição, tag, autor…" style={{minWidth: 300}} value={filters.q} onChange={(e) => setFilters({...filters, q: e.target.value})} />
          <select value={filters.subject} onChange={(e) => setFilters({...filters, subject: e.target.value})}><option value="">Todos os assuntos</option>{(list.data?.subjects || []).map((s) => <option key={s}>{s}</option>)}</select>
          <select value={filters.place} onChange={(e) => setFilters({...filters, place: e.target.value})}><option value="">Nuvem: todos</option><option value="cloud">Já na nuvem</option><option value="pending">Faltam enviar</option></select>
        </div>
        {list.error ? <Empty>{list.error.message}</Empty> : !list.data ? <div className="empty"><Spinner /></div> : items.length === 0 ? <Empty>Nenhum vídeo por aqui.</Empty> : (
          <div className="igrid" style={{gridTemplateColumns: 'repeat(auto-fill,minmax(230px,1fr))'}}>
            {items.map((video) => (
              <div key={video.name} className="icard" onClick={() => setOpen(video)}>
                <div className="tags"><CloudBadge video={video} /></div>
                <div className="pic" style={{height: 135}}><img loading="lazy" src={videoUrl(video.name, 'thumb')} alt={video.name} /></div>
                <div className="meta"><div className="nm">{video.name}</div><div className="muted">{video.subject} · {video.width}×{video.height} · {fmtDur(video.duration)} · {fmtBytes(video.bytes)}</div></div>
              </div>
            ))}
          </div>
        )}
      </Box>
      {open && <Detail video={open} canEdit={canEdit} onClose={() => setOpen(null)} onChanged={list.reload} />}
      {sending && <AddVideo onClose={() => setSending(false)} onDone={list.reload} />}
    </div>
  );
}

function Detail({video, canEdit, onClose, onChanged}) {
  const toast = useToast();
  const confirm = useConfirm();
  const [data, setData] = useState(video);
  useEffect(() => setData(video), [video]);
  const path = `/api/videos/${encodeURIComponent(video.name)}`;
  const run = async (request, message) => {
    try { await api(path, request); toast.ok(message); onChanged(); onClose(); } catch (e) { toast.err(e); }
  };
  const save = () => run({method: 'PATCH', body: Object.fromEntries(FIELDS.map(([key]) => [key, data[key] || '']))}, 'Salvo');
  const remove = async () => {
    const cloud = video.remote_id ? ' A cópia do Telegram Drive continua lá.' : ' Ele não está na nuvem: não dá para desfazer.';
    if (await confirm({title: 'Excluir vídeo', message: `Excluir "${video.name}" deste computador?${cloud}`, danger: true, ok: 'Excluir'})) run({method: 'DELETE'}, 'Excluído');
  };
  return (
    <Modal title={<span className="mono">{video.name}</span>} size="xl" onClose={onClose} foot={<>
      {canEdit && <button className="btn bad" onClick={remove}>🗑 Excluir</button>}
      <button className="btn ghost" onClick={() => copy(video.file, toast)}>📋 Copiar caminho</button>
      {canEdit && <button className="btn ok" disabled={!data.subject} onClick={save}>💾 Salvar</button>}
    </>}>
      <div className="grid2" style={{gridTemplateColumns: 'minmax(0,1.5fr) minmax(0,1fr)'}}>
        <div>
          {video.local ? <video src={videoUrl(video.name, 'file')} controls style={{width: '100%', maxHeight: '60vh', background: '#000'}} /> : <Empty>O arquivo não está neste computador.</Empty>}
          <div className="row small muted" style={{marginTop: 8}}><CloudBadge video={video} /> {video.width}×{video.height} · {video.fps} fps · {video.codec} · {fmtDur(video.duration)} · {fmtBytes(video.bytes)}</div>
          {video.exception && <div className="small" style={{marginTop: 8}}>⚠️ Abaixo de Full HD: {video.exception}</div>}
        </div>
        <fieldset className="col" disabled={!canEdit} style={{border: 0, padding: 0, margin: 0}}><DataFields data={data} setData={setData} /></fieldset>
      </div>
    </Modal>
  );
}

function AddVideo({onClose, onDone}) {
  const toast = useToast();
  const input = useRef();
  const [file, setFile] = useState(null);
  const [data, setData] = useState(BLANK);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    const form = new FormData();
    form.append('file', file);
    Object.entries(data).forEach(([key, value]) => form.append(key, value));
    try {
      const video = await api('/api/videos', {method: 'POST', form});
      toast.ok(`Adicionado: ${video.name}`);
      onDone();
      onClose();
    } catch (e) { toast.err(e); setBusy(false); }
  };
  return (
    <Modal title="Adicionar vídeo de stock" size="md" onClose={onClose} foot={<><button className="btn ghost" onClick={onClose}>Cancelar</button><button className="btn" disabled={!file || !data.subject.trim() || busy} onClick={save}>{busy ? 'Adicionando…' : 'Adicionar'}</button></>}>
      <div className="col">
        <div className="drop" onClick={() => input.current.click()} onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); setFile(e.dataTransfer.files[0]); }}>
          {file ? `${file.name} · ${fmtBytes(file.size)}` : '📥 Arraste o vídeo aqui ou clique para escolher'}
          <input ref={input} type="file" accept="video/*" hidden onChange={(e) => setFile(e.target.files[0])} />
        </div>
        <DataFields data={data} setData={setData} />
        <label className="f">Justificativa (só para vídeo abaixo de Full HD)<input value={data.exception} onChange={(e) => setData({...data, exception: e.target.value})} /></label>
      </div>
    </Modal>
  );
}
