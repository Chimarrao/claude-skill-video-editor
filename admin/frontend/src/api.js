// Cliente da API: token no localStorage, JSON por padrão, erros viram exceções com a mensagem do servidor.
const KEY = 'painel_token';

export const getToken = () => localStorage.getItem(KEY) || '';
export const setToken = (t) => (t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY));

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export async function api(path, {method = 'GET', body, form, signal} = {}) {
  const headers = {};
  const t = getToken();
  if (t) headers.Authorization = `Bearer ${t}`;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  const r = await fetch(path, {method, headers, body: payload, signal});
  if (r.status === 401 && !path.includes('/auth/login')) {
    setToken('');
    window.dispatchEvent(new Event('painel-logout'));
  }
  if (!r.ok) {
    let msg = r.statusText;
    try {
      const j = await r.json();
      msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail);
    } catch {}
    throw new ApiError(msg, r.status);
  }
  const ct = r.headers.get('content-type') || '';
  if (ct.includes('application/json')) return r.json();
  return r;
}

// URL de arquivo com token (para <img src> e downloads: o navegador não manda header Authorization)
export const authUrl = (path) => `${path}${path.includes('?') ? '&' : '?'}token=${encodeURIComponent(getToken())}`;
export const thumbUrl = (name, w = 320) => authUrl(`/api/images/${encodeURIComponent(name)}/thumb?w=${w}`);
export const fileUrl = (name) => authUrl(`/api/images/${encodeURIComponent(name)}/file`);

export const qs = (obj) =>
  Object.entries(obj)
    .filter(([, v]) => v !== '' && v !== undefined && v !== null && v !== false)
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v === true ? 1 : v)}`)
    .join('&');
