import React from 'react';
import {Link} from 'react-router-dom';
import {api} from '../api.js';
import {Bars, Box, Spinner, fmtBytes, fmtNum, useAsync} from '../components/ui.jsx';

export default function Dashboard() {
  const {data, loading, error, reload} = useAsync(() => api('/api/dashboard'), []);
  const git = useAsync(() => api('/api/git/status'), []);
  if (loading && !data) return <Spinner />;
  if (error) return <div className="empty">Erro: {error.message}</div>;
  const d = data;
  const kindsLabel = {logo: 'Logos', tela: 'Telas', foto: 'Fotos', obj: 'Objetos'};
  const kinds = Object.entries(d.images.kinds).map(([k, v]) => [kindsLabel[k] || k, v]).sort((a, b) => b[1] - a[1]);
  const quals = Object.entries(d.images.qualities).map(([k, v]) => [k === 'ok' ? 'Boas (ok)' : k === 'low' ? 'Descartadas (low)' : 'Para conferir (check)', v]);
  const st = d.storage;
  const maxStore = Math.max(st.library_bytes, st.images_dir_bytes, 1);
  return (
    <div className="fade-in">
      <div className="stats">
        <div className="stat blue"><div className="i">🖼️</div><div className="n">{fmtNum(d.images.total)}</div><div className="l">Imagens no catálogo</div></div>
        <div className="stat green"><div className="i">🌐</div><div className="n">{fmtNum(d.images.public)}</div><div className="l">Elegíveis ao GitHub (logos livres)</div></div>
        <div className="stat orange"><div className="i">🏷️</div><div className="n">{fmtNum(d.images.subjects)}</div><div className="l">Assuntos com imagens</div></div>
        <div className="stat purple"><div className="i">🧩</div><div className="n">{d.skills}</div><div className="l">Skills · {d.tests} testes</div></div>
        <div className="stat teal"><div className="i">⚙️</div><div className="n">{d.jobs.running}</div><div className="l">Tarefas rodando ({d.jobs.total} no histórico)</div></div>
        <div className="stat red"><div className="i">©️</div><div className="n">{fmtNum(d.images.nonfree)}</div><div className="l">Uso justo (nonfree)</div></div>
      </div>

      <div className="grid2">
        <Box title="Imagens por tipo" kind="plain"><Bars data={kinds} /></Box>
        <Box title="Qualidade das imagens" kind="plain"><Bars data={quals} colors={{'Boas (ok)': '#00a65a', 'Descartadas (low)': '#dd4b39', 'Para conferir (check)': '#f39c12'}} /></Box>
        <Box title="Armazenamento" kind="plain" tools={<button className="btn ghost sm" onClick={reload}>↻</button>}>
          <div className="col">
            {[['images/private/originals/ (arquivos originais)', st.library_bytes], ['images/private/bank (banco privado)', st.images_dir_bytes], ['public_images (GitHub)', st.public_images_bytes], ['assets.db', st.db_bytes], ['assets.publico.db', st.public_db_bytes]].map(([l, v]) => (
              <div key={l}>
                <div className="row small" style={{justifyContent: 'space-between'}}><span>{l}</span><span className="muted">{fmtBytes(v)}</span></div>
                <div className="bar"><i style={{width: `${Math.max(1, (100 * v) / maxStore)}%`, background: '#3c8dbc'}} /></div>
              </div>
            ))}
            <div className="muted small">{fmtNum(st.library_files)} arquivos na images/private/originals/</div>
          </div>
        </Box>
        <Box title="Git" kind={git.data?.clean ? 'ok' : 'warn'} tools={<Link to="/git">abrir →</Link>}>
          {git.data ? (
            <div className="kv">
              <div>Branch</div><div>{git.data.branch}</div>
              <div>Estado</div><div>{git.data.clean ? '✅ tudo commitado' : `⚠️ ${git.data.files.length} arquivo(s) alterado(s)`}</div>
              <div>Último commit</div><div>{git.data.last ? `${git.data.last.hash} · ${git.data.last.subject}` : '—'}</div>
              <div>Remoto</div><div className="small">{git.data.remote}</div>
            </div>
          ) : (
            <Spinner />
          )}
        </Box>
      </div>

      <div className="grid2">
        <Box title="Atalhos" kind="plain">
          <div className="row">
            <Link className="btn" to="/imagens">🖼️ Imagens</Link>
            <Link className="btn purple" to="/skills">🧩 Skills</Link>
            <Link className="btn ok" to="/projetos">🎬 Projetos</Link>
            <Link className="btn warn" to="/tarefas">⚙️ Tarefas</Link>
            <Link className="btn ghost" to="/banco">🗄️ Banco</Link>
          </div>
        </Box>
        <Box title="Atividade recente" kind="plain" flush>
          <table className="t"><tbody>
            {d.recent_audit.length === 0 && <tr><td className="muted">Sem atividade ainda.</td></tr>}
            {d.recent_audit.map((r, i) => (
              <tr key={i}><td className="mono small">{r.ts}</td><td>{r.user}</td><td><b>{r.action}</b></td><td className="muted small">{r.target}</td></tr>
            ))}
          </tbody></table>
        </Box>
      </div>
    </div>
  );
}
