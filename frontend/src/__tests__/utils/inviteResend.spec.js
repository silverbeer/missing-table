import { describe, expect, it } from 'vitest';
import {
  canResendInvite,
  inviteStatusClass,
  resendConfirmText,
  resendLabel,
} from '@/utils/inviteResend';

const invite = { email: 'pat@gmail.com', status: 'pending' };

describe('inviteResend (SB-1962)', () => {
  it('offers Resend on pending, expired and cancelled invites with an email', () => {
    expect(canResendInvite(invite)).toBe(true);
    expect(canResendInvite({ ...invite, status: 'expired' })).toBe(true);
    expect(canResendInvite({ ...invite, status: 'cancelled' })).toBe(true);
  });

  it('never on a used invite, one with no email, or none at all', () => {
    expect(canResendInvite({ ...invite, status: 'used' })).toBe(false);
    expect(canResendInvite({ ...invite, email: null })).toBe(false);
    expect(canResendInvite(null)).toBe(false);
  });

  it('says when a resend reopens the code', () => {
    expect(resendLabel(invite)).toBe('Resend');
    expect(resendLabel({ ...invite, status: 'cancelled' })).toBe(
      'Reopen & resend'
    );
    expect(resendConfirmText({ ...invite, status: 'expired' })).toMatch(
      /Reopen this expired invite for 30 days/
    );
    expect(resendConfirmText(invite)).toBe(
      'Resend the invite email to pat@gmail.com?'
    );
  });

  it('shows cancelled apart from expired', () => {
    expect(inviteStatusClass('cancelled')).not.toBe(
      inviteStatusClass('expired')
    );
  });
});
