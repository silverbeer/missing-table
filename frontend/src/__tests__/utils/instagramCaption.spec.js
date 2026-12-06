import { describe, it, expect } from 'vitest';
import { finalCaption, parseHashtags } from '@/utils/instagramCaption';

describe('parseHashtags (SB-2038)', () => {
  it('splits on spaces and commas, # optional, dedupes case-insensitively', () => {
    expect(parseHashtags('#ifa, MLSNext  ifa #mlsnext')).toEqual({
      tags: ['ifa', 'MLSNext'],
      error: null,
    });
  });
  it('empty is no hashtags', () => {
    expect(parseHashtags('')).toEqual({ tags: [], error: null });
  });
  it('rejects what the backend rejects', () => {
    expect(parseHashtags('#mls-next').error).toMatch('letters, digits');
  });
  it('caps at the max', () => {
    expect(parseHashtags('a b c', 2).error).toBe('At most 2 hashtags.');
  });
});

describe('finalCaption', () => {
  const draft = { caption: '⚽ IFA 3–1 Oakwood', mentions: [] };
  it('appends the hashtags after a blank line', () => {
    expect(finalCaption(draft, ['ifa', 'missingtable'])).toBe(
      '⚽ IFA 3–1 Oakwood\n\n#ifa #missingtable'
    );
  });
  it('no hashtags leaves the caption alone', () => {
    expect(finalCaption(draft, [])).toBe('⚽ IFA 3–1 Oakwood');
  });
  it('mentions, only when the draft carries them, come first', () => {
    expect(
      finalCaption({ ...draft, mentions: ['ifanewengland'] }, ['ifa'])
    ).toBe('⚽ IFA 3–1 Oakwood\n\n@ifanewengland\n#ifa');
  });
});
