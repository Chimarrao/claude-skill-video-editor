import React, {useMemo} from 'react';
import DOMPurify from 'dompurify';
import {marked} from 'marked';
import hljs from 'highlight.js/lib/core';
import bash from 'highlight.js/lib/languages/bash';
import css from 'highlight.js/lib/languages/css';
import javascript from 'highlight.js/lib/languages/javascript';
import json from 'highlight.js/lib/languages/json';
import markdown from 'highlight.js/lib/languages/markdown';
import python from 'highlight.js/lib/languages/python';
import xml from 'highlight.js/lib/languages/xml';
import yaml from 'highlight.js/lib/languages/yaml';

for (const [name, language] of Object.entries({bash, sh: bash, shell: bash, css, javascript, js: javascript, jsx: javascript, json, markdown, md: markdown, python, py: python, html: xml, xml, yaml, yml: yaml})) {
  hljs.registerLanguage(name, language);
}

const renderer = new marked.Renderer();
renderer.code = (code, info) => {
  const language = String(info || '').split(/\s+/)[0].toLowerCase();
  const value = language && hljs.getLanguage(language) ? hljs.highlight(code, {language}).value : escapeHtml(code);
  return `<pre><code class="hljs">${value}</code></pre>`;
};
renderer.checkbox = (checked) => `<span class="task${checked ? ' on' : ''}"></span>`;
marked.use({renderer, gfm: true, breaks: false});

function escapeHtml(value) {
  return value.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

// Mesmas frases do backend: o cabeçalho inválido faz a skill deixar de carregar.
export function frontmatterOf(text) {
  const issues = [];
  const fields = {};
  let body = text;
  if (!text.startsWith('---\n')) issues.push('O arquivo não começa com ---.');
  else {
    const end = text.indexOf('\n---', 4);
    if (end < 0) issues.push('O cabeçalho não fecha com ---.');
    else {
      body = text.slice(end + 4).replace(/^\n/, '');
      if (text.slice(end + 4) && !text.slice(end + 4).startsWith('\n')) issues.push('O fechamento --- precisa estar sozinho na linha.');
      for (const line of text.slice(4, end).split('\n')) {
        if (!line.trim() || line[0] === ' ' || line[0] === '#') continue;
        if (!line.includes(':')) {
          issues.push('Há uma linha sem : no cabeçalho.');
          continue;
        }
        const cut = line.indexOf(':');
        fields[line.slice(0, cut).trim()] = line.slice(cut + 1).trim().replace(/^["']|["']$/g, '');
      }
    }
  }
  const name = fields.name || '';
  const description = fields.description || '';
  if (!issues.some((item) => item.startsWith('O arquivo não começa') || item.startsWith('O cabeçalho não fecha'))) {
    if (!('name' in fields)) issues.push('Falta o campo name.');
    else if (!name) issues.push('O name está vazio.');
    else if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(name)) issues.push('O name precisa ser minúsculo, só com números e hífens.');
    if (!('description' in fields)) issues.push('Falta o campo description.');
    else if (!description) issues.push('A description está vazia.');
  }
  return {ok: issues.length === 0, issues, name, description, body: issues.some((item) => item.includes('não começa') || item.includes('não fecha')) ? text : body};
}

export function headingsOf(text) {
  const out = [];
  let fence = false;
  text.split('\n').forEach((line, index) => {
    if (line.startsWith('```')) {
      fence = !fence;
      return;
    }
    if (fence) return;
    const match = /^(#{1,6})\s+(\S.*)$/.exec(line);
    if (match) out.push({level: match[1].length, title: match[2].replace(/\s+#+\s*$/, '').trim(), line: index + 1});
  });
  return out;
}

export function MarkdownPreview({text, skill}) {
  const view = useMemo(() => {
    const front = skill ? frontmatterOf(text) : null;
    const source = front ? front.body : text;
    const html = DOMPurify.sanitize(marked.parse(source), {FORBID_TAGS: ['style', 'script', 'iframe', 'object', 'embed', 'form'], FORBID_ATTR: ['style']});
    return {front, html};
  }, [text, skill]);
  return (
    <>
      {view.front && (view.front.name || view.front.description || !view.front.ok) && (
        <div className="fm">
          <div><span className="k">name</span> {view.front.name || '—'}</div>
          <div><span className="k">description</span> {view.front.description || '—'}</div>
        </div>
      )}
      <div className="md" dangerouslySetInnerHTML={{__html: view.html}} />
    </>
  );
}
