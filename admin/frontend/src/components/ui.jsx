import React, {createContext, useCallback, useContext, useEffect, useRef, useState} from 'react';

// ---------- formatação ----------
export const fmtBytes = (b) => {
  if (b === null || b === undefined) return '—';
  if (b < 1024) return `${b} B`;
  if (b < 1024 ** 2) return `${(b / 1024).toFixed(1)} KB`;
  if (b < 1024 ** 3) return `${(b / 1024 ** 2).toFixed(1)} MB`;
  return `${(b / 1024 ** 3).toFixed(2)} GB`;
};
export const fmtNum = (n) => (n === null || n === undefined ? '—' : Number(n).toLocaleString('pt-BR'));
export const fmtDur = (s) => {
  if (s === null || s === undefined) return '—';
  const m = Math.floor(s / 60);
  return `${m}:${String(Math.round(s % 60)).padStart(2, '0')}`;
};
export const fmtTime = (ts) => (ts ? new Date(ts * 1000).toLocaleString('pt-BR') : '—');

// ---------- toasts ----------
const ToastCtx = createContext(null);
export const useToast = () => useContext(ToastCtx);

// ---------- confirmação (promessa) ----------
const ConfirmCtx = createContext(null);
export const useConfirm = () => useContext(ConfirmCtx);

export function UiProvider({children}) {
  const [toasts, setToasts] = useState([]);
  const [dlg, setDlg] = useState(null);
  const id = useRef(0);
  const toast = useCallback((msg, kind = '') => {
    const k = ++id.current;
    setToasts((t) => [...t, {k, msg, kind}]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.k !== k)), kind === 'bad' ? 7000 : 3500);
  }, []);
  toast.ok = (m) => toast(m, 'ok');
  toast.err = (m) => toast(m?.message || String(m), 'bad');
  const confirm = useCallback((opts) => new Promise((res) => setDlg({...opts, res})), []);
  const close = (v) => {
    dlg.res(v);
    setDlg(null);
  };
  return (
    <ToastCtx.Provider value={toast}>
      <ConfirmCtx.Provider value={confirm}>
        {children}
        <div className="toasts">
          {toasts.map((t) => (
            <div key={t.k} className={`toast ${t.kind} fade-in`}>
              {t.msg}
            </div>
          ))}
        </div>
        {dlg && (
          <Modal title={dlg.title || 'Confirmar'} size="sm" onClose={() => close(false)} foot={
            <>
              <button className="btn ghost" onClick={() => close(false)}>Cancelar</button>
              <button className={`btn ${dlg.danger ? 'bad' : ''}`} onClick={() => close(true)}>{dlg.ok || 'Confirmar'}</button>
            </>
          }>
            <div style={{whiteSpace: 'pre-wrap'}}>{dlg.message}</div>
          </Modal>
        )}
      </ConfirmCtx.Provider>
    </ToastCtx.Provider>
  );
}

// ---------- modal ----------
export function Modal({title, children, foot, onClose, size = ''}) {
  useEffect(() => {
    const h = (e) => e.key === 'Escape' && onClose?.();
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [onClose]);
  return (
    <div className="overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose?.()}>
      <div className={`modal ${size} fade-in`}>
        <div className="modal-head">
          <h3>{title}</h3>
          <button className="x" onClick={onClose} aria-label="Fechar">×</button>
        </div>
        <div className="modal-body">{children}</div>
        {foot && <div className="modal-foot">{foot}</div>}
      </div>
    </div>
  );
}

// ---------- caixa (laravel-admin) ----------
export function Box({title, tools, children, kind = '', flush = false, foot}) {
  return (
    <div className={`box ${kind}`}>
      {(title || tools) && (
        <div className="box-head">
          <h3>{title}</h3>
          <span className="grow" />
          {tools}
        </div>
      )}
      <div className={`box-body ${flush ? 'flush' : ''}`}>{children}</div>
      {foot && <div className="box-foot">{foot}</div>}
    </div>
  );
}

export const Badge = ({kind = '', children}) => <span className={`badge ${kind}`}>{children}</span>;
export const Spinner = () => <span className="spin" />;
export const Empty = ({children = 'Nada por aqui.'}) => <div className="empty">{children}</div>;

export function Pager({page, pages, total, size, onPage, onSize}) {
  const go = (p) => onPage(Math.max(1, Math.min(pages, p)));
  return (
    <div className="pager">
      <span className="info">
        {fmtNum(total)} itens · página {page} de {pages || 1}
      </span>
      {onSize && (
        <select value={size} onChange={(e) => onSize(+e.target.value)}>
          {[30, 60, 120, 240].map((s) => (
            <option key={s} value={s}>{s} / página</option>
          ))}
        </select>
      )}
      <button className="btn ghost sm" disabled={page <= 1} onClick={() => go(1)}>«</button>
      <button className="btn ghost sm" disabled={page <= 1} onClick={() => go(page - 1)}>‹</button>
      <button className="btn ghost sm" disabled={page >= pages} onClick={() => go(page + 1)}>›</button>
      <button className="btn ghost sm" disabled={page >= pages} onClick={() => go(pages)}>»</button>
    </div>
  );
}

export function Tabs({tabs, value, onChange}) {
  return (
    <div className="tabs">
      {tabs.map(([k, label]) => (
        <button key={k} className={value === k ? 'active' : ''} onClick={() => onChange(k)}>
          {label}
        </button>
      ))}
    </div>
  );
}

// barra horizontal de proporções (dashboard)
export function Bars({data, colors = {}, total}) {
  const tot = total || data.reduce((s, [, v]) => s + v, 0) || 1;
  const pal = ['#3c8dbc', '#00a65a', '#f39c12', '#605ca8', '#dd4b39', '#39cccc', '#8795a1'];
  return (
    <div className="col" style={{gap: 8}}>
      {data.map(([k, v], i) => (
        <div key={k}>
          <div className="row small" style={{justifyContent: 'space-between'}}>
            <span>{k}</span>
            <span className="muted">{fmtNum(v)} · {((100 * v) / tot).toFixed(1)}%</span>
          </div>
          <div className="bar"><i style={{width: `${(100 * v) / tot}%`, background: colors[k] || pal[i % pal.length]}} /></div>
        </div>
      ))}
    </div>
  );
}

// debounce de valor (busca)
export function useDebounced(value, ms = 350) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export function useAsync(fn, deps = []) {
  const [state, setState] = useState({loading: true, data: null, error: null});
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setState((s) => ({...s, loading: true, error: null}));
    fn()
      .then((data) => alive && setState({loading: false, data, error: null}))
      .catch((error) => alive && setState({loading: false, data: null, error}));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line
  }, [...deps, tick]);
  return {...state, reload: () => setTick((t) => t + 1)};
}

export function copy(text, toast) {
  navigator.clipboard?.writeText(text).then(() => toast?.ok('Copiado: ' + text));
}
