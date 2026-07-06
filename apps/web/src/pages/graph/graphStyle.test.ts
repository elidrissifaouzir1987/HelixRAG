import { beforeEach, describe, expect, it } from 'vitest';
import {
  GRAPH_COLORS_KEY,
  GRAPH_STYLE_KEY,
  loadGraphColors,
  loadGraphStyle,
  saveGraphColors,
  saveGraphStyle,
} from './graphStyle';

describe('graphStyle (préférence de rendu persistée)', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it('défaut : constellation quand rien n’est stocké', () => {
    expect(loadGraphStyle()).toBe('constellation');
  });

  it('sauvegarde puis recharge le mode obsidian', () => {
    saveGraphStyle('obsidian');
    expect(localStorage.getItem(GRAPH_STYLE_KEY)).toBe('obsidian');
    expect(loadGraphStyle()).toBe('obsidian');
  });

  it('valeur inconnue en storage → repli constellation', () => {
    localStorage.setItem(GRAPH_STYLE_KEY, 'vaporwave');
    expect(loadGraphStyle()).toBe('constellation');
  });

  it('couleur : défaut type, sauvegarde/relecture communauté, repli sur valeur inconnue', () => {
    expect(loadGraphColors()).toBe('kind');
    saveGraphColors('community');
    expect(localStorage.getItem(GRAPH_COLORS_KEY)).toBe('community');
    expect(loadGraphColors()).toBe('community');
    localStorage.setItem(GRAPH_COLORS_KEY, 'arc-en-ciel');
    expect(loadGraphColors()).toBe('kind');
  });
});
