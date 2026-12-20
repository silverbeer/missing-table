/**
 * Writes the CSS, Kotlin and Swift colours from design/colours.json (SB-2227).
 *
 *   npm run colours:build      write the files
 *   ... --check                fail when one does not match (CI, `npm run colours`)
 *
 * The CSS also gives Tailwind its names for them. The Kotlin and Swift files are
 * copied into the app repos, so never edit them there.
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SOURCE = 'design/colours.json';
const NOTICE = `Generated from missing-table's frontend/${SOURCE}. Do not edit: change that file and run \`npm run colours:build\`.`;

const channels = hex =>
  [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16)).join(' ');
const digits = hex => hex.slice(1).toUpperCase();
const camel = name => name.replace(/-(\w)/g, (_, c) => c.toUpperCase());

// Tailwind's names for the colours. `reference` keeps Tailwind from writing the
// semantic ones out as variables: those names already hold the channels below.
const theme = ({ brand, accent, semantic }) => {
  const ramp = (name, shades) =>
    Object.entries(shades)
      .map(([shade, hex]) => `  --color-${name}-${shade}: ${hex};\n`)
      .join('');
  const tokens = Object.keys(semantic)
    .map(name => `  --color-${name}: rgb(var(--color-${name}));\n`)
    .join('');
  return (
    `@theme static inline {\n${ramp('brand', brand)}${ramp('accent', accent)}}\n\n` +
    `@theme inline reference {\n${tokens}}\n`
  );
};

const css = colours => {
  const { semantic } = colours;
  const vars = mode =>
    Object.entries(semantic)
      .map(([name, c]) => `  --color-${name}: ${channels(c[mode])};\n`)
      .join('');
  return (
    `/* ${NOTICE}\n   Space-separated, so Tailwind's opacity modifiers work. */\n` +
    `:root {\n${vars('light')}}\n\n.dark {\n${vars('dark')}}\n\n${theme(colours)}`
  );
};

const kotlin = ({ brand, accent, semantic }) => {
  const value = (name, hex) => `    val ${name} = Color(0xFF${digits(hex)})\n`;
  const ramp = (letter, shades) =>
    Object.entries(shades)
      .map(([shade, hex]) => value(letter + shade, hex))
      .join('');
  const mode = key =>
    Object.entries(semantic)
      .map(([name, c]) => `    /** ${c.use}. */\n${value(camel(name), c[key])}`)
      .join('');
  return `// ${NOTICE}
package com.missingtable.scorer.ui.theme

import androidx.compose.ui.graphics.Color

object MtBrand {
${ramp('B', brand)}}

object MtAccent {
${ramp('A', accent)}}

object MtLight {
${mode('light')}}

object MtDark {
${mode('dark')}}
`;
};

const swift = ({ brand, accent, semantic }) => {
  const ramp = (prefix, shades) =>
    Object.entries(shades)
      .map(
        ([shade, hex]) =>
          `    static let ${prefix}${shade} = Color(uiColor: mtColour(0x${digits(hex)}))\n`
      )
      .join('');
  const both = Object.entries(semantic)
    .map(
      ([name, { use, light, dark }]) =>
        `    /// ${use}.\n    static let mt${camel(`-${name}`)} = mtColour(light: 0x${digits(light)}, dark: 0x${digits(dark)})\n`
    )
    .join('');
  return `// ${NOTICE}
import SwiftUI
import UIKit

extension Color {
${ramp('mtBrand', brand)}
${ramp('mtAccent', accent)}
${both}}

private func mtColour(_ rgb: UInt32) -> UIColor {
    UIColor(
        red: CGFloat((rgb >> 16) & 0xFF) / 255,
        green: CGFloat((rgb >> 8) & 0xFF) / 255,
        blue: CGFloat(rgb & 0xFF) / 255,
        alpha: 1
    )
}

/// Follows light and dark mode.
private func mtColour(light: UInt32, dark: UInt32) -> Color {
    Color(uiColor: UIColor { mtColour($0.userInterfaceStyle == .dark ? dark : light) })
}
`;
};

/** Every generated file and what it should contain. */
export const outputs = colours => ({
  'src/colours.css': css(colours),
  'design/MtColours.kt': kotlin(colours),
  'design/MtColours.swift': swift(colours),
});

/** The files that do not hold what `colours` says. */
export const stale = (colours, read) =>
  Object.entries(outputs(colours))
    .filter(([file, text]) => read(file) !== text)
    .map(([file]) => file);

const read = file => {
  try {
    return readFileSync(join(ROOT, file), 'utf8');
  } catch {
    return null;
  }
};

const main = args => {
  const colours = JSON.parse(read(SOURCE));
  const old = stale(colours, read);
  if (args[0] !== '--check') {
    for (const file of old)
      writeFileSync(join(ROOT, file), outputs(colours)[file]);
    console.log(old.length ? `Wrote ${old.join(', ')}` : 'Nothing to change.');
    return 0;
  }
  if (!old.length) return 0;
  console.error(
    `These do not match ${SOURCE}:\n  ${old.join('\n  ')}` +
      `\nChange a colour in ${SOURCE} only, then run: npm run colours:build`
  );
  return 1;
};

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  process.exitCode = main(process.argv.slice(2));
}
