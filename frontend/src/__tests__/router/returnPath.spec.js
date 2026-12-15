/**
 * The address kept across sign-in (SB-2169): any page of the app, never
 * another site.
 */
import { describe, it, expect, beforeEach } from 'vitest';
import { createMemoryHistory } from 'vue-router';
import { createAppRouter } from '@/router';
import {
  isAppPath,
  storeReturnPath,
  takeReturnPath,
} from '@/router/returnPath';

const router = createAppRouter(createMemoryHistory());

describe('isAppPath', () => {
  it.each([
    '/',
    '/fixtures?team=5',
    '/tournaments/12?day=2026-12-02',
    '/rating?age=U17&league=Homegrown',
    '/admin',
    '/my-club',
    '/oauth/consent?authorization_id=abc',
  ])('accepts %s', path => {
    expect(isAppPath(router, path)).toBe(true);
  });

  it.each([
    ['another site', 'https://evil.test/'],
    ['protocol-relative', '//evil.test/fixtures'],
    ['backslash', '/\\evil.test'],
    ['no leading slash', 'fixtures'],
    ['not a page of the app', '/ratings-evil?age=U17'],
    ['empty', ''],
    ['missing', null],
  ])('rejects %s', (_, path) => {
    expect(isAppPath(router, path)).toBe(false);
  });
});

describe('takeReturnPath', () => {
  beforeEach(() => window.sessionStorage.clear());

  it('returns a stored page once', () => {
    storeReturnPath('/fixtures?team=5');
    expect(takeReturnPath(router)).toBe('/fixtures?team=5');
    expect(takeReturnPath(router)).toBe(null);
  });

  it('drops a stored address that is not a page of the app', () => {
    storeReturnPath('https://evil.test/');
    expect(takeReturnPath(router)).toBe(null);
    expect(window.sessionStorage.getItem('mt_return_path')).toBe(null);
  });
});
