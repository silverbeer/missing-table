const colours = require('./design/colours.json');

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        sans: [
          'Inter',
          'ui-sans-serif',
          'system-ui',
          '-apple-system',
          'sans-serif',
        ],
      },
      // The scale, with what each is for: src/style.css (SB-900).
      zIndex: {
        sticky: 'var(--z-sticky)',
        nav: 'var(--z-nav)',
        banner: 'var(--z-banner)',
        overlay: 'var(--z-overlay)',
        'overlay-top': 'var(--z-overlay-top)',
        toast: 'var(--z-toast)',
      },
      colors: {
        // Values: design/colours.json (SB-2227). Brand 500 is MT's navy and
        // accent 400 its amber; accent 600 is the amber for text on white.
        brand: colours.brand,
        accent: colours.accent,
        // Semantic tokens (SB-146) — flip with .dark via CSS vars in src/colours.css.
        surface: {
          DEFAULT: 'rgb(var(--color-surface) / <alpha-value>)',
          alt: 'rgb(var(--color-surface-alt) / <alpha-value>)',
        },
        card: 'rgb(var(--color-card) / <alpha-value>)',
        fg: {
          DEFAULT: 'rgb(var(--color-fg) / <alpha-value>)',
          muted: 'rgb(var(--color-fg-muted) / <alpha-value>)',
        },
        line: 'rgb(var(--color-line) / <alpha-value>)',
        success: 'rgb(var(--color-success) / <alpha-value>)',
        warning: 'rgb(var(--color-warning) / <alpha-value>)',
        danger: {
          DEFAULT: 'rgb(var(--color-danger) / <alpha-value>)',
          // Behind white text, so the same in both modes.
          solid: 'rgb(var(--color-danger-solid) / <alpha-value>)',
        },
      },
      // Tailwind's preflight paints every borderless `border-*` utility with
      // borderColor.DEFAULT, which ships as gray-200. That never flips, so
      // ~400 bare `border-b`s across the app glared #E5E7EB in dark mode —
      // 13.9:1 on the dark card, brighter than the body text (SB-1008).
      // Pointing the default at the token fixes all of them at once.
      borderColor: {
        DEFAULT: 'rgb(var(--color-line) / <alpha-value>)',
      },
    },
  },
  plugins: [require('@tailwindcss/forms')],
};
