import React, {useState} from 'react';
import {api, authUrl} from '../api.js';
import {Badge, Box, Empty, Modal, Spinner, Tabs, fmtBytes, fmtNum, useAsync, useConfirm, useToast} from '../components/ui.jsx';
import {useStartJob} from './Jobs.jsx';

export default function Database({user}) {
  const [tab, setTab] = useState('over');
  return (
    <div className="fade-in">
      <Tabs tabs={[['over', '📊 Visão geral'], ['tr', '📝 Transcrições'], ['vid', '🎞️ Vídeos referenciados'], ['var', '🧱 Variações de lista'], ['sql', '🔎 Console SQL']]} value={tab} onChange={setTab} />
      {tab === 'over' && <Overview user={user} />}
      {tab === 'tr' && <Transcripts user={user} />}
      {tab === 'vid' && <Videos />}
      {tab === 'var' && <Variations />}
      {tab === 'sql' && <SqlConsole />}
    </div>
  );
}

function Overview({user}) {
  const d = useAsync(() => api('/api/db/overview'), []);
  const start = useStartJob();
  const confirm = useConfirm();
  const canEdit = user.role !== 'viewer';
  if (d.loading && !d.data) return <Spinner />;
  const o = d.data;
  const c = o.consistencia;
  return (
    <>
      <div className="grid2">
        {['privado', 'publico'].map((k) => o[k] && (
          <Box key={k} title={`${o[k].file} (${k === 'privado' ? 'privado · fora do git' : 'público · vai ao GitHub'})`} kind={k === 'privado' ? 'purple' : 'ok'}>
            <div className="kv"><div>Tamanho</div><div><b>{fmtBytes(o[k].bytes)}</b></div>{Object.entries(o[k].tables).map(([t, n]) => <React.Fragment key={t}><div>{t}</div><div>{fmtNum(n)} linhas</div></React.Fragment>)}</div>
          </Box>
        ))}
        <Box title="Consistência catálogo × banco × disco" kind={c && (c.fora_do_banco || c.arquivos_ausentes) ? 'warn' : 'ok'}>
          {c && <div className="kv">
            <div>No catálogo</div><div>{fmtNum(c.catalogo)}</div>
            <div>No banco privado</div><div>{fmtNum(c.no_banco)}</div>
            <div>Catálogo fora do banco</div><div>{c.fora_do_banco ? <Badge kind="warn">{c.fora_do_banco} → Sincronizar</Badge> : <Badge kind="ok">0</Badge>}</div>
            <div>Banco sem catálogo</div><div>{c.banco_sem_catalogo} <span className="muted small">(imagens de projetos)</span></div>
            <div>Arquivos ausentes</div><div>{c.arquivos_ausentes ? <Badge kind="bad">{c.arquivos_ausentes}</Badge> : <Badge kind="ok">0</Badge>}</div>
          </div>}
          <hr style={{border: 0, borderTop: '1px solid var(--line)', margin: '12px 0'}} />
          <div className="kv small"><div>images/private/originals/</div><div>{fmtNum(o.pastas.library)} arquivos</div><div>images/private/bank/</div><div>{fmtNum(o.pastas.images)} arquivos</div><div>images/public/</div><div>{fmtNum(o.pastas.public_images)} arquivos</div></div>
        </Box>
      </div>
      {canEdit && (
        <Box title="Manutenção" kind="plain">
          <div className="row">
            <button className="btn" onClick={() => start('sync_library')}>🔄 Sincronizar library → banco</button>
            <button className="btn ok" onClick={() => start('build_public')}>🌐 Gerar banco público</button>
            <button className="btn purple" onClick={() => start('backup_sync')}>☁️ Sincronizar com o Backblaze</button>
            <button className="btn ghost" onClick={() => start('backup_check')}>🔍 Conferir o backup</button>
            <button className="btn ghost" onClick={() => start('curate')}>🧹 Curadoria automática</button>
            {user.role === 'admin' && <button className="btn ghost" onClick={async () => { if (await confirm({title: 'Externalizar banco', message: 'Converte imagens em base64 para arquivos e compacta o banco. Só faz sentido em banco antigo. Continuar?', danger: true})) start('externalize'); }}>📤 Externalizar (banco antigo)</button>}
          </div>
          <div className="muted small" style={{marginTop: 8}}>Todas rodam como tarefas com log ao vivo (menu Tarefas).</div>
        </Box>
      )}
    </>
  );
}

function Transcripts({user}) {
  const d = useAsync(() => api('/api/db/transcripts'), []);
  const toast = useToast();
  const confirm = useConfirm();
  const [view, setView] = useState(null);
  const open = async (t) => { try { setView({t, ...(await api(`/api/db/transcripts/${t.sha1}?aligned=${t.aligned}`))}); } catch (e) { toast.err(e); } };
  const del = async (t) => {
    if (!(await confirm({title: 'Excluir transcrição', message: `Excluir a transcrição de ${t.file}? (será refeita se o áudio voltar)`, danger: true, ok: 'Excluir'}))) return;
    try { await api(`/api/db/transcripts/${t.sha1}`, {method: 'DELETE'}); toast.ok('Excluída'); d.reload(); } catch (e) { toast.err(e); }
  };
  if (d.loading) return <Spinner />;
  return (
    <Box title={`Transcrições salvas (${d.data.length})`} flush>
      {d.data.length === 0 ? <Empty>Nenhuma transcrição.</Empty> : (
        <table className="t">
          <thead><tr><th>Áudio</th><th>Modelo</th><th>Alinhada</th><th className="num">Duração</th><th className="num">Tamanho</th><th>Criada</th><th>Nota</th><th /></tr></thead>
          <tbody>{d.data.map((t) => (
            <tr key={t.sha1 + t.aligned + t.model}>
              <td><b>{t.file}</b><div className="mono small muted">{t.sha1.slice(0, 12)}</div></td><td>{t.model}</td><td>{t.aligned ? <Badge kind="ok">sim</Badge> : <Badge kind="gray">não</Badge>}</td>
              <td className="num">{t.duration ? `${Math.floor(t.duration / 60)}:${String(Math.round(t.duration % 60)).padStart(2, '0')}` : '—'}</td><td className="num">{fmtBytes(t.json_bytes)}</td><td className="small">{t.created}</td><td className="small muted">{t.note}</td>
              <td className="row" style={{flexWrap: 'nowrap'}}><button className="btn ghost sm" onClick={() => open(t)}>Ver texto</button>{user.role === 'admin' && <button className="btn ghost sm" onClick={() => del(t)}>🗑</button>}</td>
            </tr>))}</tbody>
        </table>
      )}
      {view && <Modal title={`Transcrição · ${view.t.file}`} size="xl" onClose={() => setView(null)}><div className="muted small" style={{marginBottom: 8}}>{view.segments} segmentos</div><div className="logbox" style={{background: 'var(--card)', color: 'var(--text)', border: '1px solid var(--line)'}}>{view.text}</div></Modal>}
    </Box>
  );
}

function Videos() {
  const d = useAsync(() => api('/api/db/videos'), []);
  if (d.loading) return <Spinner />;
  return (
    <Box title="Vídeos referenciados (só metadados, nunca o arquivo)" flush>
      {d.data.length === 0 ? <Empty>Nenhum vídeo registrado.</Empty> : (
        <table className="t"><thead><tr>{Object.keys(d.data[0]).map((k) => <th key={k}>{k}</th>)}</tr></thead><tbody>{d.data.map((r, i) => <tr key={i}>{Object.values(r).map((v, j) => <td key={j} className="small">{String(v ?? '')}</td>)}</tr>)}</tbody></table>
      )}
    </Box>
  );
}

function Variations() {
  const d = useAsync(() => api('/api/db/variations'), []);
  if (d.loading) return <Spinner />;
  return (
    <Box title={`Variações de lista prontas (${d.data.length})`}>
      {d.data.length === 0 ? <Empty>Nenhuma variação.</Empty> : (
        <div className="igrid" style={{padding: 0, gridTemplateColumns: 'repeat(auto-fill,minmax(230px,1fr))'}}>
          {d.data.map((v) => (
            <div key={v.id} className="icard" style={{cursor: 'default'}}>
              <div className="pic" style={{height: 140}}>{v.thumb_file ? <img src={authUrl(`/api/db/variations/${v.id}/thumb`)} alt={v.id} /> : <span className="muted">sem miniatura</span>}</div>
              <div className="meta"><div className="nm">{v.id} · {v.name} {v.chosen ? '★' : ''}</div><div className="muted">{v.usage}</div><div className="muted">{v.description}</div></div>
            </div>
          ))}
        </div>
      )}
    </Box>
  );
}

function SqlConsole() {
  const toast = useToast();
  const [sql, setSql] = useState("SELECT category, COUNT(*) AS n, ROUND(SUM(bytes)/1e6,1) AS mb FROM assets GROUP BY category ORDER BY n DESC");
  const [db, setDb] = useState('privado');
  const [r, setR] = useState(null);
  const [busy, setBusy] = useState(false);
  const run = async () => { setBusy(true); try { setR(await api('/api/db/query', {method: 'POST', body: {sql, db}})); } catch (e) { toast.err(e); setR(null); } setBusy(false); };
  return (
    <Box title="Console SQL (somente leitura)" kind="purple" tools={<select value={db} onChange={(e) => setDb(e.target.value)}><option value="privado">assets.db (privado)</option><option value="publico">assets.publico.db</option></select>}>
      <textarea className="code" style={{width: '100%', minHeight: 100}} value={sql} onChange={(e) => setSql(e.target.value)} onKeyDown={(e) => (e.metaKey || e.ctrlKey) && e.key === 'Enter' && run()} />
      <div className="row" style={{margin: '8px 0'}}><button className="btn" onClick={run} disabled={busy}>▶ Executar (⌘/Ctrl+Enter)</button><span className="muted small">Só SELECT/PRAGMA/WITH · conexão aberta em modo leitura · máx. 500 linhas</span></div>
      {r && (
        <div style={{overflow: 'auto', maxHeight: '50vh'}}>
          <table className="t"><thead><tr>{r.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead><tbody>{r.rows.map((row, i) => <tr key={i}>{row.map((v, j) => <td key={j} className="small mono">{v === null ? <span className="muted">NULL</span> : String(v)}</td>)}</tr>)}</tbody></table>
          {r.truncated && <div className="muted small">Resultado truncado em 500 linhas.</div>}
        </div>
      )}
    </Box>
  );
}
