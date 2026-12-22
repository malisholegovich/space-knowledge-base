import DefaultTheme from 'vitepress/theme'
import type { Theme } from 'vitepress'
import './custom.css'
import AssistantWidget from './components/AssistantWidget.vue'

function addSpaceBackground(): void {
  if (typeof document === 'undefined') return
  if (document.querySelector('.space-stars')) return

  const stars = document.createElement('div')
  stars.className = 'space-stars'
  stars.setAttribute('aria-hidden', 'true')

  document.body.prepend(stars)
}


const theme: Theme = {
  extends: DefaultTheme,
  enhanceApp({ app }) {
    app.component('AssistantWidget', AssistantWidget)
    addSpaceBackground()
  }
}

export default theme