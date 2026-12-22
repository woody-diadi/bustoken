/** Offline language switching, section filtering, code copying and printing. */
const queryLanguage = new URLSearchParams(location.search).get('lang')
let savedLanguage = null
try { savedLanguage = localStorage.getItem('bustoken-docs-language') } catch { /* Offline storage may be unavailable. */ }
let language = (queryLanguage || savedLanguage) === 'en' ? 'en' : 'zh'
const toggle = document.querySelector('#language-toggle')
const search = document.querySelector('#doc-search')

/** Filter visible navigation labels, leaving the document itself intact. */
const filterNavigation = () => {
  const query = search.value.trim().toLocaleLowerCase()
  document.querySelectorAll('.page-link, .section-link').forEach((link) => {
    link.hidden = Boolean(query) && !link.textContent.toLocaleLowerCase().includes(query)
  })
}

/** Keep language, navigation URLs and accessible button labels consistent. */
const applyLanguage = () => {
  document.documentElement.lang = language === 'zh' ? 'zh-CN' : 'en'
  document.querySelectorAll('[data-language]').forEach((element) => {
    element.hidden = element.dataset.language !== language
  })
  document.querySelectorAll('[data-zh][data-en]').forEach((element) => {
    element.textContent = element.dataset[language]
  })
  document.querySelectorAll('.page-link, .brand').forEach((link) => {
    const url = new URL(link.href)
    url.searchParams.set('lang', language)
    link.href = url.href
  })
  toggle.textContent = language === 'zh' ? 'English' : '简体中文'
  document.querySelectorAll('.copy-code').forEach((button) => {
    button.textContent = language === 'zh' ? '复制' : 'Copy'
    button.setAttribute('aria-label', language === 'zh' ? '复制代码' : 'Copy code')
  })
  filterNavigation()
}

toggle.addEventListener('click', () => {
  language = language === 'zh' ? 'en' : 'zh'
  try { localStorage.setItem('bustoken-docs-language', language) } catch { /* Optional preference only. */ }
  const url = new URL(location.href)
  url.searchParams.set('lang', language)
  if (url.hash.startsWith('#zh-') || url.hash.startsWith('#en-')) url.hash = ''
  try { history.replaceState(null, '', url) } catch { /* file:// can restrict history changes. */ }
  applyLanguage()
})
search.addEventListener('input', filterNavigation)
document.querySelector('#print-page').addEventListener('click', () => window.print())
document.querySelectorAll('pre').forEach((pre) => {
  const button = document.createElement('button')
  button.type = 'button'
  button.className = 'copy-code'
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(pre.querySelector('code').textContent)
      button.textContent = language === 'zh' ? '已复制' : 'Copied'
    } catch {
      const selection = window.getSelection()
      const range = document.createRange()
      range.selectNodeContents(pre.querySelector('code'))
      selection.removeAllRanges()
      selection.addRange(range)
      button.textContent = language === 'zh' ? '已选中，请复制' : 'Selected; copy manually'
    }
  })
  pre.append(button)
})
if (window.matchMedia('(max-width: 820px)').matches) document.querySelector('.navigation').open = false
applyLanguage()
