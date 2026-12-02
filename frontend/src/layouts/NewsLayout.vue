<template>
  <div class="news-shell" :class="{ 'shared-shell': shared }">
    <aside class="site-rail">
      <RouterLink to="/" class="wordmark"><NIcon :size="32"><Newspaper /></NIcon> NewsHub</RouterLink>
      <nav id="news-navigation" aria-label="栏目导航" v-if="!shared" :class="{ expanded: menuOpen }">
        <section v-for="section in sections" :key="section.title" class="rail-section">
          <h2>{{ section.title }}</h2>
          <RouterLink v-for="[path, label, icon] in section.links" :key="String(path)" :to="String(path)" class="rail-link" @click="menuOpen = false">
            <NIcon :size="19"><component :is="icon" /></NIcon>{{ label }}
          </RouterLink>
        </section>
      </nav>
      <div class="rail-controls">
        <button v-if="!shared" class="text-control nav-toggle" :aria-expanded="menuOpen" aria-controls="news-navigation" @click="menuOpen = !menuOpen"><NIcon><MenuOutline /></NIcon>栏目</button>
        <button @click="theme.setDark(!theme.isDark)" class="text-control"><NIcon><component :is="theme.isDark ? SunnyOutline : MoonOutline" /></NIcon>{{ theme.isDark ? '浅色外观' : '深色外观' }}</button>
        <button v-if="admin && accessToken" @click="setAccess('')" class="text-control">锁定工作台</button>
      </div>
    </aside>
    <main class="news-main">
      <div class="section-line"><span>{{ shared ? '简报分享' : admin ? '编辑工作台' : '新闻阅读室' }}</span><time>{{ dateText }}</time></div>
      <form v-if="admin && !accessToken" class="unlock" @submit.prevent="unlock">
        <NIcon :size="32"><LockClosedOutline /></NIcon><h1>解锁工作台</h1>
        <label for="token">工作台访问密钥</label>
        <input id="token" v-model="draft" type="password" autocomplete="current-password" required>
        <p role="alert" v-if="error">{{ error }}</p>
        <button class="primary-button" :disabled="checking">{{ checking ? '正在验证…' : '进入工作台' }}</button>
      </form>
      <RouterView v-else />
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { NIcon } from 'naive-ui'
import { MenuOutline, Newspaper, RadioOutline, SearchOutline, TimeOutline, TrendingUpOutline, BookmarkOutline, ChatboxOutline, DocumentsOutline, LayersOutline, AlbumsOutline, StatsChartOutline, SettingsOutline, MoonOutline, SunnyOutline, LockClosedOutline } from '@vicons/ionicons5'
import { useThemeStore } from '../stores/theme'
import { accessToken, api, setAccess } from '../api/access'

const menuOpen = ref(false)
const sections = [
  { title: '阅读', links: [['/', '实时热榜', RadioOutline], ['/search', '搜索', SearchOutline], ['/trends', '趋势分析', TrendingUpOutline], ['/history', '历史归档', TimeOutline], ['/recommend', '为你推荐', BookmarkOutline]] },
  { title: '工作台', links: [['/chat', 'AI 对话', ChatboxOutline], ['/briefings', '新闻简报', DocumentsOutline], ['/knowledge-base', '知识库', LayersOutline], ['/sources', '信息源', AlbumsOutline], ['/logs', '使用日志', StatsChartOutline], ['/settings', '模型设置', SettingsOutline]] },
] as const
const route = useRoute()
const theme = useThemeStore()
const admin = computed(() => route.meta.layout === 'admin')
const shared = computed(() => route.name === 'Share')
const dateText = new Intl.DateTimeFormat('zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' }).format(new Date())
const draft = ref('')
const error = ref('')
const checking = ref(false)
async function unlock() {
  checking.value = true
  error.value = ''
  try {
    await api.get('/admin/session', { headers: { Authorization: 'Bearer ' + draft.value.trim() } })
    setAccess(draft.value.trim())
    draft.value = ''
  } catch (e: any) {
    error.value = e.response?.data?.detail || '连接失败，请重试'
  } finally {
    checking.value = false
  }
}
</script>
