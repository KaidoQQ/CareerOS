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

const requestDialog = document.querySelector('#request-beta')
if (requestDialog) {
  const application = requestDialog.querySelector('form')
  const send = application.querySelector('button')
  const feedback = application.querySelector('[role=alert]')
  const receipt = requestDialog.querySelector('[role=status]')
  let activeRequest
  document.querySelector('#request-open').onclick = () => requestDialog.showModal()
  document.querySelector('#request-close').onclick = () => requestDialog.close()
  requestDialog.onclose = () => {
    activeRequest?.abort()
    application.reset()
    feedback.textContent = ''
  }
  application.onsubmit = async event => {
    event.preventDefault()
    if (send.disabled) return
    const fields = application.elements
    const data = {
      name:fields.display.value.trim(), email:fields.contact.value.trim(),
      github:fields.github.value.trim(), intro:fields.intro.value.trim(),
      source:requestDialog.dataset.source,
      consent:application.querySelector('[type=checkbox]').checked
    }
    send.disabled = true
    send.textContent = 'Submitting…'
    feedback.textContent = ''
    activeRequest = new AbortController()
    const timer = setTimeout(() => activeRequest.abort(), 15000)
    try {
      const response = await fetch(origin + '/applications', {
        method:'POST', headers:{'Content-Type':'application/json'},
        credentials:'omit', redirect:'error', body:JSON.stringify(data), signal:activeRequest.signal
      })
      if (response.status === 202) {
        application.reset()
        application.hidden = true
        receipt.textContent = 'Request received. We’ll email you if a place opens up. You can close this window.'
        receipt.focus()
      } else if (response.status === 429) {
        feedback.textContent = 'Too many requests. Please wait a minute and try again.'
      } else if (response.status === 400) {
        feedback.textContent = 'Check your name, email and GitHub username. Write at least 10 characters about your plans.'
      } else throw Error()
    } catch {
      if (requestDialog.open) feedback.textContent = 'We couldn’t confirm your request. Please try again later.'
    } finally {
      clearTimeout(timer)
      send.disabled = false
      send.textContent = 'Request invitation'
    }
  }
}
