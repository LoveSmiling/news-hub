<template>
  <n-config-provider :theme="theme" :theme-overrides="overrides" :locale="zhCN" :date-locale="dateZhCN">
    <n-global-style />
    <n-message-provider>
      <n-dialog-provider>
        <NewsLayout />
        <ArticleDrawer />
      </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import NewsLayout from './layouts/NewsLayout.vue'
import ArticleDrawer from './components/ArticleDrawer.vue'
import {
  NConfigProvider,
  NGlobalStyle,
  NMessageProvider,
  NDialogProvider,
  darkTheme,
  zhCN,
  dateZhCN,
} from 'naive-ui'
import { useThemeStore } from './stores/theme'

const themeStore = useThemeStore()

const theme = computed(() => (themeStore.isDark ? darkTheme : null))

const overrides = computed(() => ({
  common: {
    primaryColor: themeStore.isDark ? '#afa8ff' : '#493ac8',
    primaryColorHover: themeStore.isDark ? '#c6c1ff' : '#6051dc',
    primaryColorPressed: themeStore.isDark ? '#9d94ff' : '#392ba4',
    borderRadius: '9px',
    fontFamily: 'Inter, system-ui, "PingFang SC", sans-serif',
  },
}))
watchEffect(() => {
  document.documentElement.classList.toggle('dark', themeStore.isDark)
})
</script>

