<template>
  <n-drawer
    :show="!!reader.selected"
    width="min(100vw, 680px)"
    placement="right"
    aria-label="文章阅读"
    @update:show="(show) => { if (!show) reader.close() }"
  >
    <n-drawer-content title="文章阅读" closable>
      <article v-if="reader.selected" class="article-reader">
        <div v-if="article" class="article-meta">
          <span>{{ article.source_display_name }}</span>
          <time :datetime="article.collected_at">{{ formatDate(article.collected_at) }} 采集</time>
        </div>
        <h1>{{ article?.title ?? reader.selected.title }}</h1>
        <div v-if="article?.keywords?.length" class="reader-keywords" aria-label="关键词">
          <n-tag v-for="keyword in article.keywords" :key="keyword" size="small" round>{{ keyword }}</n-tag>
        </div>

        <div v-if="loading" class="article-state" role="status">
          <n-spin size="small" /> 正在加载文章…
        </div>
        <div v-else-if="loadError" class="article-state" role="alert">
          {{ loadError }}
          <n-button size="small" @click="retry++">重试</n-button>
        </div>
        <template v-else-if="article">
          <section v-if="article.content" class="article-summary" aria-labelledby="reader-summary">
            <div class="summary-heading">
              <h2 id="reader-summary">AI 摘要</h2>
              <n-button
                v-if="!article.summary"
                size="small"
                type="primary"
                :loading="generating.has(article.id)"
                @click="requestSummary"
              >生成摘要</n-button>
            </div>
            <p v-if="article.content_kind === 'excerpt'" class="article-note summary-note">根据来源节选生成</p>
            <form v-if="showUnlock && !accessToken" class="unlock-form" @submit.prevent="unlock">
              <label for="reader-token">输入工作台密钥以生成摘要</label>
              <div>
                <n-input
                  v-model:value="draftToken"
                  :input-props="{ id: 'reader-token', autocomplete: 'off' }"
                  type="password"
                  placeholder="工作台密钥"
                />
                <n-button attr-type="submit" :loading="unlocking" :disabled="!draftToken.trim()">解锁</n-button>
              </div>
            </form>
            <p v-if="summaryError" class="reader-error" role="alert">{{ summaryError }}</p>
            <p v-if="article.summary" class="summary-text">{{ article.summary }}</p>
          </section>
          <section aria-labelledby="reader-content">
            <h2 id="reader-content">{{ contentLabel }}</h2>
            <template v-for="(block, index) in article.blocks" :key="block.kind === 'text' ? `text-${index}` : block.url">
              <p v-if="block.kind === 'text'" class="article-text">{{ block.text }}</p>
              <ArticleMedia v-else :block="block" />
            </template>
            <p v-if="!article.blocks.length" class="article-note">暂无可预览的内容。可打开源链接继续阅读。</p>
          </section>
        </template>
      </article>
      <template #footer>
        <n-button
          v-if="sourceUrl"
          tag="a"
          :href="sourceUrl"
          target="_blank"
          rel="noopener noreferrer"
        >
          <template #icon><n-icon><OpenOutline /></n-icon></template>
          查看源链接
        </n-button>
      </template>
    </n-drawer-content>
  </n-drawer>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { isAxiosError } from 'axios'
import { NButton, NDrawer, NDrawerContent, NIcon, NInput, NSpin, NTag } from 'naive-ui'
import { OpenOutline } from '@vicons/ionicons5'
import { fetchArticle, generateSummary, type Article } from '../api'
import { accessToken, api, setAccess } from '../api/access'
import { articleLink } from '../api/articleLink'
import { useArticleReader } from '../stores/articleReader'
import ArticleMedia from './ArticleMedia.vue'

const reader = useArticleReader()
const route = useRoute()
const article = ref<Article | null>(null)
const loading = ref(false)
const loadError = ref('')
const retry = ref(0)
const summaryError = ref('')
const generating = ref(new Set<number>())
const showUnlock = ref(false)
const draftToken = ref('')
const unlocking = ref(false)
const sourceUrl = computed(() => articleLink(article.value?.url ?? reader.selected?.url ?? ''))
const contentLabel = computed(() => {
  if (article.value?.content_kind === 'excerpt') return '来源节选'
  if (article.value?.content_kind === 'body') return '正文'
  return '来源内容'
})
const formatDate = (iso: string) => new Date(iso).toLocaleString('zh-CN', {
  dateStyle: 'medium',
  timeStyle: 'short',
})

watch(() => route.path, reader.close)
watch([() => reader.selected, retry], async ([selected], _, onCleanup) => {
  article.value = null
  loadError.value = ''
  summaryError.value = ''
  draftToken.value = ''
  showUnlock.value = false
  loading.value = !!selected
  if (!selected) return

  const controller = new AbortController()
  onCleanup(() => controller.abort())
  try {
    const result = await fetchArticle(selected.id, controller.signal)
    if (!controller.signal.aborted) article.value = result
  } catch (error) {
    if (!controller.signal.aborted) loadError.value = errorDetail(error, '无法加载文章，请重试')
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
})

function errorDetail(error: unknown, fallback: string) {
  const detail = isAxiosError(error) ? error.response?.data?.detail : null
  return typeof detail === 'string' ? detail : fallback
}

async function unlock() {
  const selected = reader.selected
  const token = draftToken.value.trim()
  if (!token || unlocking.value) return
  unlocking.value = true
  summaryError.value = ''
  try {
    await api.get('/admin/session', { headers: { Authorization: `Bearer ${token}` } })
    setAccess(token)
    if (reader.selected === selected) await requestSummary()
  } catch (error) {
    if (reader.selected === selected) summaryError.value = errorDetail(error, '无法解锁工作台')
  } finally {
    unlocking.value = false
  }
}

async function requestSummary() {
  const id = article.value?.id
  if (!id || generating.value.has(id)) return
  summaryError.value = ''
  if (!accessToken.value) {
    showUnlock.value = true
    return
  }
  generating.value.add(id)
  try {
    const result = await generateSummary(id)
    if (article.value?.id === id) article.value.summary = result.summary
  } catch (error) {
    if (article.value?.id === id) {
      if (!accessToken.value) showUnlock.value = true
      summaryError.value = errorDetail(error, '生成摘要失败，请重试')
    }
  } finally {
    generating.value.delete(id)
  }
}
</script>

<style scoped>
.article-reader {
  padding: 6px clamp(0px, 3vw, 24px) 24px;
  overflow-wrap: anywhere;
}
.article-meta, .article-state, .summary-heading, .unlock-form > div {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 14px;
}
.article-meta {
  color: var(--front-text-muted);
  font-size: 13px;
}
.article-reader h1 {
  margin: 10px 0 26px;
  font-size: clamp(24px, 5vw, 34px);
  line-height: 1.35;
  letter-spacing: -.025em;
}
.article-reader h2 {
  margin: 0;
  font-size: 15px;
}
.reader-keywords { display: flex; flex-wrap: wrap; gap: 6px; margin: -12px 0 22px; }
.article-summary {
  margin-bottom: 28px;
  padding: 14px 16px;
  border: 1px solid var(--front-border);
  border-radius: var(--radius-sm);
  background: color-mix(in srgb, var(--front-accent) 6%, transparent);
}
.summary-heading { justify-content: space-between; }
.summary-text, .article-text {
  margin: 12px 0 0;
  white-space: pre-wrap;
  line-height: 1.85;
}
.article-text { font-size: 16px; }
.article-note { color: var(--front-text-muted); }
.summary-note { margin: 6px 0 0; font-size: 13px; }
.unlock-form { margin-top: 12px; }
.unlock-form > div { margin-top: 6px; }
.unlock-form :deep(.n-input) { flex: 1 1 180px; }
.reader-error { color: var(--n-text-color); }
</style>
