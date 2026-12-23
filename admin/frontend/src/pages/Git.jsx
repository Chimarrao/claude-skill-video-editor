import React, {useState} from 'react';
import {api} from '../api.js';
import {Badge, Box, Empty, Modal, Spinner, Tabs, fmtBytes, fmtNum, useAsync, useConfirm, useToast} from '../components/ui.jsx';
import {useStartJob} from './Jobs.jsx';

const CODE = {'??': ['novo', 'ok'], ' M': ['modificado', 'warn'], 'M ': ['staged', 'blue'], MM: ['modificado', 'warn'], ' D': ['removido', 'bad'], 'D ': ['removido', 'bad'], 'A ': ['adicionado', 'ok'], 'R ': ['renomeado', 'purple']};

export default function Git({user}) {
  const [tab, setTab] = useState('status');
  return (
    <div className="fade-in">
      <Tabs tabs={[['status', '📌 Estado e publicação'], ['log', '🕘 Histórico'], ['size', '📦 Tamanho do repositório']]} value={tab} onChange={setTab} />
      {tab === 'status' && <Status user={user} />}
      {tab === 'log' && <Log />}
      {tab === 'size' && <Size />}
    </div>
  );
}

function Status({user}) {
  const s = useAsync(() => api('/api/git/status'), []);
  const start = useStartJob();
  const [dlg, setDlg] = useState(null); // 'commit' | 'publish'
  const [msg, setMsg] = useState('');
  const [diff, setDiff] = useState(null);
  const toast = useToast();
  if (s.loading && !s.data) return <Spinner />;
  const g = s.data;
  const showDiff = async (path) => { try { setDiff({path, ...(await api('/api/git/diff?path=' + encodeURIComponent(path)))}); } catch (e) { toast.err(e); } };
  return (
    <>
      <div className="stats">
        <div className="stat blue"><div className="i">🔀</div><div className="n" style={{fontSize: 22}}>{g.branch.split('...')[0]}</div><div className="l">Branch</div></div>
        <div className={`stat ${g.clean ? 'green' : 'orange'}`}><div className="i">📝</div><div className="n">{g.files.length}</div><div className="l">{g.clean ? 'Tudo commitado' : 'Arquivos alterados'}</div></div>
        <div className={`stat ${g.ahead ? 'red' : 'teal'}`}><div className="i">⬆️</div><div className="n">{g.ahead}</div><div className="l">Commits a enviar (push)</div></div>
        <div className="stat purple"><div className="i">⬇️</div><div className="n">{g.behind}</div><div className="l">Commits no remoto a baixar</div></div>
      </div>
      <Box title="Publicar" kind={g.clean && !g.ahead ? 'ok' : 'warn'}
        tools={<button className="btn ghost sm" onClick={s.reload}>↻</button>}>
        <div className="kv" style={{marginBottom: 12}}><div>Remoto</div><div className="mono small">{g.remote}</div><div>Último commit</div><div>{g.last ? <><code>{g.last.hash}</code> {g.last.subject} <span className="muted">· {g.last.author} · {g.last.date}</span></> : '—'}</div></div>
        <div className="row">
          <button className="btn" disabled={g.clean || user.role !== 'admin'} onClick={() => { setMsg(''); setDlg('commit'); }}>✔ Commit (local)</button>
          <button className="btn ok" disabled={user.role !== 'admin'} onClick={() => { setMsg(''); setDlg('publish'); }}>🚀 Publicar (commit + push)</button>
          {user.role !== 'admin' && <span className="muted small">Somente admin.</span>}
        </div>
        <div className="muted small" style={{marginTop: 8}}>Publicar roda <code>scripts/publish.sh</code>: regenera o banco público (só logos livres), commita tudo e envia ao GitHub. Acompanhe em Tarefas.</div>
      </Box>
      <Box title={`Arquivos alterados (${g.files.length})`} flush>
        {g.files.length === 0 ? <Empty>Árvore limpa. ✅</Empty> : (
          <table className="t"><tbody>{g.files.map((f) => <tr key={f.path}><td style={{width: 120}}><Badge kind={CODE[f.code]?.[1] || 'gray'}>{CODE[f.code]?.[0] || f.code}</Badge></td><td className="mono small">{f.path}</td><td style={{width: 80}}>{f.code !== '??' && <button className="btn ghost sm" onClick={() => showDiff(f.path)}>diff</button>}</td></tr>)}</tbody></table>
        )}
      </Box>
      {dlg && (
        <Modal title={dlg === 'publish' ? '🚀 Publicar no GitHub' : 'Commit local'} size="md" onClose={() => setDlg(null)} foot={<><button className="btn ghost" onClick={() => setDlg(null)}>Cancelar</button><button className={`btn ${dlg === 'publish' ? 'ok' : ''}`} disabled={!msg.trim()} onClick={() => { start(dlg === 'publish' ? 'publish' : 'git_commit', {message: msg.trim()}); setDlg(null); }}>{dlg === 'publish' ? 'Publicar agora' : 'Commitar'}</button></>}>
          <div className="col">
            {dlg === 'publish' && <div style={{background: 'rgba(243,156,18,.15)', padding: 10, borderRadius: 4}}>⚠️ Isto ENVIA o código para o repositório remoto público. Confira que nada pessoal (nomes de vídeos/canal) está nos arquivos alterados.</div>}
            <label className="f">Mensagem do commit (neutra, sem nome de canal/vídeo)<input value={msg} onChange={(e) => setMsg(e.target.value)} autoFocus placeholder="ex.: Ajustes nas regras de B-roll" onKeyDown={(e) => e.key === 'Enter' && msg.trim() && (start(dlg === 'publish' ? 'publish' : 'git_commit', {message: msg.trim()}), setDlg(null))} /></label>
          </div>
        </Modal>
      )}
      {diff && <Modal title={`diff · ${diff.path}`} size="xl" onClose={() => setDiff(null)}><div className="logbox" style={{maxHeight: '65vh'}}>{diff.text.split('\n').map((l, i) => <div key={i} className={l.startsWith('+') && !l.startsWith('+++') ? 'diff-add' : l.startsWith('-') && !l.startsWith('---') ? 'diff-del' : ''} style={{color: l.startsWith('@@') ? '#7fd1e8' : undefined}}>{l || ' '}</div>)}</div></Modal>}
    </>
  );
}

function Log() {
  const d = useAsync(() => api('/api/git/log?n=120'), []);
  const [c, setC] = useState(null);
  if (d.loading) return <Spinner />;
  const open = async (h) => setC(await api('/api/git/commit/' + h));
  return (
    <Box title={`Últimos commits (${d.data.length})`} flush>
      <table className="t"><thead><tr><th>Hash</th><th>Mensagem</th><th>Autor</th><th>Data</th><th>Mudanças</th></tr></thead>
        <tbody>{d.data.map((r) => <tr key={r.hash} style={{cursor: 'pointer'}} onClick={() => open(r.hash)}><td className="mono">{r.hash}</td><td>{r.subject}</td><td className="small">{r.author}</td><td className="small">{r.date}</td><td className="small muted">{r.stat}</td></tr>)}</tbody></table>
      {c && <Modal title="Commit" size="xl" onClose={() => setC(null)}><div className="logbox">{c.stat}</div></Modal>}
    </Box>
  );
}

function Size() {
  const d = useAsync(() => api('/api/git/size'), []);
  if (d.loading) return <Spinner />;
  const s = d.data;
  const max = s.biggest[0]?.bytes || 1;
  return (
    <div className="grid2">
      <Box title="Repositório" kind={s.git_bytes > 500 * 1024 ** 2 ? 'warn' : 'ok'}>
        <div className="kv"><div>Pasta .git</div><div><b>{fmtBytes(s.git_bytes)}</b></div><div>Arquivos versionados</div><div>{fmtNum(s.tracked)} · {fmtBytes(s.tracked_bytes)}</div><div>Limite por arquivo</div><div>100 MB (GitHub)</div></div>
        <div className="muted small" style={{marginTop: 10}}>O GitHub bloqueia arquivos acima de 100 MB e recomenda repositórios abaixo de ~1 GB. Imagens grandes ficam fora (images/private/originals/ e images/private/bank/ são ignoradas).</div>
      </Box>
      <Box title="Maiores arquivos versionados" kind="plain">
        <div className="col" style={{gap: 6}}>{s.biggest.map((f) => <div key={f.path}><div className="row small" style={{justifyContent: 'space-between'}}><span className="mono" style={{wordBreak: 'break-all'}}>{f.path}</span><span className="muted">{fmtBytes(f.bytes)}</span></div><div className="bar"><i style={{width: `${(100 * f.bytes) / max}%`, background: f.bytes > 50 * 1024 ** 2 ? '#dd4b39' : '#3c8dbc'}} /></div></div>)}</div>
      </Box>
    </div>
  );
}
