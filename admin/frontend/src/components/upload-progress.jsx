import React, {useEffect, useState} from 'react';
import {api} from '../api.js';
import {fmtBytes} from './ui.jsx';

function minutes(seconds) {
  const left = Math.max(0, seconds);
  return Math.max(1, Math.round(left / 60));
}

function pace(data) {
  if (data.phase === 'pausado') return `pausado pelo Telegram, volta em ${minutes((data.pause_until || 0) - Date.now() / 1000)} min`;
  if (data.speed == null) return data.source === 'estimado' ? 'estimado' : '';
  const text = `${(data.speed / 1e6).toFixed(1)} MB/s`;
  return data.source === 'estimado' ? `${text} estimado` : text;
}

function eta(seconds) {
  if (seconds == null) return '';
  if (seconds < 60) return `resta ${Math.max(1, Math.round(seconds))} s`;
  return `resta ${Math.round(seconds / 60)} min`;
}

function duration(seconds) {
  const whole = Math.round(seconds || 0);
  if (whole < 60) return `${whole} s`;
  return `${Math.floor(whole / 60)} min ${whole % 60} s`;
}

export function UploadProgress() {
  const [data, setData] = useState(null);
  useEffect(() => {
    let stop = false;
    const tick = async () => {
      try {
        const got = await api('/api/videos/upload-progress');
        if (!stop) setData(got);
      } catch { /* a tela segue sem a barra */ }
    };
    tick();
    const timer = setInterval(tick, 1000);
    return () => { stop = true; clearInterval(timer); };
  }, []);
  if (!data || data.status === 'idle') return null;
  if (data.status === 'done') {
    if (Date.now() / 1000 - (data.updated || 0) > 3600) return null;
    return (
      <div className="banner" style={{marginTop: 12}}>
        Enviados {data.sent_count} · {fmtBytes(data.sent_bytes || 0)} · {duration(data.elapsed)} · média {pace({...data, phase: 'concluido'})}
        {data.failed ? ` · ${data.failed} não subiu` : ''}
      </div>
    );
  }
  return (
    <div style={{marginTop: 12}}>
      <div className="row small" style={{justifyContent: 'space-between'}}>
        <b>{data.current_name} · {data.current_index} de {data.current_count}</b>
        <span>{data.file_percent}% {data.phase === 'preparando' ? '· preparando' : ''} {pace(data)} {eta(data.eta)}</span>
      </div>
      <div className="bar" style={{margin: '4px 0 8px'}}><i style={{width: `${data.file_percent || 0}%`, background: 'var(--primary)'}} /></div>
      <div className="row small" style={{justifyContent: 'space-between'}}><span>Lote · {fmtBytes(data.batch_done || 0)} de {fmtBytes(data.batch_bytes || 0)}</span><span>{data.batch_percent}%</span></div>
      <div className="bar"><i style={{width: `${data.batch_percent || 0}%`, background: 'var(--ok)'}} /></div>
    </div>
  );
}
