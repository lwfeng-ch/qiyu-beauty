<script setup lang="ts">
import { computed } from 'vue'
const props=defineProps<{ title:string; unit:string; values:{label:string; value:number}[] }>()
const colors=['#8b405d','#4e8274','#ce975b','#7585a4','#9a929d']
const total=computed(()=>props.values.reduce((a,i)=>a+i.value,0))
const fill=computed(()=>{
  if(!total.value)return '#e9e7eb'
  let end=0
  return 'conic-gradient('+props.values.map((s,i)=>{
    const start=end
    end+=100*s.value/total.value
    return colors[i%colors.length]+' '+start+'% '+end+'%'
  }).join(',')+')'
})
</script>
<template>
  <section class="section-meter" :aria-label="title">
    <div class="meter-intro">
      <div class="donut" :style="{background:fill}" aria-hidden="true"><span>{{total}}</span></div>
      <div><b>{{title}}</b><small>合计 {{total}} {{unit}}</small></div>
    </div>
    <div class="meter-values">
      <div v-for="(v,i) in values" :key="v.label">
        <span><i :style="{background:colors[i%colors.length]}"/>{{v.label}}</span>
        <strong>{{v.value}}</strong>
      </div>
    </div>
  </section>
</template>
<style scoped>
.section-meter{display:flex;align-items:center;gap:clamp(18px,4vw,46px);border:1px solid #e6e4e8;border-radius:16px;padding:20px 26px;background:white;box-shadow:0 3px 8px #36304002;margin:0 0 20px}
.meter-intro,.meter-values,.meter-values span{display:flex;align-items:center}
.meter-intro{gap:17px}.meter-intro b{font-size:16px;white-space:nowrap}.meter-intro small{display:block;font-size:13px}
.donut{flex:none;width:69px;aspect-ratio:1;border-radius:50%;display:grid;place-items:center}
.donut span{background:white;border-radius:50%;width:76%;aspect-ratio:1;display:grid;place-items:center;font-size:20px;font-weight:630;color:#41293a}
.meter-values{flex:1;min-width:0}
.meter-values>div{flex:1;padding:0 15px 0 clamp(16px,2.4vw,40px);border-left:1px solid #edeaee}
.meter-values span{gap:8px;font-size:14px;color:#615863}
.meter-values i{display:block;width:8px;height:8px;border-radius:50%;flex:none}
.meter-values strong{display:block;line-height:1.4;font-size:23px;font-variant-numeric:tabular-nums;font-weight:600}
@media(max-width:900px){.section-meter{align-items:stretch;flex-direction:column;gap:16px;padding:18px}
 .donut{width:48px}.donut span{font-size:16px}.meter-intro{gap:12px}
 .meter-values{padding-top:12px;border-top:1px solid #edeaee;display:grid;grid-template-columns:repeat(auto-fit,minmax(62px,1fr));gap:10px}
 .meter-values>div{border:none;padding:0}.meter-values span{font-size:12px;gap:4px}.meter-values i{width:6px;height:6px}.meter-values strong{font-size:20px}
}
</style>
