/** What a support thread says in the inbox (SB-35). Pure: no API, no Vue. */

const STATUSES = {
  new: { label: 'New', tone: 'danger' },
  awaiting_admin: { label: 'Awaiting admin', tone: 'warning' },
  awaiting_user: { label: 'Awaiting user', tone: 'info' },
  resolved: { label: 'Resolved', tone: 'neutral' },
  spam: { label: 'Spam', tone: 'neutral' },
};

export const threadStatus = status =>
  STATUSES[status] || { label: status, tone: 'neutral' };

export const threadParticipant = thread =>
  thread.participant_name
    ? `${thread.participant_name} <${thread.participant_email}>`
    : thread.participant_email;

/** "42", "MT-42" and "mt-42" are all MT-42; anything else is left as typed. */
export const caseNumber = text => {
  const raw = (text || '').trim();
  const match = raw.match(/^(?:MT-)?(\d+)$/i);
  return match ? `MT-${match[1]}` : raw;
};

export const shortTimeAgo = (iso, now = Date.now()) => {
  const then = new Date(iso || '').getTime();
  if (Number.isNaN(then)) return '';
  const seconds = Math.round((now - then) / 1000);
  if (seconds < 60) return 'just now';
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86_400) return `${Math.floor(seconds / 3600)}h ago`;
  if (seconds < 604_800) return `${Math.floor(seconds / 86_400)}d ago`;
  return new Date(iso).toLocaleDateString();
};
