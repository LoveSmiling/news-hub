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
        <div
          v-for="(item, index) in items"
          :key="item.id"
          class="hot-item-wrapper"
        >
          <button class="hot-item" :aria-expanded="expandedId === item.id" @click="toggleExpand(item.id)">
            <span class="hot-rank" :class="rankClass(index)">{{ String(item.rank ?? index + 1).padStart(2, '0') }}</span>
            <span class="hot-title" :title="item.title">{{ item.title }}</span>
            <span v-if="item.hot_value" class="hot-value">{{ item.hot_value }}</span>
          </button>
          <!-- Expanded detail -->
          <div v-if="expandedId === item.id" class="hot-detail">
            <div v-if="item.keywords && item.keywords.length" class="hot-keywords">
              <n-tag v-for="kw in item.keywords" :key="kw" size="tiny" round type="info" style="margin: 0 4px 4px 0">{{ kw }}</n-tag>
            </div>
            <div v-if="item.summary" class="hot-summary">{{ item.summary }}</div>
            <div v-else class="hot-summary-actions">
              <n-button
                size="tiny"
                type="primary"
                :loading="loadingId === item.id"
                @click.stop="handleGenerateSummary(item)"
              >
                {{ accessToken ? '生成摘要' : '解锁工作台以生成摘要' }}
              </n-button>
            </div>
            <div class="hot-link">
              <n-button text size="tiny" type="info" @click.stop="openLink(item.url, item.id)">查看原文 →</n-button>
            </div>
          </div>
        </div>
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
import { articleLink } from '../api/articleLink'
import { computed, ref, onMounted } from 'vue'
import { NCard, NTag, NEmpty, NText, NButton, useMessage } from 'naive-ui'
import { useOverlayScrollbars } from 'overlayscrollbars-vue'
import { useRouter } from 'vue-router'
import { accessToken } from '../api/access'
import type { HotItem } from '../api'
import { generateSummary } from '../api'
import { usePreferenceStore } from '../stores/preference'

const props = defineProps<{
  source: string
  displayName: string
  category: string | null
  items: HotItem[]
}>()

const router = useRouter()
const message = useMessage()
const prefStore = usePreferenceStore()
const expandedId = ref<number | null>(null)
const loadingId = ref<number | null>(null)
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

function toggleExpand(id: number) {
  expandedId.value = expandedId.value === id ? null : id
}

async function handleGenerateSummary(item: HotItem) {
  if (!accessToken.value) { await router.push('/chat'); return }
  loadingId.value = item.id
  try {
    const res = await generateSummary(item.id)
    item.summary = res.summary
  } catch {
    message.error('摘要生成失败，请检查工作台权限或模型连接')
  } finally {
    loadingId.value = null
  }
}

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

function openLink(rawUrl: string, itemId?: number) {
  const url = articleLink(rawUrl)
  if (itemId) prefStore.recordRead(itemId)
  if (url) window.open(url, '_blank', 'noopener,noreferrer')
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

.hot-item-wrapper {
  border-radius: 4px;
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

.hot-detail {
  padding: 4px 8px 10px 34px;
  font-size: 13px;
}

.hot-keywords {
  margin-bottom: 4px;
}

.hot-summary {
  color: var(--front-text-muted);
  line-height: 1.5;
  margin-bottom: 4px;
}

.hot-summary-actions {
  margin-bottom: 4px;
}

.hot-link {
  text-align: right;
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
