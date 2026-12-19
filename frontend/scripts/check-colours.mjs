/**
 * Fails when a file gains a hard-coded colour (SB-2226).
 *
 * The design tokens (`bg-card`, `text-fg`, `text-danger`, ...) follow dark mode;
 * a literal colour does not. What was already there is counted per file in
 * colour-baseline.json, and a file may not go above its count.
 *
 *   npm run colours              check every file (CI)
 *   npm run colours -- --list F  show what is counted in file F
 *   ... --staged F...            check, and record lower counts for these files
 *                                (pre-commit). It never raises a count.
 */
import { execFileSync } from 'node:child_process';
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const BASELINE = join(ROOT, 'colour-baseline.json');

/** Files whose colours are meant to be literal, each with the reason. */
export const EXCEPTIONS = [
  [/^src\/style\.css$/, 'defines the tokens'],
  [
    /^src\/components\/(ig\/|Ig\w+\.vue$|Instagram\w+\.vue$|\w+StoryPost\.vue$|Conference\w+Post\.vue$)/,
    'Instagram cards are pictures: one fixed look, no dark mode',
  ],
  [
    /^src\/(composables\/useIgShare\w+|utils\/(igCapture|renderCard))\.js$/,
    'prepares the Instagram cards',
  ],
  [/^src\/utils\/(clubKit|logoPlate)\.js$/, "works with clubs' own colours"],
  [
    /^src\/components\/profiles\/ColorPalette\.vue$/,
    'the colours a player can choose from',
  ],
  [/^src\/composables\/useTheme\.js$/, "the browser's own toolbar colour"],
];

/** Colours that are right anywhere: Google's logo, on the sign-in button. */
const BRAND_MARKS = new Set(['#4285f4', '#34a853', '#fbbc05', '#ea4335']);

const PALETTE =
  'slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose';
const PREFIX =
  'bg|text|border(?:-[trblxyse])?|ring(?:-offset)?|divide|outline|fill|stroke|from|via|to|shadow|accent|caret|decoration|placeholder';
const PATTERNS = [
  // Hex. Not an HTML entity, and not part of a longer word.
  /(?<![&\w])#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b(?!-)/gi,
  // rgb() and hsl() with numbers. Translucent black is a shadow or a scrim,
  // and works in both modes.
  /\b(?:rgb|hsl)a?\(\s*(?!0[\s,]+0[\s,]+0\s*[,/])[\d.]+[^)]*\)/gi,
  // Tailwind's own palette, and plain white surfaces.
  new RegExp(`(?<![\\w-])(?:${PREFIX})-(?:${PALETTE})-\\d{2,3}\\b`, 'g'),
  /(?<![\w-])(?:bg-white|text-black)\b(?!\/)/g,
  // Named colours in CSS. White text is fine: it sits on a filled background.
  /(?<=(?:color|background|border|outline|fill|stroke)[\w-]*\s*:\s*(?:[^;{}"'`]*\s)?)(?:(?<!(?<![\w-])color\s*:\s*)white|black|red|green|blue|orange|yellow|gray|grey|purple)(?=\s*(?:;|!important))/gi,
];

const blank = text => text.replace(/[^\n]/g, ' ');
/** Comments say things like "#1002", which is not a colour. */
export const stripComments = text =>
  text
    .replace(/<!--[\s\S]*?-->/g, blank)
    .replace(/\/\*[\s\S]*?\*\//g, blank)
    .replace(
      /(^|[\s;{}(),])\/\/[^\n]*/g,
      (all, before) => before + blank(all.slice(before.length))
    );

/** Every hard-coded colour in `text`, as `{ line, text }`. */
export const findColours = text => {
  const source = stripComments(text);
  return PATTERNS.flatMap(pattern =>
    [...source.matchAll(pattern)].map(match => ({
      line: source.slice(0, match.index).split('\n').length,
      text: match[0],
    }))
  )
    .filter(found => !BRAND_MARKS.has(found.text.toLowerCase()))
    .sort((a, b) => a.line - b.line);
};

export const isException = file => EXCEPTIONS.some(([path]) => path.test(file));

/** Files above their recorded count. One that is not recorded has none. */
export const overBaseline = (counts, baseline) =>
  Object.keys(counts).filter(file => counts[file] > (baseline[file] ?? 0));

/**
 * The baseline with the lower counts of `files` taken over, and files that are
 * gone dropped. Nothing is raised or added.
 */
export const lowered = (counts, baseline, files) =>
  Object.fromEntries(
    Object.entries(baseline)
      .map(([file, was]) => [
        file,
        file in counts
          ? files.includes(file)
            ? Math.min(was, counts[file])
            : was
          : 0,
      ])
      .filter(([, count]) => count > 0)
  );

const sourceFiles = () =>
  readdirSync(join(ROOT, 'src'), { recursive: true, withFileTypes: true })
    .filter(e => e.isFile() && /\.(vue|js|css)$/.test(e.name))
    .map(e => relative(ROOT, join(e.parentPath, e.name)).split(sep).join('/'))
    .filter(f => !f.startsWith('src/__tests__/') && !isException(f))
    .sort();

const main = args => {
  const read = file => findColours(readFileSync(join(ROOT, file), 'utf8'));
  if (args[0] === '--list') {
    for (const f of read(args[1]))
      console.log(`${args[1]}:${f.line}  ${f.text}`);
    return 0;
  }

  const found = Object.fromEntries(sourceFiles().map(f => [f, read(f)]));
  const counts = Object.fromEntries(
    Object.entries(found).map(([file, list]) => [file, list.length])
  );
  const baseline = JSON.parse(readFileSync(BASELINE, 'utf8'));
  const total = Object.values(counts).reduce((a, b) => a + b, 0);

  const over = overBaseline(counts, baseline);
  if (!over.length) {
    if (args[0] === '--staged') {
      const files = args
        .slice(1)
        .map(f => relative(ROOT, resolve(f)).split(sep).join('/'));
      const next =
        JSON.stringify(lowered(counts, baseline, files), null, 2) + '\n';
      if (next !== readFileSync(BASELINE, 'utf8')) {
        writeFileSync(BASELINE, next);
        execFileSync('git', ['add', BASELINE]);
      }
    }
    console.log(`Hard-coded colours: ${total}, none new.`);
    return 0;
  }
  for (const file of over) {
    console.error(
      `\n${file}: ${counts[file]} hard-coded colours, ${baseline[file] ?? 0} allowed`
    );
    for (const f of found[file])
      console.error(`  ${file}:${f.line}  ${f.text}`);
  }
  console.error(
    '\nUse a token instead (bg-card, text-fg, border-line, text-danger, ...).' +
      '\nThey are listed in docs/02-development/web-components.md, under Colours.'
  );
  return 1;
};

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  process.exitCode = main(process.argv.slice(2));
}
