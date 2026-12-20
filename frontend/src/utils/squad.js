/**
 * A pasted squad list (SB-2254): one player per line, "7" or
 * "7, Smith, Gabe". `unread` holds the lines that are not a shirt number from
 * 1 to 99, or that repeat one: nothing is dropped without a word.
 */
export function parseSquadList(text) {
  const players = [];
  const unread = [];
  for (const line of text.split('\n').map(l => l.trim())) {
    if (!line) continue;
    const [number, last, first] = line.split(',').map(part => part.trim());
    const shirt = /^\d{1,2}$/.test(number) ? Number(number) : 0;
    if (!shirt || players.some(p => p.jersey_number === shirt)) {
      unread.push(line);
      continue;
    }
    players.push({
      jersey_number: shirt,
      ...(last && { last_name: last }),
      ...(first && { first_name: first }),
    });
  }
  return { players, unread };
}
