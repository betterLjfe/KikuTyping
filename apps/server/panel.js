const form = document.querySelector('form')
const statusLine = document.querySelector('pre')
form.hidden = false
form.onsubmit = async event => {
  event.preventDefault()
  statusLine.textContent = 'Đang đăng nhập…'
  try {
    const response = await fetch('/login', {
      method: 'POST', headers: {'X-Kiku':'1','Content-Type':'application/json'},
      body: JSON.stringify({password: form.querySelector('input').value})
    })
    if (!response.ok) throw Error(response.status === 401 ? 'Mật khẩu không đúng.' : 'HTTP ' + response.status)
    const user = await response.json()
    location.assign(user.role === 'viewer' ? '/questions' : '/learning')
  } catch (error) {
    statusLine.textContent = error.message
  }
}
