import React, {useState} from 'react';
import {api, qs} from '../api.js';
import {Badge, Box, Empty, Modal, Spinner, Tabs, fmtDur, fmtNum, useAsync, useToast} from '../components/ui.jsx';

const KCOLOR = {broll: '#3c8dbc', section: '#00a65a', shortlist: '#f39c12', graph: '#605ca8', item: '#605ca8', empty: '#c8d0d8', impact: '#dd4b39'};

export default function Projects({user}) {
  const d = useAsync(() => api('/api/projects'), []);
  const [open, setOpen] = useState(null);
  const toast = useToast();
  const openFinder = async (p, which) => { try { await api('/api/projects/open', {method: 'POST', body: {path: p.path, which}}); } catch (e) { toast.err(e); } };
  if (d.loading) return <Spinner />;
  return (
    <div className="fade-in">
      <Box title={`Projetos de vídeo (${d.data.length})`} flush tools={<button className="btn ghost sm" onClick={d.reload}>↻ Reescanear</button>}>
        {d.data.length === 0 ? <Empty>Nenhum projeto com animacao/plan_data.py nas pastas configuradas (Configurações → projects_roots).</Empty> : (
          <table className="t">
            <thead><tr><th>Projeto</th><th>Tipo</th><th className="num">Duração</th><th className="num">Cenas</th><th className="num">B-roll</th><th>Gates</th><th>Render</th><th>CapCut</th><th>Alterado</th><th /></tr></thead>
            <tbody>
              {d.data.map((p) => (
                <tr key={p.path}>
                  <td><b>{p.name}</b><div className="muted small mono" style={{maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis'}}>{p.path}</div></td>
                  <td><Badge kind="purple">{p.kind}</Badge></td>
                  <td className="num">{fmtDur(p.duration)}</td><td className="num">{p.scenes ?? '—'}</td><td className="num">{p.broll_pct != null ? `${p.broll_pct}%` : '—'}</td>
                  <td>{p.gates && Object.entries(p.gates).map(([k, g]) => <div key={k} className="small">{g.ok ? '✅' : g.red ? '❌' : '•'} {k.replace('.log', '')}</div>)}{!p.gates || !Object.keys(p.gates).length ? <span className="muted small">—</span> : null}</td>
                  <td className="small">{p.render_mb ? <>{fmtNum(p.render_mb)} MB<div className="muted">{p.render_when}</div></> : '—'}</td>
                  <td className="small">{p.capcut || '—'}</td><td className="small">{p.modified}</td>
                  <td className="row" style={{flexWrap: 'nowrap'}}><button className="btn ghost sm" onClick={() => setOpen(p)}>Detalhes</button>{user.role !== 'viewer' && <button className="btn ghost sm" title="Abrir no Finder" onClick={() => openFinder(p, 'project')}>📂</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Box>
      {open && <Detail p={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

function Detail({p, onClose}) {
  const d = useAsync(() => api('/api/projects/detail?' + qs({path: p.path})), [p.path]);
  const [tab, setTab] = useState('plan');
  const [code, setCode] = useState(null);
  const toast = useToast();
  const loadFile = async (f) => { try { setCode({f, ...(await api('/api/projects/file?' + qs({path: p.path, file: f})))}); } catch (e) { toast.err(e); } };
  const total = d.data?.summary.duration || 1;
  return (
    <Modal title={`🎬 ${p.name}`} size="xl" onClose={onClose}>
      {d.loading ? <Spinner /> : (
        <>
          <div className="timeline" title="Janelas do plano: azul = B-roll, verde = animação, cinza = vazio">
            {d.data.windows.map((w) => <i key={w.id} title={`${w.id} · ${w.start.toFixed(1)}–${w.end.toFixed(1)} s · ${w.kind}`} style={{width: `${(100 * (w.end - w.start)) / total}%`, background: KCOLOR[w.kind] || '#8795a1', borderRight: '1px solid rgba(255,255,255,.5)'}} />)}
          </div>
          <div className="row small muted" style={{margin: '6px 0 12px'}}>{Object.entries({B: ['b-roll', '#3c8dbc'], A: ['animação', '#00a65a'], L: ['lista', '#f39c12'], V: ['vazio', '#c8d0d8']}).map(([k, [l, c]]) => <span key={k}><i style={{display: 'inline-block', width: 10, height: 10, background: c, marginRight: 4}} />{l}</span>)}</div>
          <Tabs tabs={[['plan', 'PLAN.md'], ['logs', 'Logs'], ['win', `Janelas (${d.data.windows.length})`], ['src', 'Arquivos']]} value={tab} onChange={setTab} />
          {tab === 'plan' && <div className="logbox" style={{background: 'var(--card)', color: 'var(--text)', border: '1px solid var(--line)'}}>{d.data.plan_md || 'Sem PLAN.md'}</div>}
          {tab === 'logs' && Object.entries(d.data.logs).map(([k, v]) => <div key={k}><h4>{k}</h4><div className="logbox" style={{marginBottom: 12}}>{v}</div></div>)}
          {tab === 'win' && <table className="t"><thead><tr><th>Id</th><th>Tipo</th><th className="num">Início</th><th className="num">Fim</th><th className="num">Duração</th></tr></thead><tbody>{d.data.windows.map((w) => <tr key={w.id}><td className="mono">{w.id}</td><td><span style={{display: 'inline-block', width: 10, height: 10, background: KCOLOR[w.kind] || '#8795a1', marginRight: 6}} />{w.kind}</td><td className="num">{fmtDur(w.start)}</td><td className="num">{fmtDur(w.end)}</td><td className="num">{(w.end - w.start).toFixed(1)} s</td></tr>)}</tbody></table>}
          {tab === 'src' && (
            <div>
              <div className="row">{['plan_data.py', 'broll_spec.py', 'capcut_spec.json', 'transcription.txt'].map((f) => <button key={f} className="btn ghost sm" onClick={() => loadFile(f)}>{f}</button>)}</div>
              {code && <><h4 style={{margin: '10px 0 4px'}}>{code.f}</h4><div className="logbox" style={{maxHeight: '55vh'}}>{code.content}</div></>}
            </div>
          )}
        </>
      )}
    </Modal>
  );
}
