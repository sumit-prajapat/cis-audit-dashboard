/** Theme choice: "system", "light" or "dark". Only the two explicit choices are stored. */
const media = window.matchMedia('(prefers-color-scheme: dark)')

export const themeChoice = () => localStorage.getItem('theme') || 'system'

function apply() {
  const choice = themeChoice()
  document.documentElement.dataset.theme = choice === 'system' ? (media.matches ? 'dark' : 'light') : choice
}

export function setTheme(choice) {
  if (choice === 'system') localStorage.removeItem('theme')
  else localStorage.setItem('theme', choice)
  apply()
}

if (!['light', 'dark'].includes(localStorage.getItem('theme'))) localStorage.removeItem('theme')
apply()
media.addEventListener('change', apply)
