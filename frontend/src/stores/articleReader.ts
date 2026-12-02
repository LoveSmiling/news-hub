import { defineStore } from 'pinia'
import { shallowRef } from 'vue'
import type { HotItem } from '../api'
import { usePreferenceStore } from './preference'

type ArticlePreview = Pick<HotItem, 'id' | 'title' | 'url'>

export const useArticleReader = defineStore('articleReader', () => {
  const selected = shallowRef<ArticlePreview | null>(null)
  const preferences = usePreferenceStore()

  function open(item: ArticlePreview) {
    selected.value = item
    preferences.recordRead(item.id)
  }

  function close() {
    selected.value = null
  }

  return { selected, open, close }
})
