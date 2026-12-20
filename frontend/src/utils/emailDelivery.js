// Whether an email arrived: invitations (SB-1814) and Support Inbox replies
// (SB-1821).
//
// email_status comes from Resend's delivery webhooks. null means no tracked
// email (no address, an inbound message, or sent before tracking existed) and
// renders nothing: "not tracked" must never read as "not delivered".

const DELIVERIES = {
  sent: { label: 'Sending…', tone: 'neutral' },
  delayed: { label: 'Delayed', tone: 'warning' },
  delivered: { label: 'Delivered', tone: 'success' },
  bounced: { label: 'Bounced', tone: 'danger' },
  failed: { label: 'Failed', tone: 'danger' },
  suppressed: { label: 'Suppressed', tone: 'danger' },
  complained: { label: 'Spam complaint', tone: 'danger' },
};

/**
 * { label, tone, title } for a row carrying email_status (an invite, or an
 * outbound message), or null when there is nothing to show. The title
 * carries the bounce reason when Resend gave one.
 */
export const emailDelivery = row => {
  const delivery = DELIVERIES[row?.email_status];
  if (!delivery) return null;
  const said = `Email ${delivery.label.toLowerCase()}`;
  return {
    ...delivery,
    title: row.email_status_detail
      ? `${said}: ${row.email_status_detail}`
      : said,
  };
};

/** A bounced address is the one thing the admin should act on. */
export const inviteDeliveryHint = invite =>
  invite?.email_status === 'bounced'
    ? 'Check the address before resending'
    : null;
