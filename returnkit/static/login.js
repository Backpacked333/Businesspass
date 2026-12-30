import {api, field, form, h, primary, show} from './ui.js'

const ready = location.hash === '#ready'
if (ready) history.replaceState(null, '', '/login')
const code = field('Authenticator code', 'code', {inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: '7'},
  'The 6-digit code from your authenticator app')
code.hidden = true

show(h('section', {className: 'panel'}, h('h1', {}, 'Sign in'),
  ready && h('p', {className: 'notice', role: 'status'}, 'Your password is saved. Sign in to continue.'),
  form([
    field('Email', 'email', {type: 'email', autocomplete: 'username', required: true, maxlength: '254'}),
    field('Password', 'password', {type: 'password', autocomplete: 'current-password', required: true, maxlength: '200'}),
    code, primary('Sign in'),
  ], async values => {
    try {
      const {role} = await api('/api/login', values)
      const next = sessionStorage.getItem('next')
      sessionStorage.removeItem('next')
      location.assign(next?.startsWith('/manage/') ? next : role === 'operator' ? '/admin' : '/manage')
    } catch (problem) {
      if (problem.code === 'need_code') code.hidden = false
      throw problem
    }
  }),
  h('p', {className: 'fine'}, 'Forgot your password? Ask Returnkit for a new sign-in link.')))
