<script setup lang="ts">
defineProps<{name:string;size?:number}>()
const paths:Record<string,string[]>={
 settings:['M4 6h7m4 0h5M4 12h3m4 0h9M4 18h9m4 0h3', 'M11 6a2 2 0 1 0 4 0 2 2 0 0 0-4 0M7 12a2 2 0 1 0 4 0 2 2 0 0 0-4 0M13 18a2 2 0 1 0 4 0 2 2 0 0 0-4 0'],
 grid:['M4 3h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Zm11 0h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1h-5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1ZM4 14h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1Zm11 0h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1h-5a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1Z'],
 store:['M4 10v10h16V10M5 4h14l2 5a3 3 0 0 1-6 0 3 3 0 0 1-6 0 3 3 0 0 1-6 0l2-5Z','M10 20v-5h4v5'],
 chart:['M4 3v17h17M8 15v-4m5 4V6m5 9V9'],
 home:['M3 10 12 3l9 7','M5 9v12h14V9','M9 21v-7h6v7'],
 calendar:['M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Z','M7 3v4m10-4v4M3 10h18M7 14h3m4 0h3m-10 4h3'],
 chat:['M21 11a8 8 0 0 1-8 8H8l-5 3v-7a8 8 0 1 1 18-4Z','M7 10h10M7 14h6'],
 users:['M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2','M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8','M17 4a4 4 0 0 1 0 7m3 10v-2a4 4 0 0 0-3-4'],
 clock:['M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18','M12 7v5l3 2'],
 task:['M8 5H5v16h14V5h-3','M8 3h8v4H8z','m8 13 2 2 5-5'],
 bag:['M4 7h16v14H4z','M8 7V5a4 4 0 0 1 8 0v2'],
 spark:['m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5Z'],
 arrow:['M4 12h16m-6-6 6 6-6 6'],
 plus:['M12 5v14M5 12h14'],
 exit:['M9 3H4v18h5','M9 12h12m-5-5 5 5-5 5'],
 chevron:['m9 5 7 7-7 7'],
 search:['M10.5 3a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15','m16 16 5 5'],
 menu:['M3 6h18M3 12h18M3 18h18'],
  heart:['M12 21 3 12a5 5 0 0 1 9-7 5 5 0 0 1 9 7Z'],
}
// 闭合主体柔和填充层：线面结合，始终跟随 currentColor，不破坏各场景配色
const soft:Record<string,string>={
  spark:paths.spark[0],heart:paths.heart[0],chat:paths.chat[0],
  bag:paths.bag[0],calendar:paths.calendar[0],task:paths.task[2],
  clock:paths.clock[0],users:paths.users[1],search:paths.search[0],
}
</script>
<template><svg :width="size||20" :height="size||20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path v-if="soft[name]" :d="soft[name]" fill="currentColor" fill-opacity=".14" stroke="none"/><path v-for="(d,i) in paths[name]||paths.spark" :key="i" :d="d"/></svg></template>
