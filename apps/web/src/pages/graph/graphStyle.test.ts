import { beforeEach, describe, expect, it } from 'vitest';
import { GRAPH_STYLE_KEY, loadGraphStyle, saveGraphStyle } from './graphStyle';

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
});
