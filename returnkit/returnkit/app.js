const $ = id => document.getElementById(id);
const set = (id, value) => { $(id).textContent = value; };
const show = (id, visible = true) => { $(id).hidden = !visible; };
const panels = ['loading', 'intro', 'member-panel', 'login', 'event', 'result', 'failure'];
const counts = ['members', 'visits', 'repeaters', 'redemptions'];
const fallbackCards = new Map();
const shop = $('shop');
const customer = $('customer');
const receipt = $('receipt');
const pop = $('pop');
const rosette = document.querySelector('.rosette');

let slug = location.pathname === '/join/forma' ? 'forma' : 'juniper';
let info, view, busy = false;
let selected = null; // Set only by a counter lookup or an accepted event for this card.
let confirming = false;
let earnedReceipt = '';
let uncertainReceipt = '';
let lookupVersion = 0;
let totalsVersion = 0;
let sessionTimer, sessionEnds;
let scanVersion = 0;

const studio = () => slug === 'forma';
const reward = () => info.reward.toLowerCase();
const unit = () => studio() ? 'pass' : 'coffee';
const ready = (number, full = false) =>
  number + ' ' + (full ? reward() : unit()) + (number === 1 ? '' : studio() ? 'es' : 's');
const suffix = card => card.member.slice(-4);
const memberPath = code => '/members/' + encodeURIComponent(code);
const messages = (error = '', notice = '') => {
  set('alert', error);
  set('notice', notice);
  show('retry-lookup', false);
};
function panel(id) {
  panels.forEach(name => show(name, name === id));
  messages();
  if (id === 'event' && selected) $('receipt-entry').append($('alert'));
  else $('notice').before($('alert'));
}

async function api(path = '', body) {
  const options = { signal: AbortSignal.timeout(12000) };
  if (body) Object.assign(options, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
  });
  let response, data;
  try {
    response = await fetch('/api/' + slug + path, options);
    data = await response.json();
  } catch {
    throw new Error('Couldn’t reach the local demo. Check that the server is running and try again.');
  }
  if (!response.ok) throw Object.assign(new Error(data.detail), { status: response.status });
  return data;
}

// Writes and navigation are exclusive. Card lookups and totals refreshes can
// run in parallel, and have their own guards against late responses.
async function run(task) {
  if (busy) return;
  busy = true;
  messages();
  const buttons = document.querySelectorAll('button:not(:disabled), select');
  buttons.forEach(el => { el.disabled = true; });
  for (const el of document.querySelectorAll('input')) el.readOnly = true;
  $('work').setAttribute('aria-busy', 'true');
  let focus;
  try {
    focus = await task();
  } catch (error) {
    if (!$('loading').hidden) panel('failure');
    messages(error.message);
  } finally {
    busy = false;
    $('work').removeAttribute('aria-busy');
    buttons.forEach(el => { el.disabled = false; });
    for (const el of document.querySelectorAll('input')) el.readOnly = false;
    updateSubmit();
    if (sessionEnds && Date.now() >= sessionEnds) expire();
    else if (focus) $(focus).focus();
  }
}

for (let i = 0; i < 43; i++) {
  const oval = document.createElementNS(rosette.namespaceURI, 'ellipse');
  for (const [name, value] of Object.entries({
    cx: 120, cy: 120, rx: 115, ry: 49, transform: 'rotate(' + i * 180 / 43 + ' 120 120)'
  })) oval.setAttribute(name, value);
  rosette.append(oval);
}

function tick() {
  const svg = document.createElementNS(rosette.namespaceURI, 'svg');
  const use = document.createElementNS(rosette.namespaceURI, 'use');
  use.setAttribute('href', '#tick');
  svg.setAttribute('viewBox', '0 0 30 30');
  svg.setAttribute('aria-hidden', 'true');
  svg.append(use);
  return svg;
}

function drawCard(label, card = {}, changed = false) {
  const { stamps = 0, rewards = 0 } = card;
  const left = info.goal - stamps;
  set('card-label', label);
  $('preview').toggleAttribute('data-member', !!card.member);
  const slots = $('stamps');
  slots.replaceChildren();
  slots.classList.remove('confirmed');
  slots.setAttribute('aria-hidden', String(!rewards));
  if (rewards) {
    const token = document.createElement('span');
    token.className = 'token';
    token.append(tick(), ready(rewards, true) + ' ready');
    slots.append(token);
  } else {
    for (let n = 1; n <= info.goal; n++) {
      const stamp = document.createElement('span');
      stamp.className = 'stamp';
      if (n <= stamps) {
        stamp.classList.add('stamped');
        stamp.append(tick());
      } else stamp.textContent = n;
      slots.append(stamp);
    }
  }
  set('progress', rewards ? 'Toward the next ' + unit() :
    left + (left === 1 ? ' visit' : ' visits') + ' to a ' + reward());
  set('fraction', stamps + ' / ' + info.goal);
  show('preview');
  if (changed) {
    const target = slots.querySelector('.token') || slots.children[stamps - 1] || slots;
    target.classList.add('confirmed');
  }
}

function savedCode() {
  if (fallbackCards.has(slug)) return fallbackCards.get(slug);
  try { return localStorage.getItem('rk.' + slug) || ''; }
  catch { return ''; }
}

function remember(code) {
  try {
    if (code) localStorage.setItem('rk.' + slug, code);
    else localStorage.removeItem('rk.' + slug);
    fallbackCards.delete(slug);
  } catch {
    fallbackCards.set(slug, code);
  }
}

function offer() {
  panel('intro');
  set('offer', 'A ' + reward() + ' after ' + info.goal + ' visits.');
  drawCard('Loyalty card');
}

function showMember(card) {
  panel('member-panel');
  drawCard('My card · ' + suffix(card), card);
  set('member', card.member.match(/.{4}/g).join(' '));
  const path = '/api/' + slug + memberPath(card.member);
  show('qr-error', false);
  show('qr');
  $('qr').src = path + '/qr.svg';
  for (const key of ['apple', 'google']) {
    show(key, info.wallet[key]);
    if (info.wallet[key]) $(key).href = path + (key === 'apple' ? '/apple.pkpass' : '/google');
  }
  show('wallet', info.wallet.apple || info.wallet.google);
  if (fallbackCards.has(slug)) messages('', 'Storage is off. Copy your code before leaving this page.');
}

async function loadMember(refresh = false) {
  const code = savedCode();
  if (!code) return offer();
  try {
    const card = await api(memberPath(code));
    showMember(card);
    if (refresh && !fallbackCards.has(slug)) messages('', 'Card updated.');
    return refresh ? 'refresh' : undefined;
  } catch (error) {
    if (error.status !== 404) {
      panel('failure');
      show('preview', false);
      messages(error.message + ' Your saved code is still here.');
      return 'retry';
    }
    if (savedCode() === code) remember('');
    offer();
    messages('This card was not found at ' + info.name + '. Join again to get a new card.');
    return 'join';
  }
}

$('qr').onerror = () => {
  if (!$('qr').hasAttribute('src')) return;
  show('qr', false);
  show('qr-error');
};
$('join').onclick = () => run(async () => {
  if (savedCode()) return loadMember();
  const card = await api('/join', {});
  remember(card.member);
  showMember(card);
  return 'copy';
});
$('refresh').onclick = () => run(() => loadMember(true));
$('copy').onclick = async () => {
  const code = $('member').textContent;
  try {
    await navigator.clipboard.writeText(code.replaceAll(' ', ''));
    if ($('member').textContent === code) messages('', 'Code copied. Paste it at the counter.');
  } catch {
    if ($('member').textContent !== code) return;
    window.getSelection().selectAllChildren($('member'));
    messages('', 'Code selected. Use your device’s Copy command.');
  }
};

function clearTransaction() {
  lookupVersion++;
  selected = null;
  confirming = false;
  uncertainReceipt = '';
  earnedReceipt = '';
  customer.value = receipt.value = '';
  receipt.removeAttribute('aria-invalid');
  for (const id of ['selected', 'last', 'summary', 'outcome', 'record-id', 'hint']) set(id, '');
  show('redeem-now', false);
  show('redeem', false);
}

function clearView() {
  clearTransaction();
  clearTimeout(sessionTimer);
  sessionEnds = 0;
  totalsVersion++;
  closeDialog();
  show('preview', false);
  show('shop-stats', false);
  show('stats-warning', false);
  counts.forEach(key => set(key, '–'));
  $('pin').value = '';
  for (const id of ['member', 'card-label', 'progress', 'fraction', 'stamps']) set(id, '');
  $('qr').removeAttribute('src');
  $('apple').removeAttribute('href');
  $('google').removeAttribute('href');
  panel('loading');
}

function openView(target) {
  return run(async () => {
    clearView();
    view = target;
    slug = shop.value;
    document.body.dataset.shop = slug;
    document.body.dataset.view = view;
    $('mine').setAttribute('aria-pressed', view === 'mine');
    $('staff').setAttribute('aria-pressed', view === 'staff');
    $('shop-icon').setAttribute('href', studio() ? '#studio' : '#coffee');
    info = await api();
    document.title = info.name + ' · Returnkit';
    const [first, second] = info.name.split(' ');
    set('first', first);
    set('second', second);
    rosette.toggleAttribute('hidden', !studio());
    show('coffee-art', !studio());
    if (!studio() && !$('coffee-art').src) $('coffee-art').src = '/juniper.png';
    if (view === 'mine') return loadMember();
    if (!info.staff) return signIn();
    return startCounter();
  });
}

function signIn() {
  clearView();
  panel('login');
  set('sign-in-help', 'Use the six-digit PIN for ' + info.name + '.');
  return 'pin';
}

function expire() {
  if (busy) {
    sessionEnds = Date.now();
    return;
  }
  signIn();
  messages('Your staff session ended. Sign in again to continue.');
  $('pin').focus();
}

function startCounter() {
  sessionEnds = Date.now() + info.staff_seconds * 1000;
  sessionTimer = setTimeout(expire, info.staff_seconds * 1000);
  show('shop-stats');
  refreshTotals();
  return newMember();
}

$('login').onsubmit = e => {
  e.preventDefault();
  run(async () => {
    try {
      await api('/login', { pin: $('pin').value });
      info = await api();
      if (!info.staff) throw new Error('Enable cookies to sign in to the counter.');
      return startCounter();
    } catch (error) {
      messages(error.message);
      return 'pin';
    } finally {
      $('pin').value = '';
    }
  });
};
$('out').onclick = () => run(async () => {
  clearTransaction();
  show('preview', false);
  panel('loading');
  try {
    await api('/logout', {});
    return signIn();
  } catch (error) {
    clearView();
    panel('failure');
    messages('Sign-out could not be confirmed. Reopen Counter and try signing out again.');
    return 'retry';
  }
});

async function refreshTotals() {
  const version = ++totalsVersion;
  try {
    const totals = await api('/stats');
    if (version !== totalsVersion) return;
    counts.forEach(key => set(key, totals[key].toLocaleString()));
    show('stats-warning', false);
  } catch (error) {
    if (version !== totalsVersion) return;
    if (error.status === 401) return expire();
    show('stats-warning');
  }
}
$('retry-stats').onclick = refreshTotals;
window.addEventListener('focus', () => {
  if (!busy && !$('shop-stats').hidden) refreshTotals();
});

function updateSubmit() {
  $('visit').disabled = busy || !selected || confirming;
  $('confirm-redeem').disabled = busy || !selected || !confirming;
  // Only the current action may be the form's implicit Enter submission.
  $('visit').type = confirming ? 'button' : 'submit';
  $('confirm-redeem').type = confirming ? 'submit' : 'button';
}

function form() {
  panel('event');
  receipt.removeAttribute('aria-invalid');
  receipt.disabled = !selected;
  receipt.placeholder = selected ? 'Enter receipt number' : 'Select a card first';
  show('selection', !!selected);
  show('code-entry', !selected);
  show('change', !confirming);
  show('receipt-entry', !!selected);
  show('visit', !!selected && !confirming);
  show('redeem', !confirming && selected?.rewards > 0);
  show('confirm-redeem', confirming);
  show('cancel', confirming);
  set('receipt-label', confirming ? 'New receipt number' : 'Receipt number');
  set('action-title', confirming ? 'Use a ' + reward() + '?' : 'Record a visit');
  set('hint', 'Scan or enter a member code to see their card.');
  if (selected) {
    const tail = suffix(selected);
    const oneLeft = selected.stamps + 1 === info.goal;
    set('selected', 'Selected card · ' + tail);
    set('hint', selected.stamps + ' of ' + info.goal + ' stamps.' +
      (oneLeft ? ' One more earns a ' + reward() + '.' : ' Use a new receipt for each visit.'));
    if (confirming) {
      set('hint', 'Confirm one ' + reward() + ' for the card ending ' + tail + '.');
      $('confirm-redeem').querySelector('span').textContent = 'Redeem 1 ' + reward();
    }
    drawCard('Selected · ' + tail, selected);
  }
  updateSubmit();
}

function newMember(next = false) {
  clearTransaction();
  drawCard('Program preview');
  form();
  if (next) {
    set('action-title', 'Ready for a new card');
    set('hint', 'Scan or enter the next member code.');
  }
  return 'customer';
}

function normalize(value) {
  return value.replace(/[\s-]/g, '').toUpperCase();
}

async function lookup() {
  const version = ++lookupVersion;
  const code = normalize(customer.value);
  messages();
  if ($('preview').hasAttribute('data-member')) drawCard('Program preview');
  set('hint', 'Enter the 12 characters shown below the member QR.');
  if (code.length > 12 || /[^A-HJ-NP-Z2-9]/.test(code)) {
    messages('Check the code. Use the 12 letters and digits shown on the card.');
    return;
  }
  if (code.length < 12) return;
  set('hint', 'Checking card…');
  try {
    const card = await api(memberPath(code));
    if (version !== lookupVersion) return;
    selected = card;
    customer.value = '';
    form();
    receipt.focus();
  } catch (error) {
    if (version !== lookupVersion) return;
    set('hint', 'Scan or enter a member code to see their card.');
    messages(error.message);
    show('retry-lookup', error.status !== 404);
  }
}

customer.oninput = () => {
  receipt.value = '';
  lookup();
};
customer.onkeydown = e => {
  if (e.key === 'Enter') {
    e.preventDefault();
    if (normalize(customer.value).length !== 12) messages('Enter the complete 12-character code.');
  }
};
$('retry-lookup').onclick = lookup;
$('change').onclick = $('next-member').onclick = () => $(newMember(true)).focus();

function result(card, number, earned) {
  clearTransaction();
  panel('result');
  const last = 'Last card · ' + suffix(card);
  drawCard(last, card, true);
  set('last', last);
  set('record-id', number);
  set('record-label', earned ? 'Visit recorded' : 'Redemption recorded');
  show('redeem-now', earned);
  $('next-member').className = earned ? 'link secondary' : 'primary';
  if (earned) {
    selected = card;
    earnedReceipt = number;
    set('outcome', info.reward + ' earned');
    set('summary', ready(card.rewards) + (card.rewards === 1 ?
      ' is ready. You can use it now or save it for later.' :
      ' are ready. You can use one now or save them for later.'));
    return 'redeem-now';
  }
  set('outcome', studio() ? 'Pass redeemed' : 'Coffee redeemed');
  set('summary', (card.rewards ? ready(card.rewards) + ' left.' : studio() ? 'No passes left.' : 'No coffees left.') +
    ' This card has ' + card.stamps + ' of ' + card.goal + ' stamps toward the next ' + unit() + '.');
  return 'next-member';
}

function unavailable(message) {
  newMember();
  messages(message + ' Check the card again before recording another action.');
  refreshTotals();
  return 'customer';
}

$('redeem').onclick = $('redeem-now').onclick = () => run(async () => {
  if (!selected) return;
  try {
    const current = await api(memberPath(selected.member));
    if (!current.rewards) return unavailable('No reward available to redeem.');
    selected = current;
    confirming = true;
    receipt.value = '';
    form();
    return 'receipt';
  } catch (error) {
    if (error.status === 404) return unavailable(error.message);
    throw error;
  }
});
$('cancel').onclick = () => {
  if (uncertainReceipt) {
    $(newMember(true)).focus();
    messages('The earlier result is unknown. Check the card before using another receipt.');
  } else if (earnedReceipt) {
    $(result(selected, earnedReceipt, true)).focus();
  } else {
    confirming = false;
    receipt.value = '';
    form();
    receipt.focus();
  }
};

receipt.oninput = () => {
  receipt.removeAttribute('aria-invalid');
  if (!uncertainReceipt) messages();
};

$('event').onsubmit = e => {
  e.preventDefault();
  if (!selected || busy) return;
  const number = receipt.value.trim();
  if (!number) {
    messages('Enter a receipt number.');
    receipt.setAttribute('aria-invalid', 'true');
    receipt.focus();
    return;
  }
  if (uncertainReceipt && number.toUpperCase() !== uncertainReceipt.toUpperCase()) {
    receipt.value = uncertainReceipt;
    messages('The previous result is unknown. Retry with the same number or check the card first.');
    receipt.focus();
    return;
  }
  run(async () => {
    const action = confirming ? 'redeem' : 'visit';
    let card;
    try {
      card = await api('/event', { member: selected.member, action, receipt: number });
    } catch (error) {
      if (error.status === 401) return expire();
      if (error.status === 404 || (error.status === 409 && error.message.startsWith('No reward'))) {
        return unavailable(error.message);
      }
      if (!error.status || error.status >= 500) {
        uncertainReceipt = number;
        show('redeem', false);
        messages('Result unknown. Keep this receipt and retry with the same number. Verify the balance before using another receipt.');
      } else if (uncertainReceipt && error.status === 409) {
        messages(error.message + ' The earlier result is still unknown. Check the card before using another receipt.');
      } else {
        messages(error.message);
        receipt.setAttribute('aria-invalid', 'true');
        receipt.select();
      }
      return 'receipt';
    }
    refreshTotals();
    const recorded = number.toUpperCase();
    if (confirming) return result(card, recorded, false);
    if (card.stamps === 0) return result(card, recorded, true);
    clearTransaction();
    form();
    drawCard('Last card · ' + suffix(card), card, true);
    set('hint', 'Stamp added · ' + recorded + '. Scan or enter the next card.');
    return 'customer';
  });
};

function dialog(id, title) {
  set('dialog-title', title);
  for (const name of ['explain', 'enroll', 'scanner']) show(name, name === id);
  pop.showModal();
}
function stopCamera() {
  scanVersion++;
  const video = $('camera');
  video.srcObject?.getTracks().forEach(track => track.stop());
  video.srcObject = null;
}
function closeDialog() {
  stopCamera();
  if (pop.open) pop.close();
}
pop.onclose = () => { if (!pop.open) stopCamera(); };
$('close').onclick = closeDialog;
$('about').onclick = () => dialog('explain', 'About totals');
$('poster').onclick = () => {
  $('join-qr').src = '/api/' + slug + '/join.svg';
  $('open-enrollment').href = '/join/' + slug;
  dialog('enroll', 'Join ' + info.name);
};

$('scan').onclick = async () => {
  newMember();
  const version = ++scanVersion;
  const video = $('camera');
  const active = () => version === scanVersion && pop.open;
  const manual = () => {
    closeDialog();
    messages('', 'Camera scanning is unavailable. Type or paste the member code, or use a keyboard scanner.');
    customer.focus();
  };
  if (!window.BarcodeDetector || !navigator.mediaDevices?.getUserMedia) return manual();
  dialog('scanner', 'Scan member QR');
  set('scan-info', 'Allow camera access to scan a member’s card.');
  try {
    const detector = new BarcodeDetector({ formats: ['qr_code'] });
    const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
    if (!active()) return stream.getTracks().forEach(track => track.stop());
    video.srcObject = stream;
    await video.play();
    if (!active()) return;
    set('scan-info', 'Hold the member QR in view.');
    while (active()) {
      const [item] = await detector.detect(video);
      if (!active()) return;
      if (item && /^[A-HJ-NP-Z2-9]{12}$/.test(normalize(item.rawValue))) {
        closeDialog();
        customer.value = normalize(item.rawValue);
        return lookup();
      }
      if (item) set('scan-info', 'Show the member QR from My card.');
      await new Promise(done => setTimeout(done, 160));
    }
  } catch {
    if (active()) manual();
  }
};
window.addEventListener('pagehide', closeDialog);
window.addEventListener('pageshow', e => { if (e.persisted) openView(view); });
$('staff').onclick = () => openView('staff');
$('mine').onclick = () => openView('mine');
$('retry').onclick = () => openView(view);
shop.onchange = () => {
  history.replaceState(null, '', '/join/' + shop.value);
  openView('mine');
};
shop.value = slug;
openView('mine');
