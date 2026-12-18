<script setup lang="ts">
/**
 * Exact SVG icon set from the approved Pixel reference.
 * Paths are copied from Pixel-Design-Reference.html `paths`.
 */
const props = withDefaults(defineProps<{ name: string }>(), { name: 'right' })

const PATHS: Record<string, string> = {
  home: 'M3 10 12 3l9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z',
  image: 'M3 5q0-2 2-2h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2ZM3 16l6-6 5 5 3-3 4 4M15 8h.1',
  people: 'M2 21v-2a6 5 0 0 1 6-5h2a6 5 0 0 1 6 5v2M9 3a4 4 0 1 0 .01 0M16 4q6 3 0 7M18 15q4 1 4 6',
  live: 'M12 10a2 2 0 1 0 .01 0M7 7a7 7 0 0 0 0 10M17 7a7 7 0 0 1 0 10M4 4a11 11 0 0 0 0 16M20 4a11 11 0 0 1 0 16',
  menu: 'M4 6h16M4 12h16M4 18h16',
  right: 'm9 5 7 7-7 7',
  left: 'm15 5-7 7 7 7',
  down: 'm6 9 6 6 6-6',
  next: 'M4 12h16m-7-7 7 7-7 7',
  prev: 'M20 12H4m7-7-7 7 7 7',
  search: 'M10 3a7 7 0 1 0 .01 0M15 15l6 6',
  check: 'm4 12 5 5L20 6',
  x: 'M6 6l12 12M18 6 6 18',
  grid: 'M3 3h18v18H3ZM9 3v18m6-18v18M3 9h18M3 15h18',
  book: 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  sliders: 'M3 7h4m4 0h10M3 17h10m4 0h4M9 5a2 2 0 1 0 .01 0M15 15a2 2 0 1 0 .01 0',
  more: 'M5 12h.1M12 12h.1M19 12h.1',
  flag: 'M5 22V4q4-3 8 0t8 0v10q-4 3-8 0t-8 0',
  print: 'M6 8V3h12v5M6 18H3V9h18v9h-3M6 14h12v7H6Zm11-3h.2',
  plus: 'M4 12h16M12 4v16',
  clock: 'M12 2a10 10 0 1 0 .01 0M12 6v6l4 2',
  sun: 'M12 7a5 5 0 1 0 .01 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2',
  edit: 'M4 16 17 3l4 4L8 20l-5 1Zm10-10 4 4',
  list: 'M8 6h13M8 12h13M8 18h13M3 6h.2M3 12h.2M3 18h.2',
  bell: 'M4 18h16l-2-4V9a6 6 0 0 0-12 0v5ZM10 21h4',
  help: 'M12 2a10 10 0 1 0 .01 0M12 7v6m0 4h.1',
  wifi: 'M2 8q10-9 20 0M5 12q7-6 14 0M9 16q3-3 6 0M12 20h.1',
  pin: 'M12 22S4 14 4 9a8 8 0 0 1 16 0q0 5-8 13ZM12 6a3 3 0 1 0 .01 0',
}

const path = (): string => PATHS[props.name] ?? PATHS.right!
const strokeWidth = (): number => (props.name === 'more' ? 3.5 : 1.8)
</script>

<template>
  <svg
    viewBox="0 0 24 24"
    aria-hidden="true"
    fill="none"
    stroke="currentColor"
    :stroke-width="strokeWidth()"
    stroke-linecap="round"
    stroke-linejoin="round"
  >
    <path :d="path()" />
  </svg>
</template>
