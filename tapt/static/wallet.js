// Connecting Apple Wallet and Google Wallet, for every shop or for one.
import {$, api, day, dialog, field, form, h, primary, signIn, toast} from './ui.js'

const NAMES = {apple: 'Apple Wallet', google: 'Google Wallet'}
const out = (href, text) => h('a', {href, target: '_blank', rel: 'noopener'}, text)

const status = (platform, {state, identifier, expires_at, problem}) => problem ? `Needs attention: ${problem}`
  : state === 'ready' ? `Connected as ${identifier}${expires_at ? `. Renew before ${day(expires_at)}` : ''}`
  : state === 'expired' ? `The certificate ran out on ${day(expires_at)}. Saved cards have stopped updating.`
  : state === 'waiting' ? 'Waiting for the certificate from Apple'
  : 'Not connected'

/** One row for each service. `shop` is left out for the connection every shop shares. */
export const connections = (state, reload, shop) => Object.entries(NAMES).map(([platform, name]) => {
  const own = state[platform]
  const action = own.state === 'none' ? 'Connect' : own.state === 'waiting' ? 'Continue' : platform === 'apple' ? 'Renew' : 'Change'
  return h('div', {className: 'row'}, h('div', {className: 'who'}, h('strong', {}, name),
      own.state === 'ready' && !own.problem ? h('span', {className: own.renew ? 'badge warn' : 'badge'}, own.renew ? 'Renew soon' : 'On') : own.state !== 'none' && h('span', {className: 'badge warn'}, 'Not ready'),
      h('small', {}, status(platform, own))),
    h('button', {className: 'secondary', type: 'button', 'aria-label': `${action} ${name}`, onclick: () => ({apple, google})[platform](own, reload, shop)},
      action))
})

const send = (path, body, shop) => api(`/api/admin/wallet/${path}`, {...body, ...shop && {shop}})

async function finish(name, reload) {
  $('dialog').close()
  toast(`${name} is connected`)
  await reload()
}

const file = (label, name, accept, hint) => field(label, name, {type: 'file', accept, required: true}, hint)

const base64 = async blob => {
  let text = ''
  for (const byte of new Uint8Array(await blob.arrayBuffer())) text += String.fromCharCode(byte)
  return btoa(text)
}

function apple({identifier}, reload, shop) {
  const download = async () => {
    try {
      const made = await send('apple/request', {}, shop)
      const url = URL.createObjectURL(new Blob([made.file]))
      h('a', {href: url, download: made.name}).click()
      setTimeout(() => URL.revokeObjectURL(url), 10000)
    } catch (problem) {
      if (!signIn(problem)) toast(problem.message)
    }
  }
  dialog(identifier ? 'Renew Apple Wallet' : 'Connect Apple Wallet', h('div', {},
    h('ol', {className: 'steps'},
      h('li', {}, h('button', {className: 'link', type: 'button', onclick: download}, 'Download the request file')),
      h('li', {}, 'Open ', out('https://developer.apple.com/account/resources/identifiers/list/passTypeId', 'Pass Type IDs on Apple’s developer site'),
        identifier ? `, choose ${identifier} and create a new certificate with that file.`
          : '. Add one that starts with “pass.”, then create a certificate for it with that file.'),
      h('li', {}, 'Download the certificate from Apple and add it here.')),
    form([file('Certificate from Apple', 'file', '.cer,application/x-x509-ca-cert,application/pkix-cert', 'The file ends in .cer'), primary('Connect')], async values => {
      await send('apple/certificate', {file: await base64(values.file)}, shop)
      await finish('Apple Wallet', reload)
    })))
}

function google({identifier}, reload, shop) {
  dialog('Connect Google Wallet', h('div', {},
    h('ol', {className: 'steps'},
      h('li', {}, 'In the ', out('https://pay.google.com/business/console', 'Google Pay and Wallet Console'), ', turn on Google Wallet and copy the issuer ID.'),
      h('li', {}, 'In ', out('https://console.cloud.google.com/apis/library/walletobjects.googleapis.com', 'Google Cloud'),
        ', turn on the Google Wallet API, then make a service account with a JSON key.'),
      h('li', {}, 'Back in the Wallet Console, add the service account’s email as a user with Developer access.')),
    form([field('Issuer ID', 'issuer', {inputmode: 'numeric', required: true, pattern: ' *[0-9]{5,30} *', autocomplete: 'off', value: identifier, title: 'Digits only'}),
      file('Service account key', 'file', '.json,application/json', 'The file ends in .json. We keep it encrypted.'), primary('Connect')], async values => {
      await send('google', {issuer: values.issuer, file: await values.file.text()}, shop)
      await finish('Google Wallet', reload)
    })))
}
