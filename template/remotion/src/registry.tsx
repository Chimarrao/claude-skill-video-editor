import React from 'react';
import {Actor} from './timeline';
import {Graph} from './pieces/Graph';
import {WebPage} from './pieces/WebPage';
import {Gallery} from './pieces/Gallery';
import {Screen} from './pieces/Screen';
import {Versus} from './pieces/Versus';
import {Pages} from './pieces/Pages';
import {Bars} from './pieces/Bars';
import {Impact} from './pieces/Impact';
import {ShortList} from './pieces/ShortList';
import {Broll} from './pieces/Broll';
import {VideoThumb} from './pieces/VideoThumb';

const Nothing: React.FC<{a: Actor; t: number}> = () => null;
export function pieceFor(a: Actor): React.FC<{a: Actor; t: number}> {
  switch (a.type) {
    case 'graph':
      return Graph;
    case 'webpage':
      return WebPage;
    case 'gallery':
      return Gallery;
    case 'screen':
      return Screen;
    case 'comparison':
      return Versus;
    case 'pages':
      return Pages;
    case 'bars':
      return Bars;
    case 'impact':
      return Impact;
    case 'shortlist':
      return ShortList;
    case 'broll':
      return Broll;
    case 'videothumb':
      return VideoThumb;
    default:
      return Nothing;
  }
}
