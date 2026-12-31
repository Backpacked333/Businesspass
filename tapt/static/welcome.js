import {api, failure, field, form, h, primary, qrImage, show} from './ui.js'

const token = location.hash.slice(1)

async function start() {
  try {
    const invite = await api('/api/welcome', {token})
    const operator = invite.role === 'operator'
    show(h('section', {className: 'panel'}, h('h1', {}, 'Set up your sign-in'), h('p', {}, invite.email), form([
      h('input', {type: 'email', name: 'username', value: invite.email, autocomplete: 'username', hidden: true, readOnly: true}),
      field('New password', 'password', {type: 'password', minlength: '10', maxlength: '200', required: true,
        autocomplete: 'new-password'}, 'At least 10 characters'),
      operator && h('fieldset', {}, h('legend', {}, 'Authenticator app'),
        h('p', {}, 'Scan this with an app such as Google Authenticator or 1Password, then enter the code it shows.'),
        qrImage(invite.qr, 'Authenticator setup code'),
        h('details', {}, h('summary', {}, 'Can’t scan it?'), h('p', {}, 'Enter this key by hand:'),
          h('code', {className: 'copyable'}, invite.secret)),
        field('6-digit code', 'code', {inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: '7', required: true})),
      primary('Save and continue'),
    ], async ({password, code = ''}) => {
      await api('/api/welcome/finish', {token, password, code})
      location.assign('/login#ready')
    })))
  } catch (problem) {
    if (problem.code !== 'link_used') return failure(problem, start)
    show(h('section', {className: 'panel'}, h('h1', {}, 'This link has expired'), h('p', {}, problem.message),
      h('p', {}, h('a', {href: '/login'}, 'Go to sign-in'))))
  }
}
start()
