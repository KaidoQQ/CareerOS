// Count page loads, not people. Never read a referrer or persist an identifier.
(() => {
  const script = document.currentScript
  const params = new URLSearchParams(location.search)
  const disabled = navigator.globalPrivacyControl || navigator.doNotTrack === '1' ||
    params.get('metrics') === 'off'
  const tag = params.get('utm_source')
  const sources = ['linkedin', 'reddit', 'devto', 'github', 'hn', 'producthunt']
  const source = sources.includes(tag) ? tag : 'other'
  const count = event => {
    if (disabled) return
    fetch(script.dataset.endpoint, {
      method: 'POST', credentials: 'omit', redirect: 'error',
      referrerPolicy: 'no-referrer', keepalive: true,
      body: event + ':' + source
    }).catch(() => {})
  }
  const beta = script.dataset.page === 'beta'
  if (beta && !disabled) document.querySelector('#request-beta')?.setAttribute('data-source', source)
  if (disabled || source !== 'other') {
    for (const link of document.querySelectorAll('a[href="beta.html"],a[href="index.html"]')) {
      link.href += disabled ? '?metrics=off' : '?utm_source=' + source
    }
  }
  const start = () => {
    count(beta ? 'beta' : 'home')
    document.addEventListener('click', event => {
      if (!event.defaultPrevented && event.target.closest('a[href^="demo.html"]')) count('demo_click')
    })
  }
  if (document.prerendering) document.addEventListener('prerenderingchange', start, {once:true})
  else start()
})()
