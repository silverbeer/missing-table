/**
 * "Notification settings" links from anywhere in the app (SB-1921).
 *
 * A component several levels down (the match page, the tournament page)
 * fires this event; App opens the Profile tab (`/profile`, a router push, so
 * Back returns) and scrolls to the Notifications card, where push permission
 * and per-event preferences live. The scroll is why this is an event and not
 * a plain link: the card renders a beat after the tab does.
 */
export const OPEN_NOTIFICATION_SETTINGS = 'mt:open-notification-settings';

export function openNotificationSettings() {
  window.dispatchEvent(new CustomEvent(OPEN_NOTIFICATION_SETTINGS));
}

/**
 * Scroll the Notifications card into view once it renders. The Profile tab
 * mounts on the next render, so this waits for it, up to `timeoutMs`.
 */
export function scrollToNotificationsCard({ timeoutMs = 3000 } = {}) {
  const started = Date.now();
  return new Promise(resolve => {
    const look = () => {
      const card = document.querySelector('[data-testid="notifications-card"]');
      if (card) {
        card.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
        resolve(true);
      } else if (Date.now() - started >= timeoutMs) {
        resolve(false);
      } else {
        setTimeout(look, 100);
      }
    };
    look();
  });
}
