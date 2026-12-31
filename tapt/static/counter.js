// The shop's counter: pair the device, choose who is working, then scan.
import {$, api, ApiError, ask, cardView, celebrate, failure, field, form, h, icon, link, newKey, paint, primary, qrImage, show as put,
  points, spaced, tintBar} from './ui.js'

const PENDING = 'pending'  // An action whose reply never arrived. Survives a reload.
let state, stream, looping = false, undoTimer

const pending = {
  get: () => JSON.parse(sessionStorage.getItem(PENDING) || 'null'),
  set: value => sessionStorage.setItem(PENDING, JSON.stringify(value)),
  clear: () => sessionStorage.removeItem(PENDING),
}

async function start() {
  const token = location.pathname === '/pair' && location.hash.slice(1)
  if (token) {
    history.replaceState(null, '', '/pair')
    return pairScreen(token)
  }
  try {
    state = await api('/api/counter')
  } catch (problem) {
    if (problem.code === 'not_paired') return unpairedScreen()
    return failure(problem, start)
  }
  if (location.pathname !== '/counter') history.replaceState(null, '', '/counter')
  document.title = `${state.shop.name} counter`
  paint(document.body, state.shop)
  $('#place').textContent = state.shop.name
  $('#out').hidden = !state.staff
  $('#out').textContent = state.staff ? `Sign out ${state.staff}` : ''
  if (!state.staff) return staffScreen()
  if (state.shop.status === 'paused') return pausedScreen()
  if (pending.get()) return lostReplyScreen()
  scanScreen()
}

/** Every screen starts plain. Only a finished stamp, points or reward fills the display with color. */
const show = (...parts) => {
  document.body.classList.remove('won', 'dim')
  tintBar()
  put(...parts)
}

/** The camera gets a dark room, so the picture stands out. */
const showDark = (...parts) => {
  show(...parts)
  document.body.classList.add('dim')
  tintBar()
}

/** Big keys for touch screens. The device's own keyboard stays closed, and a real one still works. */
function keypad(input, decimal = false) {
  input.inputMode = 'none'
  const press = key => {
    const next = key ? input.value + key : input.value.slice(0, -1)
    if (next.length > input.maxLength || decimal && !/^\d{0,5}(\.\d{0,2})?$/.test(next)) return
    input.value = next
    input.dispatchEvent(new Event('input', {bubbles: true}))
  }
  const key = (label, value, name) => h('button', {type: 'button', 'aria-label': name, onpointerdown: event => event.preventDefault(),
    onclick: () => press(value)}, label)
  return h('div', {className: 'keypad', role: 'group', 'aria-label': 'Number pad'}, [...'123456789'].map(n => key(n, n)),
    decimal ? key('.', '.', 'Point') : h('span'), key('0', '0'), key(icon('erase'), '', 'Delete'))
}

const panel = (...children) => h('section', {className: 'panel'}, children)

function pairScreen(token) {
  show(panel(h('h1', {}, 'Use this device at the counter?'),
    h('p', {}, 'Once a staff member enters their PIN, it can add visits and use rewards.'),
    form([primary('Set up this device')], async () => {
      await api('/api/counter/pair', {token})
      await start()
    })))
}

function unpairedScreen() {
  show(panel(h('h1', {}, 'Set up this counter'),
    h('p', {}, 'The shop owner opens Counter in their dashboard and chooses Add a device. Then scan that QR code here.'),
    primary('Scan the setup code', scanSetup),
    h('p', {}, h('a', {href: '/login'}, 'Owner sign-in'))))
}

/** Pair from inside the page. An app on the home screen can't be opened by a scanned link. */
function scanSetup() {
  const here = text => URL.canParse(text) && new URL(text).origin === location.origin && text.match(/\/pair#([\w-]{20,})$/)?.[1]
  const [view, status, begin] = viewfinder(here, pairScreen, 'Point the camera at the code in the owner’s dashboard.',
    'That isn’t a setup code. Ask the owner to choose Add a device.', () => 'Or open the setup link in this browser.')
  showDark(h('section', {className: 'panel scan'}, h('h1', {className: 'quiet'}, 'Scan the setup code'), view, status, link('Cancel', unpairedScreen)))
  begin()
}

function pausedScreen() {
  show(panel(h('h1', {}, 'Loyalty program paused'), h('p', {}, 'Cards keep their balance and can’t be used for now.'),
    primary('Check again', start)))
}

function staffScreen() {
  if (!state.people.length) return show(panel(h('h1', {}, 'Add your team first'),
    h('p', {}, 'The shop owner can add staff and their PINs under Counter in the dashboard.'), primary('Check again', start)))
  show(panel(h('h1', {}, 'Who’s at the counter?'), h('div', {className: 'people'}, state.people.map(person =>
    h('button', {className: 'secondary', type: 'button', onclick: () => pinScreen(person)},
      h('span', {className: 'face', 'aria-hidden': 'true'}, [...person.name][0]), person.name)))))
}

function pinScreen(person) {
  const entry = field('PIN', 'pin', {type: 'password', inputmode: 'numeric', pattern: '[0-9]{4,6}', maxlength: '6', required: true,
      autocomplete: 'off', title: '4 to 6 digits'})
  show(panel(h('div', {className: 'greet'}, h('span', {className: 'face', 'aria-hidden': 'true'}, [...person.name][0]), h('h1', {}, `Hi, ${person.name}`)), form([
    entry, keypad(entry.querySelector('input')), primary('Sign in'),
  ], async ({pin}) => {
    await api('/api/counter/login', {staff_id: person.id, pin})
    await start()
  }), link('Someone else', staffScreen)))
  $('input').focus()
}

// --- scanning ------------------------------------------------------------------

function scanScreen(message = '') {
  clearInterval(undoTimer)
  pending.clear()
  const [view, status, begin] = viewfinder(cardCode, code => visit({code}, {}, true), message || 'Point the camera at the customer’s QR code.',
    'That QR code isn’t a loyalty card. Ask the customer to open their card.', () => {
      const typing = $('details')
      typing.open = true
      typing.querySelector('summary').hidden = true
      return 'Type the code instead.'
    })
  showDark(h('section', {className: 'panel scan'}, h('h1', {className: 'quiet'}, 'Scan a card'),
    view, status,
    h('details', {}, h('summary', {}, 'Type the code instead'), form([
      field('Card code', 'code', {maxlength: '20', autocapitalize: 'characters', autocomplete: 'off', spellcheck: 'false', required: true}),
      primary('Continue'),
    ], ({code}) => visit({code}, {}, true))),
    link('Customer lost their card', findScreen)))
  begin()
}

/** A camera view. `read` pulls what we want out of a QR code's text, and `found` gets it once. */
let resume
function viewfinder(read, found, prompt, refusal, blocked) {
  const video = h('video', {muted: true, playsinline: true, 'aria-label': 'Camera view'})
  const status = h('p', {className: 'scan-status', role: 'status'}, prompt)
  resume = () => camera(video, status, read, found, refusal, blocked)
  return [h('div', {className: 'viewfinder'}, video), status, resume]
}

async function camera(video, status, read, found, refusal, blocked) {
  stopCamera()
  try {
    if (!navigator.mediaDevices?.getUserMedia) throw new DOMException('', 'NotSupportedError')
    const opened = await navigator.mediaDevices.getUserMedia({audio: false,
      video: {facingMode: {ideal: 'environment'}, width: {ideal: 1280}, height: {ideal: 720}}})
    if (!video.isConnected) return opened.getTracks().forEach(track => track.stop())
    stream = opened
    video.srcObject = stream
    await video.play()
  } catch (problem) {
    if (!video.isConnected) return
    video.parentElement.hidden = true
    const instead = blocked()
    status.textContent = `${problem.name === 'NotAllowedError' ? 'Camera access is off. Allow it in the browser’s settings for this site.'
      : 'This device’s camera isn’t available.'} ${instead}`
    return
  }
  looping = true
  const canvas = document.createElement('canvas')
  const context = canvas.getContext('2d', {willReadFrequently: true})
  let rejected = ''
  const look = () => {
    if (!looping || !video.isConnected) return stopCamera()
    if (video.videoWidth) {
      const scale = Math.min(1, 720 / Math.max(video.videoWidth, video.videoHeight))
      canvas.width = Math.round(video.videoWidth * scale)
      canvas.height = Math.round(video.videoHeight * scale)
      context.drawImage(video, 0, 0, canvas.width, canvas.height)
      const image = context.getImageData(0, 0, canvas.width, canvas.height)
      const text = window.jsQR(image.data, image.width, image.height, {inversionAttempts: 'dontInvert'})?.data
      if (text) {
        const wanted = read(text)
        if (wanted) {
          stopCamera()
          navigator.vibrate?.(60)
          return found(wanted)
        }
        if (rejected !== text) {
          rejected = text
          status.textContent = refusal
        }
      }
    }
    setTimeout(look, 100)
  }
  look()
}

function stopCamera() {
  looping = false
  stream?.getTracks().forEach(track => track.stop())
  stream = null
}

/** Accept a card's own QR code, or the private link behind it. */
function cardCode(text) {
  return text.match(/^(?:https?:\/\/[^\s#]+\/s\/[a-z0-9-]+#)?([A-HJ-NP-Z2-9]{12})$/)?.[1]
}

// --- actions ---------------------------------------------------------------------

/** Send an action once. The same key is reused until the server has answered. `about` is what the screen showed. */
async function act(path, body, about = {}) {
  const action = {path, body: {key: newKey(), ...body}, about}
  pending.set(action)
  busy()
  try {
    const result = await api(path, action.body)
    pending.clear()
    if (result.send) api('/api/counter/send', {}).catch(() => {})  // Wallet cards update on their own time.
    return result
  } catch (problem) {
    if (!(problem instanceof ApiError)) throw problem
    if (problem.status === 0 || problem.status >= 500) lostReplyScreen()
    else if (problem.status === 401) await start()  // Kept, and offered again after the PIN.
    else {
      pending.clear()
      throw problem
    }
    return null
  }
}

function busy() {
  stopCamera()
  clearInterval(undoTimer)
  const main = $('main')
  main.setAttribute('aria-busy', 'true')
  main.querySelectorAll('button').forEach(button => { button.disabled = true })
}

/** `extra` is what staff added: a receipt, a sale total, or going ahead despite a warning. */
const visit = (card, extra = {}, scanned = false) =>
  send('/api/counter/stamp', {code: card.code, scanned, ...extra}, {card, extra})

const useReward = (card, prize, receipt = '') =>
  send('/api/counter/redeem', {code: card.code, receipt, prize_id: prize?.id, cost: prize?.cost}, {card, prize, redeeming: true})

async function send(path, body, about) {
  try {
    settle(await act(path, body, about), body.code)
  } catch (problem) {
    refused(problem, about)
  }
}

function settle(result, code) {
  $('main').removeAttribute('aria-busy')
  if (!result) return
  if (result.shop) state.shop = result.shop
  if (result.ask === 'amount') return amountScreen(result.card)
  if (result.ask === 'reward') return rewardScreen(result.card)
  if (result.ask === 'receipt') return receiptScreen(result.card)
  if (result.action === 'undo') return doneScreen('Undone', 'The card is back to how it was.', result)
  if (result.action === 'redeem') return doneScreen(`Give them: ${result.prize ?? state.shop.reward}`, 'The reward is used and off the card.', result)
  if (result.action === 'visit' && result.points) return doneScreen(`${points(result.points)} added`, `They have ${points(result.card.points)}.`, result)
  if (result.earned) return doneScreen('Reward earned', `That’s stamp ${result.card.goal}. They’ve earned: ${state.shop.reward}.`, result)
  if (result.action === 'visit') return doneScreen('Stamp added', `${result.card.goal - result.card.stamps} to go.`, result)
  if (result.action === 'replace') return replacedScreen(result)
  scanScreen(`Card ${code?.slice(-4) ?? ''} updated.`)
}

function refused(problem, {card: seen, extra = {}, prize, redeeming} = {}) {
  $('main').removeAttribute('aria-busy')
  if (!(problem instanceof ApiError)) throw problem
  const latest = problem.data.card ?? seen
  const card = problem.data.card && cardView(state.shop, problem.data.card)
  if (problem.code === 'too_soon') return show(card, panel(h('h1', {}, state.shop.kind === 'points' ? 'Already used just now' : 'Already stamped'), h('p', {}, problem.message),
    primary('Scan next customer', () => scanScreen()),
    link(state.shop.kind === 'points' ? 'Add the points anyway' : 'Add another stamp anyway', () => visit(latest, {...extra, override: true}))))
  if (problem.code === 'prize_changed') state.shop.prizes = problem.data.prizes
  const receipt = ['receipt_needed', 'receipt_used'].includes(problem.code)
  if (receipt) state.shop.require_receipt = true
  if (receipt && redeeming) return confirmReward(latest, prize, problem.message)  // Never turn a reward into a stamp.
  if (['prize_changed', 'bad_amount', 'too_small'].includes(problem.code) || receipt && extra.amount)
    return amountScreen(latest, problem.message, extra)
  if (receipt) return receiptScreen(latest, problem.message, extra)
  show(card, panel(h('h1', {}, problem.code === 'no_card' ? 'Card not found' : 'That didn’t work'),
    h('p', {}, problem.message), primary('Scan again', () => scanScreen())))
}

function rewardScreen(card) {
  show(cardView(state.shop, card), panel(h('h1', {}, `Reward ready: ${state.shop.reward}`),
    primary('Use the reward', () => confirmReward(card)),
    h('button', {className: 'secondary', type: 'button', onclick: () => state.shop.require_receipt
      ? receiptScreen(card) : visit(card)}, 'Add a stamp instead'),
    link('Cancel', () => scanScreen())))
}

/** Points: type the sale total, or use a reward the customer can afford. */
function amountScreen(card, problem = '', extra = {}) {
  const {prizes, points_per_dollar: rate, require_receipt} = state.shop
  const affordable = prizes.filter(prize => prize.cost <= card.points)
  const next = prizes.find(prize => prize.cost > card.points)
  const add = primary('Add points')
  const amount = field('Sale total', 'amount', {inputmode: 'decimal', required: true, maxlength: '9', autocomplete: 'off', placeholder: '12.50',
    pattern: '\\$? ?[0-9]{1,5}(\\.[0-9]{1,2})?', title: 'An amount such as 12.50', value: extra.amount ?? '', oninput: event => {
      const match = event.target.value.trim().match(/^\$? ?(\d{1,5})(?:\.(\d{1,2}))?$/)
      const cents = match ? Number(match[1]) * 100 + Number((match[2] ?? '').padEnd(2, '0')) : 0
      add.firstChild.data = cents ? `Add ${points(Math.floor(cents * rate / 100))}` : 'Add points'
    }})
  show(card.points !== undefined && cardView(state.shop, card, true), panel(h('h1', {}, 'Add points'),
    problem && h('p', {className: 'error', role: 'alert'}, problem),
    form([require_receipt && receiptField(), amount, keypad(amount.querySelector('input'), true), add],
      ({amount, receipt = ''}) => visit(card, {amount, receipt})),
    affordable.length > 0 && h('section', {className: 'use'}, h('h2', {}, 'Or use a reward'), affordable.map(prize =>
      h('button', {className: 'secondary', type: 'button', onclick: () => confirmReward(card, prize)}, h('span', {}, prize.name), points(prize.cost)))),
    next && card.points !== undefined && h('p', {}, `${points(next.cost - card.points)} more for ${next.name}.`),
    link('Cancel', () => scanScreen())))
  $('[name=amount]').focus()
}

function confirmReward(card, prize, problem = '') {
  show(cardView(state.shop, card, true), panel(h('h1', {}, `Use 1 ${prize?.name ?? state.shop.reward}?`),
    h('p', {}, prize ? `This takes ${points(prize.cost)}. Do it as you hand it over.` : 'Do this as you hand it over.'),
    problem && h('p', {className: 'error', role: 'alert'}, problem), form([
      state.shop.require_receipt && receiptField(),
      primary('Yes, use it now'),
    ], ({receipt = ''}) => useReward(card, prize, receipt)), link('Cancel', () => scanScreen())))
}

const receiptField = () => field('Receipt number', 'receipt', {maxlength: '64', required: true, autocomplete: 'off', spellcheck: 'false'})

function receiptScreen(card, problem = '', extra = {}) {
  show(card.stamps !== undefined && cardView(state.shop, card), panel(h('h1', {}, 'Add a stamp'),
    problem && h('p', {className: 'error', role: 'alert'}, problem),
    form([receiptField(), primary('Add stamp')], ({receipt}) => visit(card, {...extra, receipt})),
    link('Cancel', () => scanScreen())))
  $('input').focus()
}

function doneScreen(title, text, result) {
  const undo = result.action !== 'undo' && link('', async () => {
    try {
      settle(await act('/api/counter/undo', {event_id: result.event_id}))
    } catch (problem) {
      refused(problem)
    }
  })
  const affordable = result.action === 'visit' && state.shop.kind === 'points'
    && state.shop.prizes.some(prize => prize.cost <= result.card.points)
  const before = result.action === 'visit' && !result.points ? {stamps: result.card.stamps - 1, rewards: result.card.rewards - result.earned} : null
  show(cardView(state.shop, result.card, true, before), panel(h('h1', {className: 'done'}, icon('tick'), title), h('p', {}, text),
    primary('Scan next customer', () => scanScreen()),
    result.earned && h('button', {className: 'secondary', type: 'button', onclick: () => confirmReward(result.card)}, 'Use it now'),
    affordable && h('button', {className: 'secondary', type: 'button', onclick: () => amountScreen(result.card)}, 'Use a reward'),
    undo))
  document.body.classList.toggle('won', Boolean(undo))
  tintBar()
  navigator.vibrate?.(result.earned ? [40, 60, 40, 60, 120] : 40)
  if (result.earned) celebrate(state.shop)
  if (!undo) return
  const ends = Date.now() + state.undo_seconds * 1000
  const count = () => {
    const left = Math.ceil((ends - Date.now()) / 1000)
    if (left <= 0) {
      clearInterval(undoTimer)
      return undo.remove()
    }
    undo.textContent = `Undo (${left})`
    undo.setAttribute('aria-label', 'Undo this')
  }
  clearInterval(undoTimer)
  undoTimer = setInterval(count, 1000)
  count()
}

function lostReplyScreen() {
  const action = pending.get()
  $('main').removeAttribute('aria-busy')
  show(panel(h('h1', {}, 'Not sure that went through'),
    h('p', {}, 'The connection dropped before we got an answer. Trying again is safe and never counts twice.'),
    primary('Try again', () => send(action.path, action.body, action.about)),
    link('Skip it', async () => {
      if (await ask('Skip this one?', 'It may or may not have been saved. The customer’s card shows the current count.', 'Skip it')) scanScreen()
    })))
}

// --- lost cards --------------------------------------------------------------------

function findScreen() {
  stopCamera()
  const results = h('div', {className: 'results', 'aria-live': 'polite'})
  show(panel(h('h1', {}, 'Find a lost card'), h('p', {}, 'This works if they gave an email when they joined. Ask them to say it in full.'),
    form([field('Email', 'email', {type: 'email', required: true, maxlength: '254', autocomplete: 'off'}), primary('Find card')],
      async ({email}) => {
        const {members} = await api('/api/counter/find', {email})
        results.replaceChildren(...members.length ? members.map(member => h('div', {className: 'row'},
          h('div', {}, h('strong', {}, member.name || 'No name given'),
            h('small', {}, `${member.visits} visits, joined ${new Date(member.joined_at).toLocaleDateString()}`)),
          h('button', {className: 'secondary', type: 'button', onclick: () => replaceCard(member)}, 'Replace card')))
          : [h('p', {}, 'No card uses that email. They can join again to start a new one.')])
      }), results, link('Back to scanning', () => scanScreen())))
}

async function replaceCard(member) {
  if (!await ask('Replace this card?', 'Everything on it moves to a new code. The old card stops working right away.', 'Replace card')) return
  try {
    settle(await act('/api/counter/replace', {member_id: member.id}))
  } catch (problem) {
    refused(problem)
  }
}

function replacedScreen(result) {
  show(panel(h('h1', {}, 'New card ready'), h('p', {}, 'Ask the customer to scan this with their phone’s camera.'),
    qrImage(result.qr, 'QR code that opens the new card'), h('code', {className: 'code'}, spaced(result.card.code)),
    primary('Done', () => scanScreen())))
}

$('#out').addEventListener('click', async () => {
  stopCamera()
  await api('/api/counter/logout', {}).catch(() => {})
  start()
})
document.addEventListener('visibilitychange', () => {
  if (document.hidden) return stopCamera()
  const video = $('video')
  if (video && !stream) resume()
})
navigator.wakeLock?.request('screen').catch(() => {})
start()
