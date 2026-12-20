import { describe, expect, it } from 'vitest';
import {
  parsePositions,
  playerPhotos,
  profilePhoto,
  socialLinks,
} from '@/utils/playerProfile';
import { initials } from '@/utils/initials';
import { isEmail } from '@/utils/email';

describe('player profile facts', () => {
  it.each([
    [['GK'], ['GK']],
    ['["ST","LW"]', ['ST', 'LW']],
    ['ST', []],
    ['"ST"', []],
    [null, []],
  ])('positions from %j', (stored, list) =>
    expect(parsePositions(stored)).toEqual(list)
  );

  it('the chosen photo, else the first there is', () => {
    const photos = { photo_2_url: 'b', photo_3_url: 'c' };
    expect(playerPhotos(photos)).toEqual(['b', 'c']);
    expect(profilePhoto({ ...photos, profile_photo_slot: 3 })).toBe('c');
    expect(profilePhoto({ ...photos, profile_photo_slot: 1 })).toBe('b');
    expect(profilePhoto({})).toBeNull();
    expect(profilePhoto(null)).toBeNull();
  });

  it('links only to the networks given', () => {
    expect(
      socialLinks({ instagram_handle: 'sam', snapchat_handle: '' })
    ).toEqual([
      {
        name: 'instagram',
        label: 'Instagram',
        handle: 'sam',
        href: 'https://instagram.com/sam',
      },
    ]);
    expect(socialLinks(null)).toEqual([]);
  });
});

it.each([
  ['Ada Lovelace', 'AL'],
  ['tom', 'T'],
  ['Ana  de la Cruz', 'AD'],
  [null, '?'],
])('initials of %j', (name, letters) => expect(initials(name)).toBe(letters));

it.each([
  ['a@b.co', true],
  ['a@b', false],
  ['a b@c.co', false],
])('%s is an email: %s', (value, ok) => expect(isEmail(value)).toBe(ok));
