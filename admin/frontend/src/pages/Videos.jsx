import React, {useEffect, useRef, useState} from 'react';
import {api, authUrl, getToken, qs} from '../api.js';
import {LoadMore, ViewOptions, gridStyle, rowThumb, useSlice, useView} from '../components/browse.jsx';
import {UploadProgress} from '../components/upload-progress.jsx';
import {Badge, Box, Empty, Modal, Spinner, copy, fmtBytes, fmtDur, fmtNum, useAsync, useConfirm, useDebounced, useToast} from '../components/ui.jsx';

const FIELDS = [['title', 'Título', 'ex.: Corredor de data center'], ['subject', 'Assunto *', 'ex.: servidores'], ['description', 'Descrição (o que aparece no vídeo)', ''], ['tags', 'Tags (vírgula)', ''], ['source', 'Banco de origem', 'Shutterstock, Pexels…'], ['source_url', 'Página de origem', 'https://…'], ['artist', 'Autor', ''], ['license', 'Licença', '']];
const BATCH_FIELDS = FIELDS.filter(([key]) => ['subject', 'tags', 'source', 'license'].includes(key));
// situação: [selo curto, cor, texto do filtro]
const STATES = {both: ['Mac + Telegram', 'ok', 'No Mac e no Telegram'], local: ['só no Mac', 'warn', 'Só no Mac (sem backup)'], cloud: ['só no Telegram', 'blue', 'Só no Telegram'], lost: ['sumiu', 'bad', 'Sumiram']};
const SORTS = {bytes: 'Mais pesados', duration: 'Mais longos', added: 'Mais recentes', name: 'Nome A→Z'};
// ação: tarefa do servidor e em que situação ela vale
const ACTIONS = {upload: ['videos_upload', ['local']], download: ['videos_download', ['cloud']], check: ['videos_check', ['both', 'cloud', 'local', 'lost']], free: ['videos_free', ['both']], import: ['videos_import', []]};
const videoUrl = (name, kind) => authUrl(`/api/videos/${encodeURIComponent(name)}/${kind}`);

const StateBadge = ({video}) => <Badge kind={STATES[video.state][1]}>{STATES[video.state][0]}</Badge>;

// Capa do vídeo: com o mouse em cima, passa os quadros dele. Só carrega os quadros nessa hora
function Cover({name, frames = 0, style}) {
  const [frame, setFrame] = useState(0);
  const [empty, setEmpty] = useState(false);
  const timer = useRef();
  const stop = () => { clearInterval(timer.current); setFrame(0); };
  useEffect(() => stop, []); // eslint-disable-line
  const play = async () => {
    stop();
    const mine = {};
    timer.current = mine;
    const loaded = await Promise.all(Array.from({length: frames}, (_, i) => new Promise((done) => {
      const image = new Image();
      image.onload = () => done(i + 1);
      image.onerror = () => done(0);
      image.src = videoUrl(name, `frame/${i + 1}`);
    })));
    const ready = loaded.filter(Boolean);
    // o mouse pode ter saído enquanto carregava
    if (timer.current !== mine || ready.length < 2) return;
    let step = 0;
    setFrame(ready[0]);
    timer.current = setInterval(() => { step = (step + 1) % ready.length; setFrame(ready[step]); }, 450);
  };
  if (empty) return <div className="muted" style={{...style, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 28}}>🎞️</div>;
  return <img loading="lazy" src={videoUrl(name, frame ? `frame/${frame}` : 'thumb')} alt={name} style={style} onMouseEnter={play} onMouseLeave={() => { timer.current = clearInterval(timer.current); setFrame(0); }} onError={() => !frame && setEmpty(true)} />;
}

const DataFields = ({fields, data, setData}) => fields.map(([key, label, placeholder]) => (
  <label className="f" key={key}>{label}<input value={data[key] || ''} placeholder={placeholder} onChange={(e) => setData({...data, [key]: e.target.value})} /></label>
));

// Acompanha as tarefas de vídeo: enquanto há uma rodando, atualiza a lista
function useVideoJobs(onProgress) {
  const [jobs, setJobs] = useState([]);
  const seen = useRef('');
  useEffect(() => {
    let alive = true;
    let timer;
    const tick = async () => {
      try {
        const recent = (await api('/api/jobs')).filter((j) => j.preset.startsWith('videos_') && (j.status === 'running' || Date.now() / 1000 - j.ended < 60));
        const full = await Promise.all(recent.slice(0, 4).map(async (j) => {
          const {text} = await api(`/api/jobs/${j.id}`);
          return {...j, lines: text.trim().split('\n')};
        }));
        if (!alive) return;
        setJobs(full);
        const mark = full.map((j) => j.id + j.status + j.lines.filter((l) => !l.endsWith('%')).length).join();
        if (mark !== seen.current) onProgress();
        seen.current = mark;
      } catch { /* painel reiniciando: tenta de novo na próxima volta */ }
      if (alive) timer = setTimeout(tick, 2000);
    };
    tick();
    return () => { alive = false; clearTimeout(timer); };
  }, []); // eslint-disable-line
  return jobs;
}

function JobBanner({job}) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const problems = job.lines.filter((l) => l.includes('!!')).length;
  const cancel = async () => { try { await api(`/api/jobs/${job.id}/cancel`, {method: 'POST'}); toast.ok('Cancelando…'); } catch (e) { toast.err(e); } };
  return (
    <div className="banner" style={{background: 'var(--card)', color: 'var(--text)', borderColor: 'var(--line)'}}>
      {job.status === 'running' ? <Spinner /> : problems || job.status === 'error' ? '⚠️' : '✅'}
      <b>{job.title}</b>
      <span className="muted small" style={{flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'}}>{job.lines[job.lines.length - 1]}</span>
      <button className="btn ghost sm" onClick={() => setOpen(true)}>Detalhes</button>
      {job.status === 'running' && <button className="btn ghost sm" onClick={cancel}>Cancelar</button>}
      {open && <Modal title={job.title} size="md" onClose={() => setOpen(false)}><div className="logbox">{job.lines.join('\n')}</div></Modal>}
    </div>
  );
}

export default function Videos({user}) {
  const canEdit = user.role !== 'viewer';
  const toast = useToast();
  const confirm = useConfirm();
  const [filters, setFilters] = useState({q: '', subject: '', state: '', sort: 'bytes'});
  const [selected, setSelected] = useState(new Set());
  const [open, setOpen] = useState(null);
  const [adding, setAdding] = useState(false);
  const [view, setView] = useView('videos', {mode: 'grid', size: 230});
  const q = useDebounced(filters.q);
  const list = useAsync(() => api('/api/videos?' + qs({...filters, q})), [q, filters.subject, filters.state, filters.sort]);
  const jobs = useVideoJobs(list.reload);
  const items = list.data?.items || [];
  const visible = useSlice(items, JSON.stringify({...filters, q}));
  const totals = list.data?.totals;
  const chosen = items.filter((v) => selected.has(v.name));
  const filter = (patch) => { setFilters({...filters, ...patch}); setSelected(new Set()); };
  const toggle = (name) => setSelected((old) => { const next = new Set(old); next.has(name) ? next.delete(name) : next.add(name); return next; });
  const able = (action, videos) => videos.filter((v) => ACTIONS[action][1].includes(v.state));

  const run = async (action, videos) => {
    const names = videos && able(action, videos).map((v) => v.name);
    const size = fmtBytes((videos ? able(action, videos) : []).reduce((sum, v) => sum + v.bytes, 0));
    if (action === 'free' && !(await confirm({title: 'Apagar do Mac', message: `Apagar ${names.length} vídeo(s) deste Mac e liberar ${size}?\n\nAntes de apagar cada um, confiro se a cópia está inteira no Telegram. Dá para baixar de volta quando quiser.`, danger: true, ok: 'Apagar do Mac'}))) return;
    try {
      await api('/api/jobs/run', {method: 'POST', body: {preset: ACTIONS[action][0], params: names ? {names} : {}}});
      toast.ok('Começou: acompanhe aqui em cima');
      setSelected(new Set());
      setOpen(null);
    } catch (e) { toast.err(e); }
  };

  const ActionButton = ({action, kind = '', children}) => {
    const count = able(action, chosen).length;
    return <button className={`btn sm ${kind}`} disabled={!count} title={count ? '' : 'Nenhum dos selecionados permite isso'} onClick={() => run(action, chosen)}>{children} ({count})</button>;
  };

  return (
    <div className="fade-in">
      {jobs.map((job) => <JobBanner key={job.id} job={job} />)}
      <UploadProgress />
      {canEdit && list.data?.pending > 0 && !jobs.some((job) => job.preset === 'videos_import' && job.status === 'running') && (
        <div className="banner">
          🎬 <span style={{flex: 1}}><b>{list.data.pending} vídeo(s) pesado(s) esperando conversão para H.264.</b> Já estão catalogados; os originais ficam como estão. O HD precisa estar ligado.</span>
          <button className="btn sm" onClick={() => run('import')}>Converter e incluir</button>
        </div>
      )}
      {totals && (
        <div className="stats">
          {[['local', 'orange', '💻'], ['both', 'green', '✅'], ['cloud', 'blue', '☁️'], ...(totals.lost.count ? [['lost', 'red', '⚠️']] : [])].map(([state, color, icon]) => (
            <div key={state} className={`stat ${color}`} style={{cursor: 'pointer'}} onClick={() => filter({state: filters.state === state ? '' : state})}>
              <div className="i">{icon}</div><div className="n">{fmtBytes(totals[state].bytes)}</div><div className="l">{STATES[state][2]} · {fmtNum(totals[state].count)}</div>
            </div>
          ))}
        </div>
      )}
      <Box flush title={`Vídeos de stock${list.data ? ` · ${fmtNum(items.length)}` : ''}`} tools={(
        <div className="row">
          {canEdit && <>
          <button className="btn sm" onClick={() => setAdding(true)}>⬆️ Adicionar vídeos</button>
          <button className="btn sm purple" disabled={!totals?.local.count} onClick={() => run('upload')}>☁️ Enviar todos os que faltam</button>
          <button className="btn sm ghost" onClick={() => run('check')}>🔍 Conferir no Telegram</button>
          </>}
          <ViewOptions view={view} onChange={setView} />
        </div>
      )}>
        <div className="row" style={{padding: 14, borderBottom: '1px solid var(--line)'}}>
          <input type="search" placeholder="Buscar nome, assunto, descrição, tag…" style={{minWidth: 280}} value={filters.q} onChange={(e) => filter({q: e.target.value})} />
          <select value={filters.state} onChange={(e) => filter({state: e.target.value})}><option value="">Onde está: todos</option>{Object.entries(STATES).map(([k, s]) => <option key={k} value={k}>{s[2]}</option>)}</select>
          <select value={filters.subject} onChange={(e) => filter({subject: e.target.value})}><option value="">Todos os assuntos</option>{(list.data?.subjects || []).map((s) => <option key={s}>{s}</option>)}</select>
          <select value={filters.sort} onChange={(e) => filter({sort: e.target.value})}>{Object.entries(SORTS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          {items.length > 0 && <button className="btn ghost sm" onClick={() => setSelected(chosen.length === items.length ? new Set() : new Set(items.map((v) => v.name)))}>{chosen.length === items.length ? 'Limpar seleção' : 'Selecionar todos'}</button>}
        </div>
        {chosen.length > 0 && canEdit && (
          <div className="row" style={{padding: '9px 14px', background: 'rgba(60,141,188,.12)', borderBottom: '1px solid var(--line)', position: 'sticky', top: -18, zIndex: 5, backdropFilter: 'blur(6px)'}}>
            <b>{chosen.length} selecionado(s) · {fmtBytes(chosen.reduce((sum, v) => sum + v.bytes, 0))}</b>
            <span className="grow" />
            <ActionButton action="upload" kind="purple">☁️ Enviar ao Telegram</ActionButton>
            <ActionButton action="download">⬇️ Baixar para o Mac</ActionButton>
            <ActionButton action="check" kind="ghost">🔍 Conferir</ActionButton>
            {user.role === 'admin' && <ActionButton action="free" kind="bad">🗑 Apagar do Mac</ActionButton>}
          </div>
        )}
        {list.error ? <Empty>{list.error.message}</Empty> : !list.data ? <div className="empty"><Spinner /></div> : items.length === 0 ? <Empty>Nenhum vídeo por aqui.</Empty> : view.mode === 'grid' ? (
          <div className="igrid" style={gridStyle(view)}>
            {visible.items.map((video) => (
              <div key={video.name} className={`icard ${selected.has(video.name) ? 'sel' : ''}`} onClick={() => setOpen(video)}>
                <input type="checkbox" className="chk" checked={selected.has(video.name)} onClick={(e) => e.stopPropagation()} onChange={() => toggle(video.name)} />
                <div className="tags"><StateBadge video={video} /></div>
                <div className="pic" style={{height: view.size * 0.58}}><Cover name={video.name} frames={list.data.frames} style={{width: '100%', height: '100%', objectFit: 'contain'}} /></div>
                <div className="meta"><div className="nm" style={{wordBreak: 'normal'}}>{video.title || video.name}</div><div className="muted"><b>{fmtBytes(video.bytes)}</b> · {video.width}×{video.height} · {fmtDur(video.duration)} · {video.subject}</div></div>
              </div>
            ))}
          </div>
        ) : (
          <table className="t">
            <thead><tr><th style={{width: 30}} /><th>Prévia</th>{[['name', 'Título'], [null, 'Onde está'], [null, 'Assunto'], [null, 'Tags'], [null, 'Dimensão'], ['duration', 'Duração'], ['bytes', 'Tamanho'], ['added', 'Incluído']].map(([key, label]) => <th key={label} className={key ? 'sort' : ''} onClick={() => key && filter({sort: key})}>{label} {key && filters.sort === key ? '▾' : ''}</th>)}</tr></thead>
            <tbody>
              {visible.items.map((video) => (
                <tr key={video.name} className={selected.has(video.name) ? 'sel' : ''} style={{cursor: 'pointer'}} onClick={() => setOpen(video)}>
                  <td onClick={(e) => e.stopPropagation()}><input type="checkbox" checked={selected.has(video.name)} onChange={() => toggle(video.name)} /></td>
                  <td><Cover name={video.name} frames={list.data.frames} style={{height: rowThumb(view), aspectRatio: '16/9', objectFit: 'cover', display: 'block', borderRadius: 3}} /></td>
                  <td><b>{video.title || video.name}</b><div className="muted small" style={{maxWidth: 420, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'}} title={video.description}>{video.description}</div></td>
                  <td><StateBadge video={video} /></td><td>{video.subject}</td><td className="small muted" style={{maxWidth: 220}}>{video.tags}</td>
                  <td className="num">{video.width}×{video.height}</td><td className="num">{fmtDur(video.duration)}</td><td className="num"><b>{fmtBytes(video.bytes)}</b></td><td className="small">{video.added}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <LoadMore list={visible} />
      </Box>
      {open && <Detail video={open} user={user} run={run} onClose={() => setOpen(null)} onChanged={list.reload} />}
      {adding && <AddVideos maxBytes={list.data?.max_bytes ?? Infinity} onClose={() => setAdding(false)} onDone={list.reload} />}
    </div>
  );
}

function Detail({video, user, run, onClose, onChanged}) {
  const toast = useToast();
  const canEdit = user.role !== 'viewer';
  const [data, setData] = useState(video);
  const isHere = ['both', 'local'].includes(video.state);
  const save = async () => {
    try {
      await api(`/api/videos/${encodeURIComponent(video.name)}`, {method: 'PATCH', body: Object.fromEntries(FIELDS.map(([key]) => [key, data[key] || '']))});
      toast.ok('Salvo');
      onChanged();
      onClose();
    } catch (e) { toast.err(e); }
  };
  return (
    <Modal title={video.title || video.name} size="xl" onClose={onClose} foot={<>
      {canEdit && video.state === 'local' && <button className="btn purple" onClick={() => run('upload', [video])}>☁️ Enviar ao Telegram</button>}
      {canEdit && video.state === 'cloud' && <button className="btn" onClick={() => run('download', [video])}>⬇️ Baixar para o Mac</button>}
      {user.role === 'admin' && video.state === 'both' && <button className="btn bad" onClick={() => run('free', [video])}>🗑 Apagar do Mac</button>}
      <button className="btn ghost" onClick={() => copy(video.name, toast)}>📋 Copiar nome</button>
      {canEdit && <button className="btn ok" disabled={!data.subject} onClick={save}>💾 Salvar</button>}
    </>}>
      <div className="grid2" style={{gridTemplateColumns: 'minmax(0,1.5fr) minmax(0,1fr)'}}>
        <div>
          <video src={videoUrl(video.name, 'preview')} poster={videoUrl(video.name, 'thumb')} controls loop style={{width: '100%', maxHeight: '60vh', background: '#000'}} />
          <div className="small muted">Prévia leve, sem som. {isHere && <a href={videoUrl(video.name, 'file')} target="_blank" rel="noreferrer">Abrir o original</a>}</div>
          <div className="row small muted" style={{marginTop: 8}}><StateBadge video={video} /> {video.width}×{video.height} · {video.fps} fps · {video.codec} · {fmtDur(video.duration)} · {fmtBytes(video.bytes)}</div>
          {!isHere && <div className="small" style={{marginTop: 8}}>{video.state === 'cloud' ? 'O original está só no Telegram: a skill baixa sozinha quando precisar.' : '⚠️ O arquivo não está no Mac nem no Telegram.'}</div>}
          <div className="small muted mono" style={{marginTop: 8}}>{video.name}</div>
          {video.checked && <div className="small muted" style={{marginTop: 8}}>Backup conferido em {video.checked}</div>}
          {video.exception && <div className="small" style={{marginTop: 8}}>⚠️ Abaixo de Full HD: {video.exception}</div>}
        </div>
        <fieldset className="col" disabled={!canEdit} style={{border: 0, padding: 0, margin: 0}}><DataFields fields={FIELDS} data={data} setData={setData} /></fieldset>
      </div>
    </Modal>
  );
}

// Envia um arquivo ao painel, com progresso (o fetch não informa o progresso do envio)
const sendFile = (file, data, onProgress) => new Promise((resolve, reject) => {
  const form = new FormData();
  form.append('file', file);
  Object.entries(data).forEach(([key, value]) => form.append(key, value));
  const request = new XMLHttpRequest();
  request.open('POST', '/api/videos');
  request.setRequestHeader('Authorization', `Bearer ${getToken()}`);
  request.upload.onprogress = (e) => onProgress(e.loaded === e.total ? 'conferindo…' : `${Math.round((100 * e.loaded) / e.total)}%`);
  request.onload = () => {
    let answer = {};
    try { answer = JSON.parse(request.responseText); } catch { /* resposta sem JSON: usa o código */ }
    if (request.status === 200) resolve(answer);
    else reject(new Error(typeof answer.detail === 'string' ? answer.detail : `erro ${request.status}`));
  };
  request.onerror = () => reject(new Error('o painel não respondeu'));
  request.send(form);
});

function AddVideos({maxBytes, onClose, onDone}) {
  const input = useRef();
  const [files, setFiles] = useState([]);
  const [data, setData] = useState({subject: '', tags: '', source: '', license: '', exception: ''});
  const [status, setStatus] = useState({});
  const [phase, setPhase] = useState('choose');
  const [tooBig, setTooBig] = useState([]);
  const add = (found) => {
    const all = [...found];
    setTooBig(all.filter((f) => f.size > maxBytes));
    setFiles((old) => [...old, ...all.filter((f) => f.size <= maxBytes && /\.(mp4|mov|m4v|webm|mkv)$/i.test(f.name) && !old.some((o) => o.name === f.name))]);
  };
  const save = async () => {
    setPhase('sending');
    for (const file of files) {
      const show = (text) => setStatus((old) => ({...old, [file.name]: text}));
      try { show(`✅ ${(await sendFile(file, data, show)).name}`); onDone(); } catch (e) { show(`❌ ${e.message}`); }
    }
    setPhase('done');
  };
  return (
    <Modal title="Adicionar vídeos de stock" size="md" onClose={() => phase !== 'sending' && onClose()} foot={phase === 'done' ? <button className="btn" onClick={onClose}>Fechar</button> : <><button className="btn ghost" disabled={phase === 'sending'} onClick={onClose}>Cancelar</button><button className="btn" disabled={!files.length || !data.subject.trim() || phase === 'sending'} onClick={save}>{phase === 'sending' ? 'Adicionando…' : `Adicionar ${files.length || ''}`}</button></>}>
      <div className="col">
        {phase === 'choose' && (
          <div className="drop" onClick={() => input.current.click()} onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); add(e.dataTransfer.files); }}>
            📥 Arraste os vídeos aqui ou clique para escolher (pode ser vários, até 2 GB cada)
            <input ref={input} type="file" multiple accept="video/*,.mkv" hidden onChange={(e) => add(e.target.files)} />
          </div>
        )}
        {tooBig.length > 0 && <div className="banner">Passa de 2 GB e não entra: {tooBig.map((f) => `${f.name} (${(f.size / 1e9).toFixed(2)} GB)`).join(', ')}</div>}
        {files.length > 0 && (
          <div style={{maxHeight: 220, overflow: 'auto'}}><table className="t"><tbody>{files.map((f) => <tr key={f.name}><td className="small">{f.name}</td><td className="num small">{fmtBytes(f.size)}</td><td className="small">{status[f.name] || ''}</td></tr>)}</tbody></table></div>
        )}
        {phase === 'choose' && <>
          <div className="muted small">Estes dados valem para todos; depois dá para ajustar um a um.</div>
          <DataFields fields={BATCH_FIELDS} data={data} setData={setData} />
          <label className="f">Justificativa (só para vídeo abaixo de Full HD)<input value={data.exception} onChange={(e) => setData({...data, exception: e.target.value})} /></label>
        </>}
      </div>
    </Modal>
  );
}
