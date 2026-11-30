import { describe, it, expect, vi, afterEach } from 'vitest';
import {
  OPEN_NOTIFICATION_SETTINGS,
  openNotificationSettings,
  scrollToNotificationsCard,
} from '@/utils/notificationSettings';

afterEach(() => {
  document.body.innerHTML = '';
});

describe('notificationSettings (SB-1921)', () => {
  it('openNotificationSettings fires the app-wide event', () => {
    const heard = vi.fn();
    window.addEventListener(OPEN_NOTIFICATION_SETTINGS, heard);
    openNotificationSettings();
    expect(heard).toHaveBeenCalledTimes(1);
    window.removeEventListener(OPEN_NOTIFICATION_SETTINGS, heard);
  });

  it('scrolls to the card once it renders', async () => {
    const scroll = vi.fn();
    setTimeout(() => {
      const card = document.createElement('section');
      card.dataset.testid = 'notifications-card';
      card.scrollIntoView = scroll;
      document.body.appendChild(card);
    }, 150);
    expect(await scrollToNotificationsCard()).toBe(true);
    expect(scroll).toHaveBeenCalledTimes(1);
  });

  it('gives up when the card never appears', async () => {
    expect(await scrollToNotificationsCard({ timeoutMs: 150 })).toBe(false);
  });
});
