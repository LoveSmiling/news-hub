<template>
  <div class="home-view">
    <header class="masthead">
      <div><h1>实时热榜<span>.</span></h1><p>{{ groups.length }} 个来源 · {{ totalItems }} 条在榜内容</p></div>
      <button class="refresh" :disabled="loading" @click="loadData"><NIcon><RefreshOutline /></NIcon>{{ loading ? '刷新中' : '刷新热榜' }}</button>
    </header>
    <section v-if="lead" class="lead-panel">
      <div class="lead-story">
        <div class="lead-label"><NIcon><RadioOutline /></NIcon> 最新榜首 <span>{{ lead.group.display_name }}</span></div>
        <a :href="articleLink(lead.item.url)" target="_blank" rel="noopener noreferrer" @click="pref.recordRead(lead.item.id)">{{ lead.item.title }} <NIcon :size="19"><ArrowForwardOutline /></NIcon></a>
        <time>{{ new Date(lead.item.collected_at).toLocaleString('zh-CN', {month:'long',day:'numeric',hour:'2-digit',minute:'2-digit'}) }} 采集</time>
      </div>
      <div class="distribution">
        <h2>在榜内容分布</h2>
        <button v-for="[name,count] in distribution.slice(0,4)" :key="name" @click="activeCategory=name"><span>{{ name }}</span><i><b :style="{width: (count / distribution[0][1] * 100) + '%'}" /></i><small>{{ count }}</small></button>
      </div>
    </section>
    <div class="board-title"><h2>来源热榜</h2><span aria-live="polite">{{ autoRefreshText }}</span></div>
    <nav class="category-bar" aria-label="按分类筛选"><button v-for="cat in categories" :key="cat.value" :aria-pressed="activeCategory === cat.value" @click="activeCategory=cat.value">{{ cat.label }}</button></nav>
    <p v-if="loadError" role="alert" class="error-bar">{{ loadError }} <button @click="loadData">重试</button></p>
    <n-spin :show="loading" description="加载中…">
      <draggable
        v-model="sortedGroups"
        item-key="source"
        class="hot-grid"
        handle=".drag-handle"
        :animation="150"
        ghost-class="drag-ghost"

      >
        <template #item="{ element: group }">
          <HotCard
            :source="group.source"
            :display-name="group.display_name"
            :category="group.category"
            :items="group.items"
          />
        </template>
      </draggable>
      <n-empty v-if="!loading && !loadError && filteredGroups.length === 0" description="当前没有上榜条目，请稍后刷新" style="margin-top: 80px" />
    </n-spin>
  </div>
</template>

<script setup lang="ts">
import { articleLink } from '../api/articleLink'
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { NSpin, NEmpty, NIcon } from 'naive-ui'
import { RadioOutline, RefreshOutline, ArrowForwardOutline } from '@vicons/ionicons5'
import { usePreferenceStore } from '../stores/preference'
import draggable from 'vuedraggable'
import HotCard from '../components/HotCard.vue'
import { fetchGroupedHot, type GroupedHot } from '../api'
import { useCardOrderStore } from '../stores/cardOrder'

const cardOrderStore = useCardOrderStore()

const activeCategory = ref('all')
const groups = ref<GroupedHot[]>([])
const loading = ref(false)
const lastRefresh = ref<Date | null>(null)
let refreshTimer: ReturnType<typeof setInterval> | null = null

const loadError = ref('')
const pref = usePreferenceStore()
const distribution = computed(() => {
  const counts = new Map<string, number>()
  for (const group of groups.value) {
    const name = group.category || '其他'
    counts.set(name, (counts.get(name) || 0) + group.items.length)
  }
  return [...counts].sort((a,b) => b[1] - a[1])
})
const totalItems = computed(() => groups.value.reduce((sum,g) => sum + g.items.length, 0))
const categories = computed(() => [{value:'all', label:'全部'}, ...distribution.value.map(([name]) => ({value:name,label:name}))])
const lead = computed(() => groups.value.filter(g => g.items.length)
  .map(group => ({group, item:group.items[0]}))
  .sort((a,b) => Date.parse(b.item.collected_at) - Date.parse(a.item.collected_at))[0])

const filteredGroups = computed(() => {
  if (activeCategory.value === 'all') return groups.value
  return groups.value.filter(g => (g.category || '其他') === activeCategory.value)
})

const sortedGroups = computed({
  get: () => filteredGroups.value,
  set: (newVal: GroupedHot[]) => {
    if (activeCategory.value === 'all') {
      groups.value = newVal
      cardOrderStore.updateOrder(newVal.map(g => g.source))
    } else {
      // Update global order based on relative positions within filtered view
      const filteredSources = new Set(newVal.map(g => g.source))
      const result: GroupedHot[] = []
      let filteredIdx = 0
      for (const g of groups.value) {
        if (filteredSources.has(g.source)) {
          result.push(newVal[filteredIdx++])
        } else {
          result.push(g)
        }
      }
      groups.value = result
      cardOrderStore.updateOrder(result.map(g => g.source))
    }
  },
})

const autoRefreshText = computed(() => {
  if (!lastRefresh.value) return ''
  return `刷新于 ${lastRefresh.value.toLocaleTimeString('zh-CN')} · 每 5 分钟自动刷新`
})

async function loadData() {
  if (loading.value) return
  loading.value = true
  loadError.value = ''
  try {
    const raw = await fetchGroupedHot()
    groups.value = cardOrderStore.sortGroups(raw)
    if (!categories.value.some(cat => cat.value === activeCategory.value)) activeCategory.value = 'all'
    lastRefresh.value = new Date()
  } catch (e) {
    loadError.value = groups.value.length ? '刷新失败，当前显示上次载入的热榜。' : '暂时无法连接新闻服务。'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadData()
  refreshTimer = setInterval(loadData, 5 * 60 * 1000)
})

onUnmounted(() => {
  if (refreshTimer) clearInterval(refreshTimer)
})
</script>

<style scoped>
.masthead,.board-title,.category-bar,.refresh,.lead-label { display:flex; align-items:center; }
.masthead,.board-title { justify-content:space-between; gap:12px; }
.masthead { margin:0 0 23px; }
.masthead h1 { font:800 clamp(34px,4vw,61px)/1.12 var(--app-font); letter-spacing:-.075em; margin:0; }
.masthead h1 span { color:var(--front-accent); }
.masthead p,.board-title span { color:var(--front-text-muted); font-size:12px; }
.masthead p { margin:9px 0 0; font-variant-numeric:tabular-nums; }
.refresh,.category-bar button,.error-bar button { font-family:inherit; border:1px solid var(--front-border); color:inherit; background:var(--front-surface); border-radius:8px; padding:8px 13px; }
.refresh { gap:7px; }
.lead-panel { display:grid; grid-template-columns:minmax(0,2.3fr) minmax(180px,1fr); border-radius:13px; background:#322975; color:white; overflow:hidden; }
.lead-story { padding:24px clamp(20px,2.5vw,38px); display:flex; flex-direction:column; align-items:flex-start; justify-content:space-between; gap:15px; }
.lead-label { gap:7px; color:#e2ed9d; font-size:12px; font-weight:700; }
.lead-label span { margin-left:5px; padding-left:12px; border-left:1px solid #8077ac; color:#ddd9f1; font-weight:400; }
.lead-story a { text-decoration:none; color:white; font:700 clamp(21px,2.1vw,34px)/1.42 var(--app-font); letter-spacing:-.035em; }
.lead-story a:hover { text-decoration:underline; text-underline-offset:.18em; }
.lead-story time { font-size:11px; color:#d1cde6; }
.distribution { padding:20px 25px; align-self:center; border-left:1px solid #655c98; }
.distribution h2 { font-size:12px; margin:0 0 9px; color:#e5e0f2; }
.distribution button { display:flex; align-items:center; gap:10px; width:100%; color:white; background:transparent; border:0; padding:4px 0; font:inherit; font-size:12px; }
.distribution span { max-width:7em; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.distribution i { height:5px; background:#574e8d; flex:1; border-radius:4px; overflow:hidden; }
.distribution b { display:block; height:100%; background:#d6e69a; }
.distribution small { min-width:23px; text-align:right; font-variant-numeric:tabular-nums; }
.board-title { margin:27px 0 12px; }
.board-title h2 { margin:0; font-size:21px; letter-spacing:-.04em; }
.category-bar { gap:6px; overflow-x:auto; padding-bottom:4px; margin-bottom:14px; }
.category-bar button { white-space:nowrap; border-radius:20px; padding:6px 15px; background:transparent; }
.category-bar button[aria-pressed=true] { background:var(--front-text); color:var(--front-bg); border-color:var(--front-text); }
.hot-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr)); gap:14px; }
.error-bar { background:var(--front-surface); border:1px solid var(--front-border); padding:16px; }
.drag-ghost { opacity:.45; }
@media(max-width:640px){.lead-panel{grid-template-columns:1fr}.distribution{display:none}.board-title span{max-width:54%;text-align:right;font-size:10px}.masthead{margin-bottom:17px}}
</style>
