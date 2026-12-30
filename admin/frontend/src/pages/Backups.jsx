import React from 'react';
import {Link} from 'react-router-dom';
import {api} from '../api.js';
import {Badge, Box, Empty, Spinner, fmtBytes, fmtNum, fmtTime, useAsync, useConfirm} from '../components/ui.jsx';
import {UploadProgress} from '../components/upload-progress.jsx';
import {useStartJob} from '../components/job-log.jsx';
import {confirmGitPush} from './Jobs.jsx';

function GitBox({user}) {
  const confirm = useConfirm();
  const git = useAsync(() => api('/api/git/status'), []);
  const start = useStartJob(git.reload);
  if (!git.data) return null;
  const data = git.data;
  const push = async () => {
    if (await confirmGitPush(confirm)) start('git_push');
  };
  return (
    <Box title="Código da skill · GitHub" kind={data.ahead ? 'warn' : 'ok'} tools={<button className="btn ghost sm" onClick={git.reload}>↻</button>}>
      {!data.repo ? <Empty>Esta pasta não é um repositório git.</Empty> : <>
        <div className="kv">
          <div>Branch</div><div className="mono">{data.branch || '—'}</div>
          <div>Último commit</div><div className="mono small">{data.last ? `${data.last.hash} ${data.last.subject}` : '—'}</div>
          <div>Falta enviar</div><div>{data.ahead ? <Badge kind="warn">{data.ahead} commit(s)</Badge> : <Badge kind="ok">nada</Badge>}</div>
        </div>
        {data.commits?.length > 0 && <div className="logbox" style={{maxHeight: 160, marginTop: 10}}>{data.commits.map((commit) => `${commit.hash} ${commit.subject}`).join('\n')}</div>}
        {data.dirty && <div className="banner" style={{marginTop: 10}}>Há arquivos ainda não commitados. O envio não os inclui; o commit continua no terminal.</div>}
        {user.role === 'admin' && <div className="row" style={{marginTop: 14}}><button className="btn" disabled={!data.ahead} onClick={push}>Enviar ao GitHub (git push)</button></div>}
      </>}
    </Box>
  );
}

export default function Backups({user}) {
  const canEdit = user.role !== 'viewer';
  const {data, error, reload} = useAsync(() => api('/api/backups'), []);
  const start = useStartJob(reload);
  if (error) return <Empty>{error.message}</Empty>;
  if (!data) return <Spinner />;
  const {backblaze, telegram} = data;
  const last = backblaze.last;
  const {totals} = telegram;
  const safe = totals.both.bytes + totals.cloud.bytes;
  const refresh = <button className="btn ghost sm" onClick={reload} aria-label="Atualizar">↻</button>;
  return (
    <div className="fade-in">
      <div className="grid2">
        <Box title="🖼️ Imagens · Backblaze" kind={!last || last.failures.length || last.left_out ? 'warn' : 'ok'} tools={refresh}>
          {!backblaze.configured && <div className="banner">Faltam as chaves do Backblaze no arquivo .env.</div>}
          {last ? <>
            <div className="row small" style={{justifyContent: 'space-between', marginBottom: 4}}><b>{fmtBytes(last.total)} em uso</b><span className="muted">limite {fmtBytes(last.limit)}</span></div>
            <div className="bar" style={{marginBottom: 14}}><i style={{width: `${Math.min(100, (100 * last.total) / last.limit)}%`, background: last.total > last.limit * 0.9 ? 'var(--bad)' : 'var(--ok)'}} /></div>
            <div className="kv">
              <div>Última conferência</div><div>{fmtTime(last.when)}</div>
              <div>Falta enviar</div><div>{last.pending ? <Badge kind="warn">{fmtNum(last.pending)} arquivo(s)</Badge> : <Badge kind="ok">nada</Badge>}</div>
              {last.to_delete > 0 && <><div>A apagar de lá</div><div>{fmtNum(last.to_delete)} arquivo(s)</div></>}
              {last.left_out > 0 && <><div>Sem espaço</div><div><Badge kind="bad">{fmtNum(last.left_out)} arquivo(s)</Badge></div></>}
              {last.failures.length > 0 && <><div>Falhas</div><div className="small">{last.failures.map((f) => <div key={f}>{f}</div>)}</div></>}
            </div>
          </> : <Empty>Ainda não há resultado: clique em Conferir.</Empty>}
          <div className="kv" style={{marginTop: 6}}><div>Todo dia às 13h10</div><div>{backblaze.scheduled === null ? '—' : backblaze.scheduled ? <Badge kind="ok">ligado</Badge> : <Badge kind="gray">desligado</Badge>}</div></div>
          {canEdit && <div className="row" style={{marginTop: 14}}>
            <button className="btn" onClick={() => start('backup_sync')}>☁️ Sincronizar agora</button>
            <button className="btn ghost" onClick={() => start('backup_check')}>🔍 Conferir</button>
            {backblaze.scheduled !== null && <button className="btn ghost" onClick={() => start(backblaze.scheduled ? 'backup_unschedule' : 'backup_schedule')}>{backblaze.scheduled ? 'Desligar o diário' : '⏰ Ligar o diário'}</button>}
          </div>}
        </Box>

        <Box title="🎞️ Vídeos de stock · Telegram" kind={totals.local.count || totals.lost.count ? 'warn' : 'ok'} tools={refresh}>
          {!telegram.configured && <div className="banner">Falta a chave do Telegram Drive no arquivo .env.</div>}
          <div className="row small" style={{marginBottom: 14}}><b>{fmtBytes(safe)} guardados</b><span className="muted">na pasta {telegram.folder}</span></div>
          <div className="kv">
            <div>Só no Mac</div><div>{totals.local.count ? <Badge kind="warn">{fmtNum(totals.local.count)} sem backup · {fmtBytes(totals.local.bytes)}</Badge> : <Badge kind="ok">nenhum</Badge>}</div>
            <div>No Mac e no Telegram</div><div>{fmtNum(totals.both.count)} · {fmtBytes(totals.both.bytes)}</div>
            <div>Só no Telegram</div><div>{fmtNum(totals.cloud.count)} · {fmtBytes(totals.cloud.bytes)}</div>
            {totals.lost.count > 0 && <><div>Sumiram</div><div><Badge kind="bad">{fmtNum(totals.lost.count)}</Badge></div></>}
          </div>
          {canEdit && <div className="row" style={{marginTop: 14}}>
            <button className="btn" disabled={!totals.local.count} onClick={() => start('videos_upload')}>☁️ Enviar os que faltam</button>
            <button className="btn ghost" onClick={() => start('videos_check')}>🔍 Conferir</button>
            <button className="btn ghost" onClick={() => start('drive_test')}>🔌 Testar conexão</button>
            <Link className="btn ghost" to="/videos">Escolher vídeos →</Link>
          </div>}
          <UploadProgress />
          <div className="muted small" style={{marginTop: 10}}>O aplicativo Telegram Drive precisa estar aberto neste Mac.</div>
        </Box>
      </div>
      <GitBox user={user} />
    </div>
  );
}
