<template>
  <div>
    <div class="bg-card rounded-xl shadow-sm ring-1 ring-line overflow-hidden">
      <div
        class="flex items-center justify-between px-4 sm:px-6 py-3 border-b border-line"
      >
        <span class="text-sm font-semibold text-fg"
          >U14 · Northeast Division</span
        >
        <span
          class="text-xs font-medium text-fg-muted bg-surface-alt rounded-full px-2.5 py-0.5"
          >Sample</span
        >
      </div>
      <div class="overflow-x-auto">
        <table class="min-w-full divide-y divide-line">
          <thead class="bg-brand-500">
            <tr>
              <th
                class="px-2 sm:px-4 md:px-6 py-3 text-left text-xs font-semibold text-slate-300 uppercase tracking-wider"
              >
                #
              </th>
              <th
                class="px-2 sm:px-4 md:px-6 py-3 text-left text-xs font-semibold text-slate-300 uppercase tracking-wider"
              >
                Team
              </th>
              <th
                class="px-2 sm:px-4 md:px-6 py-3 text-center text-xs font-semibold text-slate-300 uppercase tracking-wider"
                title="Games Played"
              >
                GP
              </th>
              <th
                class="px-2 sm:px-4 md:px-6 py-3 text-center text-xs font-semibold text-slate-300 uppercase tracking-wider"
                title="Wins"
              >
                W
              </th>
              <th
                class="px-2 sm:px-4 md:px-6 py-3 text-center text-xs font-semibold text-slate-300 uppercase tracking-wider"
                title="Draws"
              >
                D
              </th>
              <th
                class="px-2 sm:px-4 md:px-6 py-3 text-center text-xs font-semibold text-slate-300 uppercase tracking-wider"
                title="Losses"
              >
                L
              </th>
              <th
                class="hidden md:table-cell px-2 sm:px-4 md:px-6 py-3 text-center text-xs font-semibold text-slate-300 uppercase tracking-wider"
                title="Goal Difference"
              >
                GD
              </th>
              <th
                class="px-2 sm:px-4 md:px-6 py-3 text-center text-xs font-semibold text-brand-200 uppercase tracking-wider"
                title="Points"
              >
                Pts
              </th>
              <th
                class="hidden md:table-cell px-2 sm:px-4 md:px-6 py-3 text-center text-xs font-semibold text-slate-300 uppercase tracking-wider"
                title="Last 5 results"
              >
                Form
              </th>
            </tr>
          </thead>
          <tbody class="bg-card divide-y divide-line">
            <tr
              v-for="(team, index) in sampleStandings"
              :key="team.name"
              class="hover:bg-surface-alt transition-colors"
            >
              <td
                class="px-2 sm:px-4 md:px-6 py-3 whitespace-nowrap text-sm text-fg-muted"
              >
                {{ index + 1 }}
              </td>
              <td
                class="px-2 sm:px-4 md:px-6 py-3 text-xs sm:text-sm font-medium text-fg whitespace-nowrap"
              >
                {{ team.name }}
              </td>
              <td
                class="px-2 sm:px-4 md:px-6 py-3 whitespace-nowrap text-sm text-center text-fg-muted"
              >
                {{ team.wins + team.draws + team.losses }}
              </td>
              <td
                class="px-2 sm:px-4 md:px-6 py-3 whitespace-nowrap text-sm text-center text-fg-muted"
              >
                {{ team.wins }}
              </td>
              <td
                class="px-2 sm:px-4 md:px-6 py-3 whitespace-nowrap text-sm text-center text-fg-muted"
              >
                {{ team.draws }}
              </td>
              <td
                class="px-2 sm:px-4 md:px-6 py-3 whitespace-nowrap text-sm text-center text-fg-muted"
              >
                {{ team.losses }}
              </td>
              <td
                class="hidden md:table-cell px-2 sm:px-4 md:px-6 py-3 whitespace-nowrap text-sm text-center text-fg-muted"
              >
                {{ team.gd > 0 ? `+${team.gd}` : team.gd }}
              </td>
              <td
                class="px-2 sm:px-4 md:px-6 py-3 whitespace-nowrap text-sm text-center font-bold text-accent-600 dark:text-accent-300"
              >
                {{ team.wins * 3 + team.draws }}
              </td>
              <td
                class="hidden md:table-cell px-2 sm:px-4 md:px-6 py-3 whitespace-nowrap text-center"
              >
                <div
                  class="flex items-center justify-center gap-1"
                  role="img"
                  :aria-label="formStripLabel(team.form)"
                >
                  <span
                    v-for="(result, rIdx) in team.form"
                    :key="rIdx"
                    class="inline-block w-5 h-5 rounded-full text-[10px] font-bold leading-5 text-white text-center"
                    :class="{
                      'bg-green-500': result === 'W',
                      'bg-red-500': result === 'L',
                      'bg-gray-400': result === 'D',
                    }"
                  >
                    {{ result }}
                  </span>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    <!-- What MT does (SB-2013). Public page: generic words only, never the
         league's own (no "MLS NEXT", "Homegrown", "Academy"). -->
    <ul
      class="mt-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3"
      data-testid="landing-features"
    >
      <li
        v-for="f in features"
        :key="f.title"
        class="flex gap-3 rounded-lg bg-card ring-1 ring-line p-3"
      >
        <span
          class="shrink-0 flex items-center justify-center w-9 h-9 rounded-md bg-brand-50 text-brand-600 dark:bg-brand-400/20 dark:text-brand-200"
          aria-hidden="true"
        >
          <svg
            viewBox="0 0 24 24"
            class="w-5 h-5"
            fill="none"
            stroke="currentColor"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path :d="f.icon" />
          </svg>
        </span>
        <div class="min-w-0">
          <p class="text-sm font-semibold text-fg">{{ f.title }}</p>
          <p class="text-xs text-fg-muted leading-snug">{{ f.text }}</p>
        </div>
      </li>
    </ul>
  </div>
</template>

<script setup>
import { formStripLabel } from '../utils/formStrip';

// Feature grid (SB-2013). Icons are single stroke paths, 24x24.
const features = [
  {
    title: 'Live standings',
    text: 'Tables update as results come in, with automatic rankings.',
    icon: 'M4 20V10M10 20V4M16 20v-7M22 20H2',
  },
  {
    title: 'Scores & schedules',
    text: 'Every fixture and result for your team in one place.',
    icon: 'M8 2v4M16 2v4M3 9h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z',
  },
  {
    title: 'Tournaments',
    text: 'Brackets, groups and results, followed match by match.',
    icon: 'M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0V4zM17 5h3a3 3 0 0 1-3 4M7 5H4a3 3 0 0 0 3 4',
  },
  {
    title: 'Club rankings',
    text: 'See how teams and clubs stack up across conferences.',
    icon: 'M12 3l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.4 6.8 19.1l1-5.8L3.5 9.2l5.9-.9L12 3z',
  },
  {
    title: 'Rosters & team management',
    text: 'Squads, numbers and lineups, run by your team manager.',
    icon: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8',
  },
  {
    title: 'Live match notifications',
    text: 'Goals and final scores the moment they happen.',
    icon: 'M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0',
  },
  {
    title: 'iPhone & Android apps (beta)',
    text: 'Try the apps early: request beta access with your invite.',
    icon: 'M7 2h10a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zM11 18h2',
  },
  {
    title: 'Discord, Slack & Telegram',
    text: 'Scores and updates posted straight to your team chat.',
    icon: 'M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10z',
  },
];

// Static sample data — landing page preview only, never fetched
const sampleStandings = [
  {
    name: 'Harbor City FC',
    wins: 8,
    draws: 1,
    losses: 1,
    gd: 18,
    form: ['W', 'W', 'D', 'W', 'W'],
  },
  {
    name: 'Northside United',
    wins: 7,
    draws: 2,
    losses: 1,
    gd: 14,
    form: ['W', 'D', 'W', 'W', 'L'],
  },
  {
    name: 'Riverline SC',
    wins: 6,
    draws: 1,
    losses: 3,
    gd: 7,
    form: ['L', 'W', 'W', 'D', 'W'],
  },
  {
    name: 'Summit Athletic',
    wins: 4,
    draws: 3,
    losses: 3,
    gd: 2,
    form: ['D', 'L', 'W', 'D', 'W'],
  },
  {
    name: 'Bayview Rovers',
    wins: 3,
    draws: 2,
    losses: 5,
    gd: -6,
    form: ['L', 'W', 'L', 'D', 'L'],
  },
  {
    name: 'Ironbridge FC',
    wins: 1,
    draws: 1,
    losses: 8,
    gd: -21,
    form: ['L', 'L', 'D', 'L', 'L'],
  },
];
</script>
