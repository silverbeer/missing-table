/**
 * The cards a match can be shared as (SB-32), which matches get each, and how
 * big each one is. `IgShareModal` offers them; `IgShareCard` draws them.
 */

// Order matters — drives the picker's left-to-right tab order.
export const TEMPLATES = [
  {
    value: 'overlay',
    label: 'Photo Overlay',
    sub: 'Photo full-bleed',
  },
  {
    value: 'split',
    label: 'Brand Split',
    sub: 'Panel + photo',
  },
  {
    value: 'tournament-round',
    label: 'Tournament Round',
    sub: 'Quarter-final / Final',
    tournamentOnly: true,
  },
  // SB-1918: one team's road through a knockout tournament (GA Cup):
  // its group, then each bracket round to the final.
  {
    value: 'team-path',
    label: "Team's Path",
    sub: '4:5 · Knockout road',
    tournamentOnly: true,
    teamCard: 'path',
  },
  {
    value: 'team-path-story',
    label: 'Path Story',
    sub: '9:16 · Knockout road',
    tournamentOnly: true,
    teamCard: 'path',
  },
  {
    value: 'stadium',
    label: 'Stadium',
    sub: 'No photo needed',
  },
  {
    value: 'motw',
    label: 'Match of the Week',
    sub: 'MT weekly pick',
    motwOnly: true,
  },
  {
    value: 'fest',
    label: 'Fest Story',
    sub: '9:16 · Stats',
    festOnly: true,
  },
  {
    value: 'fest-photo',
    label: 'Fest Photo',
    sub: '9:16 · Your photo',
    festOnly: true,
    wantsPhoto: true,
  },
  {
    value: 'fest-post',
    label: 'Fest Post',
    sub: 'Square · Feed',
    festOnly: true,
  },
  // SB-1917: one team's whole Fest, as a preview, a running record or a
  // recap depending on how many of its matches are final.
  {
    value: 'fest-schedule',
    label: 'Schedule Post',
    sub: '4:5 · Team schedule',
    festOnly: true,
    teamCard: 'schedule',
  },
  {
    value: 'fest-schedule-story',
    label: 'Schedule Story',
    sub: '9:16 · Team schedule',
    festOnly: true,
    teamCard: 'schedule',
  },
  // SB-1930: the tournament Match of the Day. Like MOTW, only for the match
  // that actually is the pick.
  {
    value: 'fest-motd',
    label: 'Match of the Day',
    sub: '9:16 · Daily pick',
    festOnly: true,
    motdOnly: true,
  },
];

// Cards about one team rather than this match: which kind each template is.
export const TEAM_CARD_KIND = Object.fromEntries(
  TEMPLATES.filter(t => t.teamCard).map(t => [t.value, t.teamCard])
);

export const FEST_TEMPLATES = new Set(
  TEMPLATES.filter(t => t.festOnly).map(t => t.value)
);

// Templates drawing inline SVG, which html2canvas leaves out (SB-1916).
export const SVG_TEMPLATES = new Set([
  ...FEST_TEMPLATES,
  ...TEMPLATES.filter(t => t.teamCard === 'path').map(t => t.value),
]);

// Every template is Instagram's square post size except the Fest Story,
// which is a 9:16 Story (SB-1883).
const CARD_SIZES = {
  fest: { width: 1080, height: 1920 },
  'fest-photo': { width: 1080, height: 1920 },
  'fest-schedule': { width: 1080, height: 1350 },
  'fest-schedule-story': { width: 1080, height: 1920 },
  'team-path': { width: 1080, height: 1350 },
  'team-path-story': { width: 1080, height: 1920 },
  'fest-motd': { width: 1080, height: 1920 },
};
const SQUARE = { width: 1080, height: 1080 };
const SHAPES = { 1080: 'square', 1350: 'portrait', 1920: 'story' };

/** { width, height, shape } of a template's card, in real pixels. */
export const cardSizeOf = template => {
  const size = CARD_SIZES[template] || SQUARE;
  return { ...size, shape: SHAPES[size.height] };
};
