import React from 'react';
import {createRoot} from 'react-dom/client';
import {BrowserRouter} from 'react-router-dom';
import App from './App.jsx';
import {UiProvider} from './components/ui.jsx';
import './styles.css';

document.documentElement.dataset.theme = localStorage.getItem('painel_theme') || 'light';

createRoot(document.getElementById('root')).render(
  <BrowserRouter>
    <UiProvider>
      <App />
    </UiProvider>
  </BrowserRouter>,
);
