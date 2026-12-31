import {api, cardView, field, form, h, primary, product, show} from './ui.js'

const ready = location.hash === '#ready'
if (ready) history.replaceState(null, '', '/login')
const code = field('Authenticator code', 'code', {inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: '7'},
  'The 6-digit code from your authenticator app')
code.hidden = true

const samples = [
  [{slug: 'forma', mark: 'flower-lotus', name: 'Forma Studio', lettering: 'soft', logo_tag: '', kind: 'punch', reward: 'Guest pass', goal: 6, style: 'dots', shape: 'round', fill: 'solid', color: '#ffd84d', color2: '#ffd84d', accent: '#1d1d1f'}, {stamps: 4}],
  [{slug: 'corner', mark: 'shopping-bag', name: 'Corner Market', lettering: 'poster', logo_tag: '', kind: 'points', points_per_dollar: 1, style: 'icons', shape: 'round', fill: 'solid', color: '#c93a22', color2: '#c93a22', accent: '#ffffff',
    prizes: [{name: 'Free coffee', cost: 50}, {name: 'Free lunch', cost: 120}]}, {points: 86}],
  [{slug: 'juniper', mark: 'coffee', name: 'Juniper Coffee', lettering: 'classic', logo_tag: '', kind: 'punch', reward: 'Free coffee', goal: 8, style: 'icons', shape: 'round', fill: 'solid', color: '#0d5a41', color2: '#0d5a41', accent: '#ffffff'}, {stamps: 5}],
]
const fan = h('div', {className: 'fan', 'aria-hidden': 'true', inert: true}, samples.map(([shop, card]) => cardView(shop, card)))

show(fan, h('section', {className: 'panel'}, h('h1', {}, 'Sign in'),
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
  h('p', {className: 'fine'}, `Forgot your password? Ask ${product} for a new sign-in link.`)))
