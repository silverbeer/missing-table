/** "Ada Lovelace" -> "AL"; "?" without a name. */
export const initials = name =>
  (name || '')
    .split(' ')
    .filter(Boolean)
    .map(word => word[0])
    .join('')
    .toUpperCase()
    .slice(0, 2) || '?';
