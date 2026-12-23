// Navegação das bibliotecas: carregamento conforme a rolagem e modo de exibição guardado no navegador.
import React, {useEffect, useRef, useState} from 'react';
import {Spinner} from './ui.jsx';

const MIN_SIZE = 110;
const MAX_SIZE = 380;
// itens mostrados de cada vez quando a lista inteira já está no navegador
const SLICE = 60;

// ---------- modo de exibição ----------
export function useView(id, initial) {
  const key = `painel_view_${id}`;
  const [view, setView] = useState(() => {
    try { return {...initial, ...JSON.parse(localStorage.getItem(key))}; } catch { return initial; }
  });
  const change = (patch) => {
    const next = {...view, ...patch};
    setView(next);
    try { localStorage.setItem(key, JSON.stringify(next)); } catch { /* sem armazenamento: vale só até recarregar */ }
  };
  return [view, change];
}

export const gridStyle = (view) => ({gridTemplateColumns: `repeat(auto-fill,minmax(${view.size}px,1fr))`});
// altura da miniatura na lista, proporcional ao tamanho escolhido
export const rowThumb = (view) => Math.round(24 + ((view.size - MIN_SIZE) / (MAX_SIZE - MIN_SIZE)) * 76);

export function ViewOptions({view, onChange}) {
  const button = (mode, icon, title) => (
    <button className={`btn sm ${view.mode === mode ? '' : 'ghost'}`} title={title} aria-label={title} onClick={() => onChange({mode})}>{icon}</button>
  );
  return (
    <span className="row" style={{gap: 4, flexWrap: 'nowrap'}}>
      {button('grid', '▦', 'Grade')}
      {button('list', '☰', 'Lista com detalhes')}
      <input type="range" min={MIN_SIZE} max={MAX_SIZE} step="10" value={view.size} title="Tamanho das miniaturas" aria-label="Tamanho das miniaturas" style={{width: 110}} onChange={(e) => onChange({size: +e.target.value})} />
    </span>
  );
}

// ---------- rolagem infinita ----------
// Lista que o servidor entrega em páginas: fetchPage(n) devolve {items, total, pages}
export function usePages(fetchPage, key) {
  const empty = {items: [], total: null, page: 0, pages: 1, loading: true, error: null};
  const [state, setState] = useState(empty);
  const version = useRef(0);
  const busy = useRef(false);
  const load = async (pages, replace) => {
    const mine = replace ? ++version.current : version.current;
    busy.current = true;
    setState((s) => ({...s, loading: true, error: null}));
    try {
      const answers = await Promise.all(pages.map(fetchPage));
      if (mine !== version.current) return;
      const last = answers[answers.length - 1];
      setState((s) => {
        const known = new Map((replace ? [] : s.items).map((item) => [item.name, item]));
        answers.forEach((answer) => answer.items.forEach((item) => known.set(item.name, item)));
        return {items: [...known.values()], total: last.total, page: pages[pages.length - 1], pages: last.pages, loading: false, error: null};
      });
    } catch (error) {
      if (mine === version.current) setState((s) => ({...s, loading: false, error}));
    }
    if (mine === version.current) busy.current = false;
  };
  useEffect(() => { setState(empty); load([1], true); }, [key]); // eslint-disable-line
  return {
    ...state,
    hasMore: !state.error && state.page > 0 && state.page < state.pages,
    more: () => !busy.current && load([state.page + 1], false),
    // refaz as páginas já abertas, sem voltar para o começo
    reload: () => load(Array.from({length: Math.max(1, state.page)}, (_, i) => i + 1), true),
  };
}

// Lista que já está toda no navegador: só o desenho é aos poucos
export function useSlice(all, key) {
  const [count, setCount] = useState(SLICE);
  useEffect(() => setCount(SLICE), [key]);
  return {items: all.slice(0, count), hasMore: count < all.length, loading: false, more: () => setCount((c) => c + SLICE)};
}

// Fica no fim da lista e pede mais quando está chegando na tela
export function LoadMore({list}) {
  const mark = useRef();
  const more = useRef();
  more.current = list.more;
  useEffect(() => {
    if (!list.hasMore || list.loading) return undefined;
    const observer = new IntersectionObserver((entries) => entries[0].isIntersecting && more.current(), {root: mark.current.closest('.content'), rootMargin: '900px'});
    observer.observe(mark.current);
    return () => observer.disconnect();
  }, [list.hasMore, list.loading, list.items.length]);
  return <div ref={mark} style={{minHeight: 1, textAlign: 'center', padding: list.loading && list.items.length ? 14 : 0}}>{list.loading && list.items.length > 0 && <Spinner />}</div>;
}
