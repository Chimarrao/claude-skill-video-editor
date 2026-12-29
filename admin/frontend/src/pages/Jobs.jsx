import React, {useEffect, useRef, useState} from 'react';
import {useNavigate, useSearchParams} from 'react-router-dom';
import {api} from '../api.js';
import {Badge, Box, Empty, Modal, Spinner, fmtTime, useAsync, useConfirm, useToast} from '../components/ui.jsx';

const ST = {running: ['rodando', 'blue'], done: ['concluída', 'ok'], error: ['erro', 'bad'], cancelled: ['cancelada', 'gray'], interrupted: ['interrompida', 'warn']};

// Inicia uma tarefa e leva para a tela de acompanhamento
export async function confirmGitPush(confirm) {
  const status = await api('/api/git/status');
  if (!status.ahead) return false;
  const list = (status.commits || []).map((commit) => `${commit.hash} ${commit.subject}`).join('\n');
  const dirty = status.dirty ? '\n\nHá arquivos ainda não commitados. Eles não entram neste envio.' : '';
  return confirm({title: 'Enviar ao GitHub', message: `Estes commits vão para o GitHub, no branch ${status.branch}:\n\n${list}${dirty}`, ok: 'Enviar ao GitHub'});
}

export function useStartJob() {
  const nav = useNavigate();
  const toast = useToast();
  return async (preset, params = {}) => {
    try {
      const j = await api('/api/jobs/run', {method: 'POST', body: {preset, params}});
      toast.ok(`Tarefa iniciada: ${j.title}`);
      nav(`/tarefas?job=${j.id}`);
      return j;
    } catch (e) {
      toast.err(e);
    }
  };
}

export default function Jobs({user}) {
  const [sp, setSp] = useSearchParams();
  const presets = useAsync(() => api('/api/jobs/presets'), []);
  const jobs = useAsync(() => api('/api/jobs'), []);
  const [form, setForm] = useState(null);
  const start = useStartJob();
  const confirm = useConfirm();
  const selected = sp.get('job');
  useEffect(() => {
    const t = setInterval(jobs.reload, 3000);
    return () => clearInterval(t);
  }, []); // eslint-disable-line
  const canEdit = user.role !== 'viewer';
  const launch = async (key, p) => {
    const pr = presets.data[key];
    if (key === 'git_push') {
      if (!(await confirmGitPush(confirm))) return;
    } else if (pr.danger && !(await confirm({title: pr.title, message: `${pr.desc}\n\nConfirma?`, danger: true, ok: 'Executar'}))) return;
    setForm(null);
    start(key, p);
  };
  return (
    <div className="fade-in">
      <Box title="Iniciar tarefa" kind="purple">
        {presets.loading ? <Spinner /> : (
          <div className="grid2" style={{gridTemplateColumns: 'repeat(auto-fill,minmax(300px,1fr))'}}>
            {Object.entries(presets.data).map(([k, p]) => (
              <div key={k} style={{border: '1px solid var(--line)', borderRadius: 4, padding: 12, display: 'flex', flexDirection: 'column', gap: 6}}>
                <b>{p.title} {p.danger && <Badge kind="bad">cuidado</Badge>}</b>
                <span className="muted small" style={{flex: 1}}>{p.desc}</span>
                <div><button className="btn sm" disabled={!canEdit || (p.danger && user.role !== 'admin')} onClick={() => (p.params.length ? setForm({key: k, p, values: {}}) : launch(k, {}))}>▶ Executar</button></div>
              </div>
            ))}
          </div>
        )}
      </Box>
      <Box title="Histórico" flush tools={<button className="btn ghost sm" onClick={jobs.reload}>↻</button>}>
        {!jobs.data ? <Spinner /> : jobs.data.length === 0 ? <Empty>Nenhuma tarefa ainda.</Empty> : (
          <table className="t">
            <thead><tr><th>Quando</th><th>Tarefa</th><th>Parâmetros</th><th>Status</th><th>Duração</th><th>Por</th><th /></tr></thead>
            <tbody>
              {jobs.data.map((j) => (
                <tr key={j.id} className={selected === j.id ? 'sel' : ''}>
                  <td className="small">{fmtTime(j.started)}</td>
                  <td><b>{j.title}</b></td>
                  <td className="small mono" style={{maxWidth: 300, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'}}>{JSON.stringify(j.params)}</td>
                  <td><Badge kind={ST[j.status]?.[1]}>{ST[j.status]?.[0] || j.status}</Badge></td>
                  <td className="small">{j.ended ? `${Math.round(j.ended - j.started)} s` : j.status === 'running' ? `${Math.round(Date.now() / 1000 - j.started)} s` : '—'}</td>
                  <td className="small">{j.user}</td>
                  <td><button className="btn ghost sm" onClick={() => setSp({job: j.id})}>Log</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Box>
      {selected && <LogModal id={selected} canEdit={canEdit} onClose={() => setSp({})} onChanged={jobs.reload} />}
      {form && (
        <Modal title={form.p.title} size="md" onClose={() => setForm(null)} foot={<><button className="btn ghost" onClick={() => setForm(null)}>Cancelar</button><button className="btn" disabled={form.p.params.some((x) => x.required && !form.values[x.name])} onClick={() => launch(form.key, form.values)}>▶ Executar</button></>}>
          <div className="col">
            <div className="muted small">{form.p.desc}</div>
            {form.p.params.map((x) => (
              <label className="f" key={x.name}>{x.label}{x.required && ' *'}
                {x.options ? (
                  <select value={form.values[x.name] || ''} onChange={(e) => setForm({...form, values: {...form.values, [x.name]: e.target.value}})}><option value="">—</option>{x.options.map((o) => <option key={o}>{o}</option>)}</select>
                ) : (
                  <input value={form.values[x.name] || ''} onChange={(e) => setForm({...form, values: {...form.values, [x.name]: e.target.value}})} />
                )}
              </label>
            ))}
          </div>
        </Modal>
      )}
    </div>
  );
}

function LogModal({id, onClose, canEdit, onChanged}) {
  const toast = useToast();
  const [job, setJob] = useState(null);
  const [text, setText] = useState('');
  const off = useRef(0);
  const box = useRef();
  const [follow, setFollow] = useState(true);
  useEffect(() => {
    let alive = true;
    off.current = 0;
    setText('');
    const tick = async () => {
      try {
        const r = await api(`/api/jobs/${id}?offset=${off.current}`);
        if (!alive) return;
        setJob(r.job);
        if (r.text) { off.current = r.offset; setText((t) => t + r.text); }
        if (r.job.status === 'running') timer = setTimeout(tick, 1200);
        else onChanged?.();
      } catch (e) { toast.err(e); }
    };
    let timer = setTimeout(tick, 0);
    return () => { alive = false; clearTimeout(timer); };
  }, [id]); // eslint-disable-line
  useEffect(() => { if (follow && box.current) box.current.scrollTop = box.current.scrollHeight; }, [text, follow]);
  const cancel = async () => { try { await api(`/api/jobs/${id}/cancel`, {method: 'POST'}); toast.ok('Cancelamento pedido'); } catch (e) { toast.err(e); } };
  return (
    <Modal title={job ? `${job.title} · ${job.id}` : 'Tarefa'} size="xl" onClose={onClose}
      foot={<>
        <label className="check" style={{marginRight: 'auto'}}><input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} /> acompanhar o fim</label>
        {job?.status === 'running' && canEdit && <button className="btn bad" onClick={cancel}>⏹ Cancelar tarefa</button>}
        <button className="btn ghost" onClick={onClose}>Fechar</button>
      </>}>
      {job && <div className="row small" style={{marginBottom: 8}}><Badge kind={ST[job.status]?.[1]}>{ST[job.status]?.[0]}</Badge><code>{job.cmd}</code>{job.code !== null && <span className="muted">código {job.code}</span>}</div>}
      <div className="logbox" ref={box}>{text || (job?.status === 'running' ? 'Aguardando saída…' : '(sem saída)')}</div>
    </Modal>
  );
}
