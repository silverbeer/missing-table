-- =============================================================================
-- Migration: tournament announcement holds several lines (SB-1973)
-- =============================================================================
-- An announcement may now be up to five lines, one message each; the page
-- shows one of them, picked on each page load. Each line is still one line on
-- a phone: at most 160 characters. A single line, as before, is still valid,
-- so existing rows pass the new check unchanged.
--
-- Safe in either order with the SB-1973 code: the old code reads the column
-- as before (it would show every line joined), and the new code writes only
-- what this check allows. Run `migrate prod` before saving a second line.
-- =============================================================================

ALTER TABLE public.tournaments
    DROP CONSTRAINT IF EXISTS tournaments_announcement_check;

ALTER TABLE public.tournaments
    ADD CONSTRAINT tournaments_announcement_check CHECK (
        announcement IS NULL
        OR (
            char_length(btrim(announcement)) >= 1
            AND announcement !~ '[^\n]{161,}'
            AND array_length(string_to_array(announcement, E'\n'), 1) <= 5
        )
    );

COMMENT ON COLUMN public.tournaments.announcement IS
    'Announcement lines (up to 5, each <= 160 chars, newline-separated); one is shown per page load. NULL = none.';
