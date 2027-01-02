// Colors are CSS variables (see src/index.css), so one class works in the light and dark theme.
const token = name => `rgb(var(--${name}) / <alpha-value>)`

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['"Public Sans Variable"', 'system-ui', 'sans-serif'] },
      colors: {
        page: token('page'),
        panel: token('panel'),
        sunken: token('sunken'),
        line: token('line'),
        ink: token('ink'),
        soft: token('soft'),
        accent: { DEFAULT: token('accent'), ink: token('accent-ink') },
        rail: { DEFAULT: token('rail'), ink: token('rail-ink'), soft: token('rail-soft'), active: token('rail-active') },
        // Text and marks that carry a result. Always paired with a word or an icon.
        pass: { DEFAULT: token('pass'), mark: token('pass-mark') },
        warn: { DEFAULT: token('warn'), mark: token('warn-mark') },
        fail: { DEFAULT: token('fail'), mark: token('fail-mark') },
        skip: { DEFAULT: token('soft'), mark: token('skip-mark') },
      },
      maxWidth: { prose: '68ch' },
    },
  },
  plugins: [],
}
