import { describe, it, expect } from 'vitest';
import {
  RENDERABLE_TEMPLATES,
  imagesSettled,
  isRenderPath,
  parseRenderQuery,
} from '@/utils/renderCard';

describe('renderCard (SB-2006)', () => {
  it('matches only the render path', () => {
    expect(isRenderPath('/render/card')).toBe(true);
    expect(isRenderPath('/render/card/')).toBe(true);
    expect(isRenderPath('/render/cards')).toBe(false);
    expect(isRenderPath('/')).toBe(false);
    expect(isRenderPath(undefined)).toBe(false);
  });

  it('parses a full query', () => {
    expect(
      parseRenderQuery('?match=501&template=fest-post&mode=result&side=away')
    ).toEqual({
      matchId: 501,
      template: 'fest-post',
      mode: 'result',
      side: 'away',
    });
  });

  it("defaults mode to the card's own and side to home", () => {
    expect(parseRenderQuery('?match=7&template=fest')).toEqual({
      matchId: 7,
      template: 'fest',
      mode: null,
      side: 'home',
    });
  });

  it('names the first bad field', () => {
    expect(parseRenderQuery('?template=fest').error).toBe('bad-match');
    expect(parseRenderQuery('?match=0&template=fest').error).toBe('bad-match');
    expect(parseRenderQuery('?match=1.5&template=fest').error).toBe(
      'bad-match'
    );
    expect(parseRenderQuery('?match=1&template=overlay').error).toBe(
      'bad-template'
    );
    expect(parseRenderQuery('?match=1&template=fest&mode=x').error).toBe(
      'bad-mode'
    );
    expect(parseRenderQuery('?match=1&template=fest&side=x').error).toBe(
      'bad-side'
    );
  });

  it('leaves out templates that need a hand-picked photo or blurb', () => {
    expect(RENDERABLE_TEMPLATES).not.toContain('fest-photo');
    expect(RENDERABLE_TEMPLATES).not.toContain('overlay');
    expect(RENDERABLE_TEMPLATES).not.toContain('motw');
  });

  it('images are settled only when every one is complete', () => {
    const root = document.createElement('div');
    const a = document.createElement('img');
    const b = document.createElement('img');
    root.append(a, b);
    Object.defineProperty(a, 'complete', { value: true });
    Object.defineProperty(b, 'complete', { value: false, configurable: true });
    expect(imagesSettled(root)).toBe(false);
    Object.defineProperty(b, 'complete', { value: true });
    expect(imagesSettled(root)).toBe(true);
    expect(imagesSettled(null)).toBe(false);
  });
});
