import React, {useEffect, useMemo, useState} from 'react';
import {api, fileUrl, thumbUrl} from '../api.js';
import {Badge, Box, Empty, Spinner, fmtBytes, useAsync, useConfirm, useToast} from './ui.jsx';

const KIND = {logo: 'Logo', tela: 'Tela', foto: 'Foto', obj: 'Objeto'};

function tellTrash() {
  window.dispatchEvent(new Event('painel-trash'));
}

export function UndoBar({onDone}) {
  const toast = useToast();
  const confirm = useConfirm();
  const d = useAsync(() => api('/api/images/trash'), []);
  useEffect(() => {
    const refresh = () => d.reload();
    window.addEventListener('painel-trash', refresh);
    return () => window.removeEventListener('painel-trash', refresh);
  }, []); // eslint-disable-line
  if (!d.data?.available) return null;
  const undo = async () => {
    const names = d.data.names || [];
    const list = names.slice(0, 30).join('\n');
    const more = names.length > 30 ? `\n… e mais ${names.length - 30}` : '';
    if (!(await confirm({title: 'Desfazer exclusão', message: `Trazer de volta ${names.length} imagem(ns)?\n\n${list}${more}`, ok: 'Desfazer'}))) return;
    try {
      const r = await api('/api/images/trash/undo', {method: 'POST'});
      toast.ok(`Voltaram ${r.restored.length} imagem(ns)`);
      d.reload();
      onDone?.();
    } catch (e) { toast.err(e); }
  };
  return (
    <div className="row" style={{padding: '8px 14px', marginBottom: 8, background: 'var(--card)', border: '1px solid var(--line)', borderRadius: 4}}>
      <span>Última exclusão: {d.data.count} imagem(ns).</span>
      <button className="btn sm" onClick={undo}>Desfazer</button>
    </div>
  );
}

export function ImageGroups({title, data, loading, canEdit, onReload, tools, showDismiss = false, empty = 'Nenhum grupo.'}) {
  const toast = useToast();
  const confirm = useConfirm();
  const [sel, setSel] = useState(() => new Set());
  const [compare, setCompare] = useState([]);
  const [zoom, setZoom] = useState(false);
  const groups = data?.groups || [];
  const byName = useMemo(() => {
    const map = new Map();
    groups.forEach((group) => group.images.forEach((img) => map.set(img.name, img)));
    return map;
  }, [groups]);

  const toggle = (name) => setSel((cur) => {
    const next = new Set(cur);
    next.has(name) ? next.delete(name) : next.add(name);
    return next;
  });
  const pick = (name) => setCompare((cur) => (cur.includes(name) ? cur.filter((item) => item !== name) : [...cur, name].slice(-2)));

  const remove = async (names) => {
    if (!names.length) return;
    const lines = names.slice(0, 40).map((name) => {
      const img = byName.get(name);
      const where = img?.usages?.length ? ` — usada em ${img.usages.join(', ')}` : '';
      return `• ${name}${where}`;
    });
    const more = names.length > 40 ? `\n… e mais ${names.length - 40}` : '';
    if (!(await confirm({
      title: names.length === 1 ? 'Excluir imagem' : 'Excluir imagens',
      message: `Excluir ${names.length} imagem(ns)?\n\n${lines.join('\n')}${more}\n\nSai do catálogo, do disco e do banco. Dá para desfazer só a última exclusão.`,
      danger: true,
      ok: 'Excluir',
    }))) return;
    const wiped = groups.filter((group) => group.images.length > 0 && group.images.every((img) => names.includes(img.name)));
    if (wiped.length && !(await confirm({
      title: 'Apagar o grupo inteiro',
      message: `Isso apaga todas as imagens de ${wiped.length} grupo(s), sem sobrar nenhuma. Continuar?`,
      danger: true,
      ok: 'Apagar todas',
    }))) return;
    try {
      const r = await api('/api/images/bulk', {method: 'POST', body: {names, action: 'delete'}});
      toast.ok(`${r.done} imagem(ns) excluída(s)`);
      setSel(new Set());
      tellTrash();
      onReload?.();
    } catch (e) { toast.err(e); }
  };

  const dismiss = async () => {
    if (compare.length !== 2) return;
    try {
      await api('/api/images/similar/dismiss', {method: 'POST', body: {a: compare[0], b: compare[1]}});
      toast.ok('Este par não volta na lista');
      setCompare([]);
      onReload?.();
    } catch (e) { toast.err(e); }
  };

  return (
    <Box title={title} flush tools={tools}>
      <div className="row" style={{padding: '8px 14px', borderBottom: '1px solid var(--line)'}}>
        <span className="muted small">{compare.length ? `Comparar: ${compare.join(' e ')}` : 'Clique em duas miniaturas para comparar.'}</span>
        <button className="btn sm" disabled={compare.length !== 2} onClick={() => setZoom(true)}>Ampliar</button>
        {showDismiss && canEdit && <button className="btn ghost sm" disabled={compare.length !== 2} onClick={dismiss}>Não são similares</button>}
        {sel.size > 0 && canEdit && (
          <>
            <b>{sel.size} marcada(s)</b>
            <button className="btn ghost sm" onClick={() => setSel(new Set())}>Limpar</button>
            <button className="btn bad sm" onClick={() => remove([...sel])}>Excluir marcadas</button>
          </>
        )}
      </div>
      {loading && !data ? <div className="empty"><Spinner /></div> : groups.length === 0 ? <Empty>{empty}</Empty> : groups.map((group) => (
        <div key={group.images.map((img) => img.name).join('|')} className="sim-group">
          <div className="sim-note muted small">Sugestão: manter <b className="mono">{group.keep}</b>. Só uma sugestão — nada vem marcado e nada é apagado sozinho.</div>
          {group.images.map((img) => (
            <div key={img.name} className="sim-card">
              {canEdit && <label className="sim-check"><input type="checkbox" checked={sel.has(img.name)} onChange={() => toggle(img.name)} /></label>}
              <div className={`pic ${compare.includes(img.name) ? 'on' : ''}`} onClick={() => pick(img.name)}>
                <img src={thumbUrl(img.name, 240)} alt="" />
              </div>
              <div className="meta">
                <div className="nm mono">{img.name}</div>
                {img.name === group.keep && <Badge kind="ok">sugestão: manter</Badge>}
                <span className="muted">{img.width || '—'}×{img.height || '—'} · {fmtBytes(img.bytes)} · {(img.format || '?').toUpperCase()}</span>
                <span>{KIND[img.kind] || img.kind || '—'} · {img.subject || 'sem assunto'}</span>
                <span><Badge kind={QUAL_KIND(img.quality)}>{(img.quality || 'ok').split(':')[0]}</Badge> · {img.license || '?'}</span>
                <span>{img.public ? 'vai ao GitHub' : 'fora do GitHub'}</span>
                <span>{img.usages?.length ? `usada em ${img.usages.length}: ${img.usages.join(', ')}` : 'em nenhum projeto'}</span>
                {canEdit && <button className="btn bad sm" onClick={() => remove([img.name])}>Excluir</button>}
              </div>
            </div>
          ))}
        </div>
      ))}
      {zoom && compare.length === 2 && (
        <div className="overlay" style={{zIndex: 70}} onClick={() => setZoom(false)}>
          <div className="sim-zoom" onClick={(e) => e.stopPropagation()}>
            {compare.map((name) => (
              <div key={name}>
                <div className="pic-big"><img src={fileUrl(name)} alt="" /></div>
                <div className="small mono" style={{marginTop: 6}}>{name}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </Box>
  );
}

function QUAL_KIND(quality) {
  return {ok: 'ok', check: 'warn', low: 'bad'}[(quality || 'ok').split(':')[0]] || 'gray';
}
