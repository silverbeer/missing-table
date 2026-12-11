import { describe, it, expect } from 'vitest';
import {
  RENDERABLE_TEMPLATES,
  backgroundImageUrls,
  preloadImage,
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
      goal: null,
      through: null,
    });
  });

  it("defaults mode to the card's own and side to home", () => {
    expect(parseRenderQuery('?match=7&template=fest')).toEqual({
      matchId: 7,
      template: 'fest',
      mode: null,
      side: 'home',
      goal: null,
      through: null,
    });
  });

  it('reads the goal of a goal Story (SB-2097)', () => {
    expect(
      parseRenderQuery('?match=7&template=fest&mode=result&goal=88').goal
    ).toBe(88);
    expect(parseRenderQuery('?match=7&template=fest&goal=0').error).toBe(
      'bad-goal'
    );
    expect(parseRenderQuery('?match=7&template=fest&goal=x').error).toBe(
      'bad-goal'
    );
  });

  it('reads the day a conference table stands after (SB-2112)', () => {
    expect(
      parseRenderQuery(
        '?match=7&template=fest-conference-story&through=2026-12-05'
      ).through
    ).toBe('2026-12-05');
    expect(
      parseRenderQuery('?match=7&template=fest&through=Saturday').error
    ).toBe('bad-through');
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

  it('finds every background image URL in the card, skipping data URIs', () => {
    const root = document.createElement('div');
    const a = document.createElement('div');
    const b = document.createElement('div');
    root.append(a, b);
    const bg = new Map([
      [root, 'url("https://x/logo-a.png")'],
      [a, "url('https://x/logo-b.png'), linear-gradient(red, blue)"],
      [b, 'url(data:image/png;base64,AAA)'],
    ]);
    const urls = backgroundImageUrls(root, el => ({
      backgroundImage: bg.get(el) || 'none',
    }));
    expect(urls).toEqual(['https://x/logo-a.png', 'https://x/logo-b.png']);
    expect(backgroundImageUrls(null)).toEqual([]);
  });

  it('preloading settles on load and on error', async () => {
    class Img {
      set src(url) {
        setTimeout(() =>
          url.includes('bad') ? this.onerror() : this.onload()
        );
      }
    }
    await expect(preloadImage('https://x/ok.png', Img)).resolves.toBe(true);
    await expect(preloadImage('https://x/bad.png', Img)).resolves.toBe(false);
  });
});
