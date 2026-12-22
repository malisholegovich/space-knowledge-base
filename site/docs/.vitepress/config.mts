
import { defineConfig } from 'vitepress'

const article = (text: string, link: string) => ({ text, link })

export default defineConfig({
  base: '/space-knowledge-base/',
  lang: 'ru-RU',
  title: 'Космос рядом',
  description: 'База знаний о космосе и астрономии',
  cleanUrls: true,
  lastUpdated: true,
  appearance: false,

  themeConfig: {
    logo: '/logo.svg',
    siteTitle: 'КОСМОС РЯДОМ',

    nav: [
      { text: 'Главная', link: '/' },
      { text: 'База знаний', link: '/universe/about-space' },
      { text: 'AI-ассистент', link: '/assistant' }
    ],

    sidebar: [
      {
        text: 'Вселенная',
        collapsed: false,
        items: [
          article('Что такое космос?', '/universe/about-space'),
          article('Галактика Млечный Путь', '/universe/milky-way')
        ]
      },
      {
        text: 'Солнечная система',
        collapsed: true,
        items: [
          article('Земля', '/solar-system/earth'),
          article('Меркурий', '/solar-system/mercury'),
          article('Венера', '/solar-system/venus'),
          article('Марс', '/solar-system/mars'),
          article('Юпитер', '/solar-system/jupiter'),
          article('Сатурн', '/solar-system/saturn'),
          article('Уран', '/solar-system/uranus'),
          article('Нептун', '/solar-system/neptune'),
          article('Плутон', '/solar-system/pluto'),
          article('Облако Оорта', '/solar-system/oort-cloud')
        ]
      },
      {
        text: 'Звёзды и скопления',
        collapsed: true,
        items: [
          article('Солнце', '/stars-and-star-clusters/sun'),
          article('Плеяды', '/stars-and-star-clusters/pleiades'),
          article('Самые яркие звёздные скопления', '/stars-and-star-clusters/brightest-star-clusters')
        ]
      },
      {
        text: 'Астрономические явления',
        collapsed: true,
        items: [
          article('Солнечное затмение', '/astronomical-phenomena/solar-eclipse'),
          article('Лунное затмение', '/astronomical-phenomena/lunar-eclipse'),
          article('Метеорные потоки', '/astronomical-phenomena/meteor-showers')
        ]
      },
      {
        text: 'Малые небесные тела',
        collapsed: true,
        items: [
          article('Кометы', '/small-celestial-bodies/comets')
        ]
      },
      {
        text: 'Космонавтика и технологии',
        collapsed: true,
        items: [
          article('Искусственные спутники Земли', '/space-exploration-and-technology/artificial-earth-satellites'),
          article('Белка и Стрелка', '/space-exploration-and-technology/belka_and_strelka'),
          article('Первый выход в открытый космос', '/space-exploration-and-technology/first-spacewalk')
        ]
      }
    ],

    search: {
      provider: 'local'
    },

    outline: {
      label: 'В этой статье',
      level: [2, 3]
    },

    docFooter: {
      prev: 'Предыдущая статья',
      next: 'Следующая статья'
    },

    returnToTopLabel: 'Наверх',
    sidebarMenuLabel: 'Меню'
  }
})
