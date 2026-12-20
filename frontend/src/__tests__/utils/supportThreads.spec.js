import { describe, expect, it } from 'vitest';
import {
  caseNumber,
  shortTimeAgo,
  threadParticipant,
  threadStatus,
} from '@/utils/supportThreads';

describe('support threads', () => {
  it('reads a case number however it is typed', () => {
    expect(['42', 'mt-42', ' MT-42 '].map(caseNumber)).toEqual(
      Array(3).fill('MT-42')
    );
    expect(caseNumber('')).toBe('');
  });

  it('says how long ago, and nothing when nobody knows', () => {
    const now = Date.parse('2026-12-20T12:00:00Z');
    expect(shortTimeAgo('2026-12-20T11:59:30Z', now)).toBe('just now');
    expect(shortTimeAgo('2026-12-20T11:55:00Z', now)).toBe('5m ago');
    expect(shortTimeAgo('2026-12-20T09:00:00Z', now)).toBe('3h ago');
    expect(shortTimeAgo('2026-12-18T12:00:00Z', now)).toBe('2d ago');
    expect(shortTimeAgo(null, now)).toBe('');
  });

  it('names the person and the status', () => {
    expect(threadParticipant({ participant_email: 'a@b' })).toBe('a@b');
    expect(
      threadParticipant({ participant_name: 'Ann', participant_email: 'a@b' })
    ).toBe('Ann <a@b>');
    expect(threadStatus('awaiting_user').label).toBe('Awaiting user');
    expect(threadStatus('odd')).toEqual({ label: 'odd', tone: 'neutral' });
  });
});
