import {staticFile} from 'remotion';
import index from '../data/images.json';

const IDX = index as Record<string, string>;
/** Nome lógico (como no plan.py/scenes.json) -> URL da imagem em public/img. */
export const img = (name: string | null | undefined): string => {
  if (!name) return '';
  const f = IDX[name];
  if (!f) throw new Error('imagem desconhecida: ' + name);
  return staticFile('img/' + f);
};
