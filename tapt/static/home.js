// All shops at a glance. Operators can also create shops and manage who signs in.
import {$, api, ask, day, dialog, engraving, failure, field, form, h, icon, link, paint, primary, shareLink, show, signIn,
  product, toast} from './ui.js'
import {brandFields, number, percent, preview, shopValues, timezones} from './fields.js'
import {connections} from './wallet.js'

const signOut = async () => {
  await api('/api/logout', {}).catch(() => {})
  location.assign('/login')
}
$('#out').addEventListener('click', signOut)

async function load() {
  let data
  try {
    data = await api('/api/home')
  } catch (problem) {
    return signIn(problem) || failure(problem, load)
  }
  $('#out').hidden = false
  const operator = data.account.role === 'operator'
  if (!operator && data.shops.length === 1) return location.replace(`/manage/${data.shops[0].slug}`)
  render(data, operator)
}

/** Run a change, then redraw from the server's answer. */
async function change(path, body, done) {
  try {
    const result = await api(path, body)
    if (done) toast(done)
    await load()
    return result
  } catch (problem) {
    if (!signIn(problem)) toast(problem.message)
  }
}

const sum = (shops, key) => shops.reduce((total, shop) => total + shop[key], 0)
const tile = (label, value) => h('div', {}, h('dt', {}, label), h('dd', {}, value))

function render({shops, accounts, wallet}, operator) {
  const quiet = shops.filter(shop => shop.quiet)
  show(h('div', {className: 'hero'}, engraving('tapt'), h('div', {className: 'title'}, h('h1', {}, operator ? 'All shops' : 'Your shops'),
      operator && h('button', {className: 'primary', type: 'button', onclick: newShop}, icon('plus'), 'Add a shop')),
    shops.length > 0 && h('dl', {className: 'tiles'}, tile('Shops', number(shops.length)), tile('Members', number(sum(shops, 'members'))),
      tile('Visits, last 7 days', number(sum(shops, 'visits_7'))), tile('Rewards used, last 30 days', number(sum(shops, 'redeemed_30'))))),
    operator && walletNotices(wallet),
    quiet.length > 0 && h('p', {className: 'notice'}, quiet.length === 1
      ? `${quiet[0].name} has had no visits in the last 7 days. It may be worth a call.`
      : `${quiet.length} shops have had no visits in the last 7 days: ${quiet.map(shop => shop.name).join(', ')}.`),
    shops.length ? shopTable(shops, operator) : h('section', {className: 'panel'}, h('h2', {}, 'No shops yet'),
      h('p', {}, operator ? 'Add the first one to get its join page and counter sign.' : `Ask ${product} to give you access to your shop.`)),
    operator && h('section', {}, h('h2', {}, 'Phone wallets'),
      h('p', {}, 'Lets customers keep their card in Apple Wallet or Google Wallet. Connect each one once, then turn it on for a shop from that shop’s page.'),
      connections(wallet.shared, load)),
    operator && people(accounts))
}

/** Wallet problems an operator can fix. Quiet when nothing is connected. */
function walletNotices({shared, attention, late, schedule, badges}) {
  const name = {apple: 'Apple Wallet', google: 'Google Wallet'}
  const notes = attention.map(each => {
    const what = `${name[each.platform]}${each.name ? ` for ${each.name}` : ''}`
    if (each.problem) return `${what} needs attention: ${each.problem}`
    return new Date(each.expires_at) < new Date() ? `${what} stopped updating on ${day(each.expires_at)}, when its certificate ran out. Renew it below.`
      : `${what} needs a new certificate before ${day(each.expires_at)}. Renew it below.`
  })
  if (late) notes.push(`${number(late)} saved ${late === 1 ? 'card is' : 'cards are'} waiting to update. We keep trying.`)
  const on = Object.keys(name).filter(platform => shared[platform].state === 'ready')
  if (on.length && !schedule) notes.push('The every-minute wallet check isn’t set up, so late updates won’t be retried. See the runbook.')
  const plain = on.filter(platform => !badges.includes(platform))
  if (plain.length) notes.push(`Before customers use ${plain.map(platform => name[platform]).join(' and ')}, add the official artwork for the button${plain.length > 1 ? 's' : ''}. See the runbook.`)
  return notes.map(text => h('p', {className: 'notice'}, text))
}

/** Visits a day as small bars. The numbers beside it say the same in words. */
function trend(shop) {
  const top = Math.max(1, ...shop.trend)
  return paint(h('span', {className: 'trend', role: 'img', 'aria-label': `Daily visits, oldest first: ${shop.trend.join(', ')}`}, shop.trend.map(visits => {
    const bar = h('i')
    bar.style.height = `${Math.max(6, 100 * visits / top)}%`
    return bar
  })), shop)
}

function shopTable(shops, operator) {
  const cell = (label, value) => h('td', {'data-label': label}, value)
  return h('div', {className: 'scroll'}, h('table', {className: 'stack'},
    h('caption', {className: 'hidden'}, 'Shops'),
    h('thead', {}, h('tr', {}, ['Shop', 'Members', 'Visits 7 days', 'Visits 30 days', 'Last 14 days', 'Repeat rate', 'Last visit', operator && 'Actions']
      .filter(Boolean).map(label => h('th', {scope: 'col'}, label)))),
    h('tbody', {}, shops.map(shop => h('tr', {},
      h('th', {scope: 'row'}, paint(h('span', {className: 'swatch', 'aria-hidden': 'true'}), shop),
        h('a', {href: `/manage/${shop.slug}`}, shop.name),
        shop.status === 'paused' ? h('span', {className: 'badge'}, 'Paused') : shop.quiet && h('span', {className: 'badge warn'}, 'Quiet')),
      cell('Members', number(shop.members)), cell('Visits, 7 days', number(shop.visits_7)),
      cell('Visits, 30 days', number(shop.visits_30)), cell('Last 14 days', trend(shop)), cell('Repeat rate', percent(shop.repeaters, shop.visitors)),
      cell('Last visit', shop.last_visit ? new Date(shop.last_visit).toLocaleDateString(undefined, {month: 'short', day: 'numeric'}) : 'None yet'),
      operator && h('td', {className: 'plain'}, h('div', {className: 'actions'}, link('Invite owner', () => invite(shop)),
        link(shop.status === 'paused' ? 'Resume' : 'Pause', () => pause(shop)))))))))
}

async function pause(shop) {
  const pausing = shop.status === 'active'
  if (pausing && !await ask(`Pause ${shop.name}?`,
    'New joins, stamps and rewards stop until you resume it. Customers can still see their cards.', 'Pause shop')) return
  change(`/api/admin/shops/${shop.slug}/status`, {status: pausing ? 'paused' : 'active'},
    pausing ? `${shop.name} is paused` : `${shop.name} is running again`)
}

function personForm(action, send) {
  return form([field('Email', 'email', {type: 'email', required: true, maxlength: '254', autocomplete: 'off'}),
    field('Name (optional)', 'name', {maxlength: '60', autocomplete: 'off'}), primary(action)], async values => {
    const made = await send(values)
    if (!made) return
    const {link: url} = made
    $('dialog').close()
    await load()
    if (url) giveLink(values.email, url)
    else toast('They can use this shop with the sign-in they already have.')
  })
}
const giveLink = (email, url) => shareLink('Send them this link',
  `It lets ${email} choose a password. It works once and expires in 72 hours, so send it to them privately.`, url)

const invite = shop => dialog(`Invite the owner of ${shop.name}`,
  personForm('Create invite', async values => {
    const path = `/api/admin/shops/${shop.slug}/owners`
    try {
      return await api(path, values)
    } catch (problem) {
      if (problem.code !== 'confirm_owner') throw problem
      $('dialog').close()
      if (await ask(`Give them ${shop.name}?`, problem.message, 'Give access')) {
        const made = await change(path, {...values, confirmed: true})
        if (made?.link) giveLink(values.email, made.link)
        else if (made) toast('They can use this shop with the sign-in they already have.')
      }
    }
  }))

function people(accounts) {
  return h('section', {}, h('div', {className: 'title'}, h('h2', {}, 'People'),
      h('button', {className: 'secondary', type: 'button', onclick: () => dialog('Add an operator', h('div', {},
        h('p', {}, 'Operators can open and change every shop.'),
        personForm('Create invite', values => api('/api/admin/operators', values))))}, 'Add an operator')),
    accounts.map(person => h('div', {className: 'row'},
      h('div', {}, h('strong', {}, person.name || person.email),
        h('small', {}, [person.name && person.email, person.role === 'operator' ? 'Operator' : person.shops.map(shop => shop.name).join(', ') || 'No shops',
          person.disabled ? 'Access off' : !person.ready && 'Hasn’t set a password yet'].filter(Boolean).join(' · '))),
      h('div', {className: 'actions'},
        !person.disabled && link('New sign-in link', async () => {
          if (!await ask('Make a new sign-in link?', `${person.email} can use it to choose a new password. Their current one works until they do.`, 'Make link')) return
          const result = await change(`/api/admin/accounts/${person.id}/reset`, {})
          if (result) giveLink(person.email, result.link)
        }),
        person.shops.map(shop => link(`Remove from ${shop.name}`, async () => {
          if (await ask(`Remove from ${shop.name}?`, `${person.email} can’t open this shop any more. Any other shops they have stay.`, 'Remove'))
            change(`/api/admin/shops/${shop.slug}/owners/${person.id}/remove`, {}, `They no longer have ${shop.name}`)
        })),
        link(person.disabled ? 'Turn access on' : 'Turn access off', async () => {
          if (!person.disabled && !await ask('Turn off access?', `${person.email} is signed out everywhere and can’t sign in again until you turn it back on.`, 'Turn off access')) return
          change(`/api/admin/accounts/${person.id}/access`, {allowed: person.disabled}, person.disabled ? 'Access is on' : 'Access is off')
        })))))
}

const slugify = name => name.normalize('NFKD').replace(/[^\w\s-]/g, '').trim().toLowerCase().replace(/[\s_-]+/g, '-').slice(0, 40).replace(/-$/, '')

function newShop() {
  const shop = {slug: '', name: '', kind: 'punch', goal: 8, reward: '', points_per_dollar: 1, prizes: [], color: '#153821', accent: '#def893', logo_tag: '',
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone}
  let typed = false
  const address = field('Web address', 'slug', {required: true, minlength: '3', maxlength: '40', pattern: '[a-z0-9][a-z0-9\\-]*[a-z0-9]',
    autocapitalize: 'none', spellcheck: 'false', title: 'Lowercase letters, digits and hyphens'},
  `Customers see ${location.host}/s/ and then this. It can’t change after the sign is printed.`)
  const node = form([brandFields(shop), address, timezones(shop.timezone), primary('Add shop')], async (values, form) => {
    const {slug} = await api('/api/admin/shops', shopValues(values, form))
    location.assign(`/manage/${slug}#shop`)
  })
  node.elements.slug.addEventListener('input', () => { typed = true })
  node.elements.name.addEventListener('input', event => { if (!typed) node.elements.slug.value = slugify(event.target.value) })
  show(h('button', {className: 'link back', type: 'button', onclick: load}, icon('back'), 'All shops'), h('h1', {}, 'Add a shop'),
    h('div', {className: 'split'}, node, preview(node, shop)))
}

load()
