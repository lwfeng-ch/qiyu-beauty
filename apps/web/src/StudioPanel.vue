<template>
  <section class="studio-panel"><slot /></section>
</template>

<style scoped>
.studio-panel {
  --berry: #923b51;
  --ink: #352330;
  --sage: #286854;
  --line: #e6e3e8;
  container: studio / inline-size;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 18px;
  color: var(--ink);
  overflow-wrap: anywhere;
}
.studio-panel :deep(.studio-head), .studio-panel :deep(.studio-row) {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}
.studio-panel :deep(.studio-head) { justify-content: space-between }
.studio-panel :deep(.studio-head p) { margin-top: 5px; color: var(--muted); font-size: 13px }
.studio-panel :deep(.studio-block) {
  min-width: 0;
  border-radius: 16px;
  background: white;
  padding: clamp(15px,2cqw,26px);
  border: 1px solid var(--line);
  box-shadow: 0 3px 10px #35233005;
}
.studio-panel :deep(.studio-stack) { display: grid; gap: 15px; grid-template-columns: minmax(0, 1fr); align-content: start }
.studio-panel :deep(.studio-fields) { display: grid; gap: 13px; grid-template-columns: repeat(auto-fit,minmax(min(100%,180px),1fr)); align-items: end }
.studio-panel :deep(.studio-block h2) { color: var(--ink); font-size: 17px }
.studio-panel :deep(.studio-tag) { display: inline-flex; align-items: center; padding: 4px 9px; border-radius: 8px; background: #f4f2f5; color: #675a68; font-size: 12px }
.studio-panel :deep(.studio-tag.live) { background: #eaf6f1; color: var(--sage) }
.studio-panel :deep(.studio-tag.warm) { background: #fbeff2; color: var(--berry) }
.studio-panel :deep(.studio-btn), .studio-panel :deep(.studio-alt), .studio-panel :deep(.studio-choice) {
  border-radius: 10px;
  min-height: 39px;
  padding: 8px 14px;
  font-size: 13px;
  font-weight: 600;
  gap: 6px;
  background: var(--berry);
  color: white;
  border: 1px solid transparent;
}
.studio-panel :deep(.studio-alt), .studio-panel :deep(.studio-choice) {
  background: white;
  color: var(--ink);
  border-color: #e0dce2;
}
.studio-panel :deep(.studio-choice) { min-height: 34px; padding: 6px 11px; font-weight: 500 }
.studio-panel :deep(.studio-choice[aria-pressed=true]), .studio-panel :deep(.studio-alt:hover:enabled) {
  color: var(--berry);
  border-color: #c990a0;
  background: #fcf3f5;
}
.studio-panel :deep(.studio-link) { background: transparent; padding: 5px; min-height: 34px; font-weight: 600; color: var(--berry); font-size: 13px }
.studio-panel :deep(.studio-cut) { border-top: 1px solid var(--line); padding-top: 14px }
.studio-panel :deep(.studio-code) { font: 12px/1.6 Consolas, monospace; background: #faf9fb; overflow-wrap: anywhere }
.studio-panel :deep(.studio-muted) { font-size: 13px; color: var(--muted); line-height: 1.7 }
.studio-panel :deep(.studio-caption) { font-size: 12px; color: var(--muted); font-weight: 500 }
.studio-panel :deep(label) { margin: 0; min-width: 0; gap: 6px; font-weight: 500 }
.studio-panel :deep(input), .studio-panel :deep(select), .studio-panel :deep(textarea) { padding: 9px 10px; font-size: 14px; font-weight: 400; max-width: 100% }
.studio-panel :deep(summary) { cursor: pointer; font-size: 13px; font-weight: 600; color: #624954 }
.studio-panel :deep(details[open] > summary) { margin-bottom: 12px }
.studio-panel :deep(.error), .studio-panel :deep(.result-note) { margin: 0; padding: 10px 14px; font-size: 13px }
.studio-panel :deep(.result-note) { color: var(--sage) }
@container studio (max-width: 540px) {
  .studio-panel :deep(.studio-row) { gap: 7px }
  .studio-panel :deep(.studio-btn), .studio-panel :deep(.studio-alt) { padding: 8px 11px }
  .studio-panel :deep(h1) { font-size: 22px }
}
</style>
