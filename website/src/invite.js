const dialog = document.querySelector('#invite')
const form = dialog.querySelector('form')
const [email, code] = form.querySelectorAll('input')
const submit = form.querySelector('[type=submit]')
const error = form.querySelector('[role=alert]')
const result = document.querySelector('#invite-result')
const origin = dialog.dataset.origin
let pending

document.querySelector('#invite-open').onclick = () => {
  error.textContent = result.textContent = ''
  dialog.showModal()
}
document.querySelector('#invite-close').onclick = () => dialog.close()
dialog.onclose = () => {
  pending?.abort()
  form.reset()
}
form.onsubmit = async event => {
  event.preventDefault()
  if (submit.disabled) return
  submit.disabled = true
  submit.textContent = 'Checking invitation…'
  error.textContent = ''
  pending = new AbortController()
  const timer = setTimeout(() => pending.abort(), 20000)
  try {
    const response = await fetch(origin + '/exchange', {
      method:'POST', headers:{'Content-Type':'application/json'}, credentials:'omit',
      cache:'no-store', redirect:'error', signal:pending.signal,
      body:JSON.stringify({email:email.value,code:code.value,artifact:dialog.dataset.artifact})
    })
    if (!response.ok) {
      error.textContent = ({
        403:'Check your email and invitation code. Your invitation may have expired.',
        409:'A new version is ready. Refresh this page.',
        429:'Too many attempts. Try again in a minute.'
      })[response.status] || 'Service unavailable. Try again later.'
      return
    }
    const {ticket} = await response.json()
    if (!dialog.open || !/^[a-f0-9]{64}$/.test(ticket)) throw Error()
    const download = document.createElement('form')
    download.method = 'post'
    download.action = origin + '/download'
    const field = document.createElement('input')
    field.type = 'hidden'
    field.name = 'ticket'
    field.value = ticket
    download.append(field)
    document.body.append(download)
    download.submit()
    download.remove()
    dialog.close()
    result.textContent = 'Download requested. Check your browser’s downloads.'
  } catch {
    error.textContent = 'Could not verify access. Try again later.'
  } finally {
    clearTimeout(timer)
    submit.disabled = false
    submit.textContent = 'Download for Windows'
  }
}
