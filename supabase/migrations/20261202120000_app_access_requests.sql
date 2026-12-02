-- SB-1957: asking for the Android app and the iPhone beta.
--
-- 1. The public Request Invite form gains "Get the Android app" beside the
--    iPhone beta (SB-1311). An invitation made from such a request carries
--    android_user, and signing up with it sets user_profiles.android_user
--    (SB-1460), so the "Install the Android app" link simply appears.
-- 2. A signed-in user asks from their profile: one row per request, which an
--    admin approves or declines. Approving Android sets android_user;
--    approving the iPhone beta adds the user to the TestFlight external group
--    (SB-1314) and records the outcome here, as invitations do.
--
-- Purely additive. Service role only: the backend reads and writes these rows
-- for the user, so RLS is on with no policies.

ALTER TABLE public.invite_requests
    ADD COLUMN IF NOT EXISTS wants_android boolean NOT NULL DEFAULT false;
COMMENT ON COLUMN public.invite_requests.wants_android IS
    'Requester ticked "Get the Android app" on the Request Invite form (SB-1957).';

ALTER TABLE public.invitations
    ADD COLUMN IF NOT EXISTS android_user boolean NOT NULL DEFAULT false;
COMMENT ON COLUMN public.invitations.android_user IS
    'Signing up with this invite marks the account an Android user (SB-1957).';

CREATE TABLE IF NOT EXISTS public.app_access_requests (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id               uuid NOT NULL REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    platform              text NOT NULL CHECK (platform IN ('android', 'ios')),
    status                text NOT NULL DEFAULT 'pending'
                              CHECK (status IN ('pending', 'approved', 'declined')),
    note                  text,
    testflight_email      text,
    testflight_status     text,
    testflight_error      text,
    testflight_tester_id  text,
    reviewed_by           uuid REFERENCES auth.users(id) ON DELETE SET NULL,
    reviewed_at           timestamptz,
    admin_notes           text,
    created_at            timestamptz NOT NULL DEFAULT now(),
    updated_at            timestamptz NOT NULL DEFAULT now()
);

-- One open request per user and platform; a declined one may be asked again.
CREATE UNIQUE INDEX IF NOT EXISTS app_access_one_pending
    ON public.app_access_requests (user_id, platform)
    WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_app_access_user ON public.app_access_requests (user_id);
CREATE INDEX IF NOT EXISTS idx_app_access_status ON public.app_access_requests (status, created_at);

CREATE OR REPLACE FUNCTION public.update_app_access_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trigger_update_app_access_updated_at ON public.app_access_requests;
CREATE TRIGGER trigger_update_app_access_updated_at
    BEFORE UPDATE ON public.app_access_requests
    FOR EACH ROW
    EXECUTE FUNCTION public.update_app_access_updated_at();

ALTER TABLE public.app_access_requests ENABLE ROW LEVEL SECURITY;

COMMENT ON TABLE public.app_access_requests IS
    'SB-1957: a signed-in user asking for the Android app or the iPhone beta; an admin decides.';
