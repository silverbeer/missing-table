import { describe, expect, it } from 'vitest';
import {
  deliverySummary,
  eventsSummary,
  inEventOrder,
  timeAgo,
} from '@/utils/channelText';

const EVENTS = [
  { id: 'kickoff', label: 'Kick-off' },
  { id: 'goal', label: 'Goals' },
];
const NOW = Date.parse('2026-12-20T12:00:00Z');

describe('eventsSummary', () => {
  it('tells every event (null) from none ([])', () => {
    expect(eventsSummary(null, EVENTS)).toBe('Every match event');
    expect(eventsSummary(undefined, EVENTS)).toBe('Every match event');
    expect(eventsSummary([], EVENTS)).toMatch(/^Nothing/);
  });

  it("uses the server's order and words, and keeps an event it doesn't know", () => {
    expect(eventsSummary(['new', 'goal', 'kickoff'], EVENTS)).toBe(
      'Kick-off, Goals, new'
    );
  });

  it('does not reorder the list it was given', () => {
    const ticked = ['goal', 'kickoff'];
    inEventOrder(ticked, EVENTS);
    expect(ticked).toEqual(['goal', 'kickoff']);
  });
});

describe('timeAgo', () => {
  it('picks the largest unit that fits', () => {
    expect(timeAgo('2026-12-20T11:59:40Z', NOW)).toBe('just now');
    expect(timeAgo('2026-12-20T11:55:00Z', NOW)).toBe('5 minutes ago');
    expect(timeAgo('2026-12-20T09:00:00Z', NOW)).toBe('3 hours ago');
    expect(timeAgo('2026-12-19T12:00:00Z', NOW)).toBe('yesterday');
    expect(timeAgo('nonsense', NOW)).toBe('');
  });
});

describe('deliverySummary', () => {
  const at = '2026-12-20T11:55:00Z';
  it('tells unknown history from nothing posted', () => {
    expect(deliverySummary({ last_delivery_known: false })).toBe(
      'Delivery history unavailable'
    );
    expect(
      deliverySummary({ last_delivery_known: true, last_delivery: null })
    ).toBe('Nothing posted yet');
  });

  it('says how the last post went', () => {
    const say = last_delivery =>
      deliverySummary({ last_delivery_known: true, last_delivery }, NOW);
    expect(say({ status: 'sent', at })).toBe('Posted 5 minutes ago');
    expect(say({ status: 'pending', at })).toBe('Sending 5 minutes ago');
    expect(say({ status: 'failed', at, error: 'HTTP 404' })).toBe(
      'Failed 5 minutes ago: HTTP 404'
    );
  });
});
