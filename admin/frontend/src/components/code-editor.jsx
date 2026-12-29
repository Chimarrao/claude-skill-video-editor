import React, {forwardRef, useEffect, useImperativeHandle, useRef} from 'react';
import {Compartment, EditorSelection, EditorState} from '@codemirror/state';
import {css, cssLanguage} from '@codemirror/lang-css';
import {html, htmlLanguage} from '@codemirror/lang-html';
import {javascript, javascriptLanguage, jsxLanguage, tsxLanguage, typescriptLanguage} from '@codemirror/lang-javascript';
import {json, jsonLanguage} from '@codemirror/lang-json';
import {markdown} from '@codemirror/lang-markdown';
import {python, pythonLanguage} from '@codemirror/lang-python';
import {yaml, yamlLanguage} from '@codemirror/lang-yaml';
import {LanguageSupport, StreamLanguage, bracketMatching, defaultHighlightStyle, foldGutter, foldKeymap, indentOnInput, syntaxHighlighting} from '@codemirror/language';
import {shell} from '@codemirror/legacy-modes/mode/shell';
import {defaultKeymap, history, historyKeymap, indentWithTab} from '@codemirror/commands';
import {gotoLine, highlightSelectionMatches, openSearchPanel, searchKeymap} from '@codemirror/search';
import {oneDarkHighlightStyle} from '@codemirror/theme-one-dark';
import {EditorView, crosshairCursor, drawSelection, dropCursor, highlightActiveLine, highlightActiveLineGutter, highlightSpecialChars, keymap, lineNumbers, rectangularSelection} from '@codemirror/view';

const shellLanguage = StreamLanguage.define(shell);
const CODE = {
  py: pythonLanguage, python: pythonLanguage, js: javascriptLanguage, javascript: javascriptLanguage, jsx: jsxLanguage,
  ts: typescriptLanguage, tsx: tsxLanguage, json: jsonLanguage, css: cssLanguage, html: htmlLanguage, xml: htmlLanguage,
  yaml: yamlLanguage, yml: yamlLanguage, sh: shellLanguage, bash: shellLanguage, shell: shellLanguage,
};

function languageOf(path) {
  const ext = (path.split('.').pop() || '').toLowerCase();
  if (ext === 'md') return markdown({codeLanguages: (info) => CODE[String(info || '').toLowerCase()] || null});
  if (ext === 'py') return python();
  if (ext === 'jsx') return javascript({jsx: true});
  if (ext === 'ts') return javascript({typescript: true});
  if (ext === 'tsx') return javascript({jsx: true, typescript: true});
  if (ext === 'js' || ext === 'mjs') return javascript();
  if (ext === 'json') return json();
  if (ext === 'css') return css();
  if (ext === 'html') return html();
  if (ext === 'yml' || ext === 'yaml') return yaml();
  if (ext === 'sh' || ext === 'bash') return new LanguageSupport(shellLanguage);
  return [];
}

function themeOf(dark) {
  return [
    EditorView.theme({
      '&': {height: '100%', backgroundColor: 'var(--card)', color: 'var(--text)'},
      '.cm-scroller': {fontFamily: "'SF Mono', Menlo, Consolas, monospace", fontSize: '12.5px', lineHeight: '1.55'},
      '.cm-content': {caretColor: 'var(--text)', padding: '8px 0'},
      '.cm-gutters': {backgroundColor: 'var(--bg)', color: 'var(--muted)', borderRight: '1px solid var(--line)'},
      '.cm-activeLine, .cm-activeLineGutter': {backgroundColor: 'rgba(60, 141, 188, 0.14)'},
      '&.cm-focused': {outline: 'none'},
      '.cm-selectionBackground, &.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground': {backgroundColor: 'rgba(60, 141, 188, 0.28)'},
      '.cm-panels': {backgroundColor: 'var(--bg)', color: 'var(--text)'},
      '.cm-textfield': {backgroundColor: 'var(--card)', color: 'var(--text)', borderColor: 'var(--line)', fontSize: '13px'},
      '.cm-button': {backgroundImage: 'none', backgroundColor: 'var(--primary)', color: '#fff', border: '0', borderRadius: '3px', fontSize: '12px'},
    }, {dark}),
    syntaxHighlighting(dark ? oneDarkHighlightStyle : defaultHighlightStyle),
  ];
}

const PHRASES = {
  Find: 'Localizar', Replace: 'Substituir', next: 'próxima', previous: 'anterior', all: 'todas',
  'match case': 'maiúsculas', regexp: 'expressão', 'by word': 'palavra inteira', replace: 'substituir',
  'replace all': 'substituir todas', close: 'fechar', 'Go to line': 'Ir para a linha', go: 'ir',
};

function wrap(view, before, after, placeholder) {
  view.dispatch(view.state.changeByRange((range) => {
    const selected = view.state.sliceDoc(range.from, range.to);
    const around = range.from >= before.length && view.state.sliceDoc(range.from - before.length, range.from) === before && view.state.sliceDoc(range.to, range.to + after.length) === after;
    const italicInsideBold = before === '*' && view.state.sliceDoc(range.from - 2, range.from - 1) === '*';
    if (around && !italicInsideBold) {
      const from = range.from - before.length;
      return {changes: {from, to: range.to + after.length, insert: selected}, range: EditorSelection.range(from, from + selected.length)};
    }
    const inner = selected || placeholder;
    return {changes: {from: range.from, to: range.to, insert: before + inner + after}, range: EditorSelection.range(range.from + before.length, range.from + before.length + inner.length)};
  }));
  view.focus();
}

function prefixLines(view, convert) {
  const lines = new Map();
  for (const range of view.state.selection.ranges) {
    for (let number = view.state.doc.lineAt(range.from).number; number <= view.state.doc.lineAt(range.to).number; number++) lines.set(number, view.state.doc.line(number));
  }
  view.dispatch({changes: [...lines.values()].map((line) => ({from: line.from, to: line.to, insert: convert(line.text)}))});
  view.focus();
}

export function runCommand(view, name) {
  if (!view || view.state.readOnly) return;
  if (name === 'bold') wrap(view, '**', '**', 'texto');
  else if (name === 'italic') wrap(view, '*', '*', 'texto');
  else if (name === 'code') wrap(view, '`', '`', 'código');
  else if (name === 'codeblock') wrap(view, '```\n', '\n```', 'código');
  else if (name === 'link') {
    const url = window.prompt('Endereço do link:', 'https://');
    if (url) wrap(view, '[', `](${url})`, 'texto');
  } else if (name === 'table') {
    const table = '| coluna | coluna |\n| --- | --- |\n|  |  |\n';
    view.dispatch(view.state.changeByRange((range) => ({changes: {from: range.from, to: range.to, insert: table}, range: EditorSelection.cursor(range.from + table.length)})));
    view.focus();
  } else if (name === 'heading') prefixLines(view, (text) => (text.startsWith('## ') ? text.slice(3) : `## ${text.replace(/^#{1,6}\s+/, '')}`));
  else if (name === 'list') prefixLines(view, (text) => (/^[-*] /.test(text) ? text.replace(/^[-*] /, '') : `- ${text}`));
  else if (name === 'task') prefixLines(view, (text) => (/^- \[[ x]\] /.test(text) ? text.replace(/^- \[[ x]\] /, '') : `- [ ] ${text.replace(/^- /, '')}`));
  else if (name === 'quote') prefixLines(view, (text) => (text.startsWith('> ') ? text.slice(2) : `> ${text.replace(/^>\s?/, '')}`));
}

const FORMAT_KEYS = [
  {key: 'Mod-b', run: (view) => (runCommand(view, 'bold'), true), preventDefault: true},
  {key: 'Mod-i', run: (view) => (runCommand(view, 'italic'), true), preventDefault: true},
  {key: 'Mod-k', run: (view) => (runCommand(view, 'link'), true), preventDefault: true},
];

const CodeEditor = forwardRef(function CodeEditor({path, value, readOnly, wrapLines, visible, onChange, onSave, onScroll, onCursor}, ref) {
  const parent = useRef(null);
  const viewRef = useRef(null);
  const slots = useRef(null);
  const onChangeRef = useRef(onChange);
  const onSaveRef = useRef(onSave);
  const onScrollRef = useRef(onScroll);
  const onCursorRef = useRef(onCursor);
  const valueRef = useRef(value);
  onChangeRef.current = onChange;
  onSaveRef.current = onSave;
  onScrollRef.current = onScroll;
  onCursorRef.current = onCursor;
  valueRef.current = value;

  useImperativeHandle(ref, () => ({
    command: (name) => runCommand(viewRef.current, name),
    find: () => viewRef.current && openSearchPanel(viewRef.current),
    gotoLine: () => viewRef.current && gotoLine(viewRef.current),
    goto(target) {
      const view = viewRef.current;
      if (!view) return;
      const number = Math.max(1, Math.min(Number(target) || 1, view.state.doc.lines));
      view.dispatch({selection: {anchor: view.state.doc.line(number).from}, scrollIntoView: true});
      view.focus();
    },
    scrollToRatio(ratio) {
      const scroller = viewRef.current?.scrollDOM;
      if (scroller) scroller.scrollTop = ratio * Math.max(0, scroller.scrollHeight - scroller.clientHeight);
    },
    measure: () => viewRef.current?.requestMeasure(),
  }), []);

  useEffect(() => {
    const themeSlot = new Compartment();
    const wrapSlot = new Compartment();
    slots.current = {themeSlot, wrapSlot};
    const view = new EditorView({
      parent: parent.current,
      state: EditorState.create({
        doc: valueRef.current,
        extensions: [
          lineNumbers(), highlightActiveLineGutter(), highlightSpecialChars(), history(), foldGutter(), drawSelection(), dropCursor(),
          EditorState.allowMultipleSelections.of(true), indentOnInput(), bracketMatching(), rectangularSelection(), crosshairCursor(),
          highlightActiveLine(), highlightSelectionMatches(),
          EditorState.readOnly.of(readOnly), EditorView.editable.of(!readOnly), EditorView.contentAttributes.of({spellcheck: 'false'}),
          EditorState.phrases.of(PHRASES),
          keymap.of([
            indentWithTab, ...defaultKeymap, ...searchKeymap, ...historyKeymap, ...foldKeymap,
            ...(String(path).endsWith('.md') ? FORMAT_KEYS : []),
            {key: 'Mod-s', preventDefault: true, stopPropagation: true, run: () => (onSaveRef.current?.(), true)},
          ]),
          languageOf(path || ''),
          themeSlot.of(themeOf(document.documentElement.dataset.theme === 'dark')),
          wrapSlot.of(wrapLines ? EditorView.lineWrapping : []),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) onChangeRef.current?.(update.state.doc.toString());
            if (update.docChanged || update.selectionSet) {
              const head = update.state.selection.main.head;
              const current = update.state.doc.lineAt(head);
              onCursorRef.current?.({line: current.number, col: head - current.from + 1});
            }
          }),
        ],
      }),
    });
    const onEditorScroll = () => {
      const max = view.scrollDOM.scrollHeight - view.scrollDOM.clientHeight;
      onScrollRef.current?.(max > 0 ? view.scrollDOM.scrollTop / max : 0);
    };
    view.scrollDOM.addEventListener('scroll', onEditorScroll);
    viewRef.current = view;
    return () => {
      view.scrollDOM.removeEventListener('scroll', onEditorScroll);
      view.destroy();
      viewRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, readOnly]);

  useEffect(() => {
    const view = viewRef.current;
    if (!view) return;
    const current = view.state.doc.toString();
    if (current !== value) view.dispatch({changes: {from: 0, to: current.length, insert: value}});
  }, [value]);

  useEffect(() => {
    const slot = slots.current?.wrapSlot;
    if (viewRef.current && slot) viewRef.current.dispatch({effects: slot.reconfigure(wrapLines ? EditorView.lineWrapping : [])});
  }, [wrapLines, path, readOnly]);

  useEffect(() => {
    const apply = () => {
      const slot = slots.current?.themeSlot;
      if (viewRef.current && slot) viewRef.current.dispatch({effects: slot.reconfigure(themeOf(document.documentElement.dataset.theme === 'dark'))});
    };
    const observer = new MutationObserver(apply);
    observer.observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});
    return () => observer.disconnect();
  }, [path, readOnly]);

  useEffect(() => { if (visible) viewRef.current?.requestMeasure(); }, [visible, path]);

  return <div ref={parent} className="code-editor" />;
});

export default CodeEditor;
