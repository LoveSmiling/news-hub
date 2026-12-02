<template>
  <n-card  size="small" hoverable class="hot-card" :bordered="false">
    <template #header><div class="source-heading"><span class="source-initial" aria-hidden="true">{{ displayName.slice(0,1) }}</span>{{ displayName }}</div></template>
    <template #header-extra>
      <div class="header-extra-wrap">
        <span class="drag-handle" title="拖拽排序">⋮⋮</span>
        <n-tag :type="categoryType" size="small" round>{{ category || '综合' }}</n-tag>
      </div>
    </template>
    <div ref="scrollRef" class="hot-list-scroll">
      <div class="hot-list">
        <button
          v-for="(item, index) in items"
          :key="item.id"
          type="button"
          class="hot-item"
          aria-haspopup="dialog"
          @click="reader.open(item)"
        >
          <span class="hot-rank" :class="rankClass(index)">{{ String(item.rank ?? index + 1).padStart(2, '0') }}</span>
          <span class="hot-title" :title="item.title">{{ item.title }}</span>
          <span v-if="item.hot_value" class="hot-value">{{ item.hot_value }}</span>
        </button>
        <n-empty v-if="items.length === 0" description="暂无数据" size="small" />
      </div>
    </div>
    <template #action>
      <div class="card-footer">
        <n-text depth="3" style="font-size: 12px">
          {{ updateTimeText }}
        </n-text>
      </div>
    </template>
  </n-card>
</template>

<script setup lang="ts">
import { useArticleReader } from '../stores/articleReader'
import { computed, ref, onMounted } from 'vue'
import { NCard, NTag, NEmpty, NText } from 'naive-ui'
import { useOverlayScrollbars } from 'overlayscrollbars-vue'
import type { HotItem } from '../api'

const props = defineProps<{
  source: string
  displayName: string
  category: string | null
  items: HotItem[]
}>()

const reader = useArticleReader()
const scrollRef = ref<HTMLElement | null>(null)

const [initScrollbar] = useOverlayScrollbars({
  options: { scrollbars: { autoHide: 'scroll' } },
  defer: true,
})

onMounted(() => {
  if (scrollRef.value) {
    initScrollbar({ target: scrollRef.value })
  }
})

const categoryType = computed(() => {
  const map: Record<string, 'info' | 'success' | 'warning' | 'error'> = {
    '综合': 'info',
    '科技': 'success',
    '娱乐': 'warning',
    '新闻': 'error',
  }
  return map[props.category || '综合'] || 'info'
})

const updateTimeText = computed(() => {
  if (props.items.length === 0) return '暂无更新'
  const latest = props.items[0]?.collected_at
  if (!latest) return '暂无更新'
  const date = new Date(latest)
  const now = new Date()
  const diff = Math.floor((now.getTime() - date.getTime()) / 60000)
  if (diff < 1) return '刚刚更新'
  if (diff < 60) return `${diff} 分钟前更新`
  if (diff < 1440) return `${Math.floor(diff / 60)} 小时前更新`
  return date.toLocaleDateString('zh-CN')
})

function rankClass(index: number) {
  if (index === 0) return 'rank-1'
  if (index === 1) return 'rank-2'
  if (index === 2) return 'rank-3'
  return ''
}

</script>

<style scoped>
.hot-card {
  height: 420px;
  min-width: 0;
  overflow: hidden;
  border-radius: var(--radius-lg);
  border: 1px solid var(--front-border);
  background: color-mix(in srgb, var(--front-surface-strong) 88%, transparent);
  box-shadow: var(--front-shadow);
}

.hot-list-scroll {
  max-height: 320px;
  overflow-y: auto;
}

.header-extra-wrap {
  display: flex;
  align-items: center;
  gap: 8px;
}

.drag-handle {
  cursor: grab;
  color: var(--front-text-muted);
  font-size: 14px;
  letter-spacing: 2px;
  opacity: 0.4;
  transition: opacity 0.2s;
  user-select: none;
}

.drag-handle:hover {
  opacity: 1;
}

.drag-handle:active {
  cursor: grabbing;
}

.hot-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.hot-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 6px;
  border-radius: 10px;
  cursor: pointer;
  transition: background-color 0.2s ease, transform 0.2s ease;
}

.hot-item:hover {
  background-color: color-mix(in srgb, var(--front-accent) 8%, transparent);
  transform: translateY(-1px);
}

.hot-rank {
  min-width: 20px;
  height: 20px;
  line-height: 20px;
  text-align: center;
  font-size: 12px;
  font-weight: 700;
  border-radius: 4px;
  color: var(--front-text-muted);
  flex-shrink: 0;
}

.rank-1 {
  background: #f5222d;
  color: #fff;
}

.rank-2 {
  background: #fa8c16;
  color: #fff;
}

.rank-3 {
  background: #faad14;
  color: #fff;
}

.hot-title {
  flex: 1;
  font-size: 14px;
  line-height: 1.5;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hot-value {
  font-size: 12px;
  color: var(--front-text-muted);
  flex-shrink: 0;
}

.card-footer {
  display: flex;
  justify-content: flex-end;
}

.hot-card { border-radius:12px; background:var(--front-surface); box-shadow:none; height:auto; align-self:start; }
.source-heading { display:flex; align-items:center; gap:9px; font-size:16px; font-weight:700; }
.source-initial { display:grid; place-items:center; height:30px; min-width:30px; border-radius:8px; color:var(--front-accent); background:color-mix(in srgb,var(--front-accent) 10%,transparent); }
.hot-list { gap:0; }
.hot-list-scroll { height:265px; }
.hot-item { width:100%; text-align:left; background:transparent; color:inherit; border:0; border-bottom:1px solid var(--front-border); padding:11px 2px; border-radius:0; font-family:inherit; }
.hot-title { white-space:normal; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; }
.hot-rank { font-family:monospace; }
.rank-1,.rank-2,.rank-3 { color:var(--front-accent); background:transparent; }
.hot-value { max-width:65px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
</style>
