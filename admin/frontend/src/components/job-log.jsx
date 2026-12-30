import React, {createContext, useCallback, useContext, useEffect, useRef, useState} from 'react';
import {api} from '../api.js';
import {Badge, Modal, useToast} from './ui.jsx';

export const JOB_STATUS = {running: ['rodando', 'blue'], done: ['concluída', 'ok'], error: ['erro', 'bad'], cancelled: ['cancelada', 'gray'], interrupted: ['interrompida', 'warn']};

// ---------- a tarefa aberta, em cima de qualquer página ----------
const JobCtx = createContext(null);
export const useOpenJob = () => useContext(JobCtx);

// Fica no alto do painel: a tarefa continua à vista mesmo trocando de página
export function JobProvider({canEdit, children}) {
  const [current, setCurrent] = useState(null);
  const open = useCallback((id, onDone) => setCurrent({id, onDone}), []);
  return (
    <JobCtx.Provider value={open}>
      {children}
      {current && <JobLog key={current.id} id={current.id} canEdit={canEdit} onDone={current.onDone} onClose={() => setCurrent(null)} />}
    </JobCtx.Provider>
  );
}

// Inicia uma tarefa e mostra o andamento na mesma página; onDone roda quando ela termina
export function useStartJob(onDone) {
  const open = useOpenJob();
  const toast = useToast();
  return async (preset, params = {}) => {
    try {
      const job = await api('/api/jobs/run', {method: 'POST', body: {preset, params}});
      open(job.id, onDone);
      return job;
    } catch (e) {
      toast.err(e);
    }
  };
}

// Janela com o log ao vivo; fechada no meio da tarefa, vira um botão no canto da tela
function JobLog({id, onClose, canEdit, onDone}) {
  const toast = useToast();
  const [job, setJob] = useState(null);
  const [text, setText] = useState('');
  const off = useRef(0);
  const box = useRef();
  const [follow, setFollow] = useState(true);
  const [small, setSmall] = useState(false);
  const isSmall = useRef(false);
  isSmall.current = small;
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
        else {
          onDone?.();
          if (isSmall.current) {
            toast(`${r.job.title}: ${JOB_STATUS[r.job.status]?.[0] || r.job.status}`, JOB_STATUS[r.job.status]?.[1]);
            // Deu certo: some sozinho. Com erro, abre de novo para ler o log
            if (r.job.status === 'done') onClose(); else setSmall(false);
          }
        }
      } catch (e) { toast.err(e); }
    };
    let timer = setTimeout(tick, 0);
    return () => { alive = false; clearTimeout(timer); };
  }, [id]); // eslint-disable-line
  useEffect(() => { if (follow && box.current) box.current.scrollTop = box.current.scrollHeight; }, [text, follow, small]);
  const cancel = async () => { try { await api(`/api/jobs/${id}/cancel`, {method: 'POST'}); toast.ok('Cancelamento pedido'); } catch (e) { toast.err(e); } };
  const close = () => (job?.status === 'running' ? setSmall(true) : onClose());
  if (small) return <button className="job-pill fade-in" onClick={() => setSmall(false)}><span className="spin" /> {job?.title} <b>ver</b></button>;
  return (
    <Modal title={job ? `${job.title} · ${job.id}` : 'Tarefa'} size="xl" onClose={close}
      foot={<>
        <label className="check" style={{marginRight: 'auto'}}><input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} /> acompanhar o fim</label>
        {job?.status === 'running' && canEdit && <button className="btn bad" onClick={cancel}>⏹ Cancelar tarefa</button>}
        <button className="btn ghost" onClick={close}>{job?.status === 'running' ? 'Minimizar' : 'Fechar'}</button>
      </>}>
      {job && <div className="row small" style={{marginBottom: 8}}><Badge kind={JOB_STATUS[job.status]?.[1]}>{JOB_STATUS[job.status]?.[0]}</Badge><code>{job.cmd}</code>{job.code !== null && <span className="muted">código {job.code}</span>}</div>}
      <div className="logbox" ref={box}>{text || (job?.status === 'running' ? 'Aguardando saída…' : '(sem saída)')}</div>
    </Modal>
  );
}
