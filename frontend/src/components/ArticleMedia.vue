<template>
  <figure class="reader-media">
    <p v-if="failed" class="media-fallback" role="status">
      {{ block.kind === 'image' ? '图片' : '视频' }}加载失败，可打开源链接查看。
    </p>
    <img
      v-else-if="block.kind === 'image'"
      :src="block.url"
      :alt="block.alt"
      loading="lazy"
      decoding="async"
      referrerpolicy="no-referrer"
      @error="failed = true"
    />
    <video
      v-else-if="block.kind === 'video'"
      :src="block.url"
      :poster="block.poster ?? undefined"
      aria-label="文章视频"
      controls
      playsinline
      preload="none"
      @error="failed = true"
    />
    <template v-else>
      <iframe
        v-if="playerOpen"
        :src="block.url"
        title="哔哩哔哩视频播放器"
        sandbox="allow-scripts allow-same-origin allow-presentation"
        referrerpolicy="strict-origin"
        allowfullscreen
      />
      <n-button v-else @click="playerOpen = true">加载哔哩哔哩播放器</n-button>
    </template>
  </figure>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { NButton } from 'naive-ui'
import type { ArticleMediaBlock } from '../api'

defineProps<{ block: ArticleMediaBlock }>()
const failed = ref(false)
const playerOpen = ref(false)
</script>

<style scoped>
.reader-media {
  margin: 16px 0;
}
.reader-media img,
.reader-media video {
  display: block;
  max-width: 100%;
  max-height: min(62vh, 560px);
  height: auto;
  margin: 0 auto;
  border-radius: var(--radius-sm);
  object-fit: contain;
}
.reader-media iframe {
  display: block;
  width: 100%;
  aspect-ratio: 16 / 9;
  border: 0;
  border-radius: var(--radius-sm);
}
.reader-media video {
  width: 100%;
  background: #16161b;
}
.media-fallback {
  margin: 0;
  padding: 16px;
  border: 1px dashed var(--front-border);
  border-radius: var(--radius-sm);
  color: var(--front-text-muted);
}
</style>
