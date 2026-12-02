-- SB-1962: a cancelled invitation says so.
--
-- Cancelling an invite (DELETE /api/invites/{id}) used to write
-- status = 'expired', so a cancel and a timeout looked identical in Admin ->
-- Invites. On 2026-11-28 the nightly journey suite's cleanup cancelled three
-- real invites a day after they were sent, and they read as "expired".
--
-- Purely additive: widens the CHECK. Existing rows keep their status; past
-- cancels stay 'expired' because nothing recorded which ones they were.

ALTER TABLE public.invitations
    DROP CONSTRAINT IF EXISTS invitations_status_check;
ALTER TABLE public.invitations
    ADD CONSTRAINT invitations_status_check
    CHECK (status::text = ANY (ARRAY['pending', 'used', 'expired', 'cancelled']::text[]));
