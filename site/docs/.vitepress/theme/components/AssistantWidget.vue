<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'

type Source = { title?: string; url?: string }
type Message = { role: 'user' | 'assistant'; content: string; sources?: Source[] }

const messages = ref<Message[]>([
  {
    role: 'assistant',
    content:
        'Привет! Я AI-ассистент базы знаний «Космос рядом». Задай вопрос о космосе, планетах или астрономических явлениях. Я постараюсь найти ответ в материалах проекта.'
  }
])
const question = ref('')
const loading = ref(false)
const error = ref('')
const history = ref<HTMLElement | null>(null)
const apiUrl = (import.meta.env.VITE_ASSISTANT_API_URL || 'http://127.0.0.1:8000/api/ask').trim()
const canSend = computed(() => question.value.trim().length > 0 && !loading.value)

async function fetchWithRetry(url: string, body: string, retries = 1, timeoutMs = 25000) {
  let lastError: unknown
  for (let attempt = 0; attempt <= retries; attempt++) {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), timeoutMs)
    try {
      const response = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body,
        signal: controller.signal
      })
      clearTimeout(timer)
      return response
    } catch (err) {
      clearTimeout(timer)
      lastError = err
      if (attempt === retries) throw err
    }
  }
  throw lastError
}

async function send() {
  const text = question.value.trim()
  if (!text || loading.value) return
  messages.value.push({ role: 'user', content: text })
  question.value = ''
  error.value = ''
  loading.value = true
  await scrollDown()

  try {
    const response = await fetchWithRetry(apiUrl, JSON.stringify({ question: text, top_k: 4 }))
    const data = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error(data.detail || `Сервер ответил с ошибкой ${response.status}`)
    }
    messages.value.push({
      role: 'assistant',
      content: data.answer || data.response || 'Ассистент не вернул текст ответа.',
      sources: Array.isArray(data.sources) ? data.sources : []
    })
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Не удалось связаться с ассистентом.'
    messages.value.push({
      role: 'assistant',
      content: 'Не удалось получить ответ от сервера. Проверь подключение backend или попробуй позже.'
    })
  } finally {
    loading.value = false
    await scrollDown()
  }
}

async function scrollDown() {
  await nextTick()
  if (history.value) history.value.scrollTop = history.value.scrollHeight
}
</script>

<template>
  <section class="assistant-shell">
    <div class="assistant-heading">
      <div class="assistant-orb">✦</div>
      <div>
        <div class="assistant-title">Спроси у космоса</div>
        <p>AI-ассистент по материалам базы знаний</p>
      </div>
      <span class="assistant-status"><i></i> Онлайн-интерфейс</span>
    </div>

    <div ref="history" class="assistant-history" aria-live="polite">
      <article
          v-for="(message, index) in messages"
          :key="index"
          class="chat-message"
          :class="message.role"
      >
        <div class="message-avatar">{{ message.role === 'user' ? 'Вы' : '✦' }}</div>
        <div class="message-body">
          <div class="message-text">{{ message.content }}</div>
          <div v-if="message.sources?.length" class="source-list">
            <div class="source-caption">Источники из базы знаний</div>
            <a
                v-for="(source, i) in message.sources"
                :key="i"
                :href="source.url || '#'"
                class="source-link"
            >
              {{ source.title || `Источник ${i + 1}` }} <span>↗</span>
            </a>
          </div>
        </div>
      </article>
      <div v-if="loading" class="typing">
        <span></span><span></span><span></span> Ассистент ищет ответ…
      </div>
    </div>

    <form class="assistant-input" @submit.prevent="send">
      <textarea
          v-model="question"
          rows="1"
          maxlength="2000"
          placeholder="Например: почему у Сатурна есть кольца?"
          aria-label="Ваш вопрос"
          @keydown.enter.exact.prevent="send"
      ></textarea>
      <button type="submit" :disabled="!canSend" aria-label="Отправить вопрос">↑</button>
    </form>
    <p class="assistant-footnote">Ответы должны формироваться на основе материалов базы знаний.</p>
    <p v-if="error" class="assistant-error">{{ error }}</p>
  </section>
</template>