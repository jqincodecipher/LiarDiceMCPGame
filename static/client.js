function q(id){ return document.getElementById(id) }

let ownName = null
let pollIntervalId = null
let timerRemainingFloat = null
let timerRenderInterval = null
let serverStarted = false
let isSpectator = false

function addMsg(text){
  const m = q('messages')
  m.innerHTML += `<div>${text}</div>`
  m.scrollTop = m.scrollHeight
}

function renderPlayers(list){
  const el = q('players'); el.innerHTML = ''
  list.forEach(p=>{
    const d = document.createElement('div')
    d.className = 'player'
    d.dataset.name = p.name
    d.innerText = `${p.name} — dice: ${p.dice_count}`
    el.appendChild(d)
  })
}

function setHighlightCurrent(currentName){
  const items = document.querySelectorAll('#players .player')
  items.forEach(it=>{
    if(it.dataset.name === currentName) it.classList.add('current')
    else it.classList.remove('current')
  })
}

function updateTimerDisplay(seconds){
  const s = Math.max(0, Math.ceil(seconds))
  const mm = String(Math.floor(s/60)).padStart(2,'0')
  const ss = String(s%60).padStart(2,'0')
  q('timerDisplay').innerText = `${mm}:${ss}`
}

function showError(msg){
  const el = q('errorBox')
  if(!el) return
  el.innerText = msg || ''
  el.style.display = msg ? 'block' : 'none'
}

function clearError(){ showError('') }

async function apiPost(path, body){
  const res = await fetch(path, {
    method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body||{})
  })
  let json = null
  try{
    json = await res.json()
  }catch(e){
    showError('Server error: invalid response')
    throw e
  }
  if(json && json.error){
    showError('Error: ' + json.error)
  } else {
    clearError()
  }
  return json
}

q('joinBtn').onclick = async ()=>{
  const name = q('name').value || 'Player'
  const password = q('password') ? q('password').value : undefined
  const r = await apiPost('/join', {name, password})
  if(r.name) {
    ownName = r.name
    q('name').value = ownName
    isSpectator = false
    addMsg('Joined as ' + ownName)
    clearError()
    if(!pollIntervalId) startPolling()
  }
}

q('spectateBtn').onclick = async ()=>{
  // enter local spectator mode (no server join required)
  ownName = null
  q('name').value = ownName
  isSpectator = true
  addMsg('Now spectating')
  if(!pollIntervalId) startPolling()
}

q('startBtn').onclick = async ()=>{
  // If a game is already running on server, switch to spectate mode locally
  if(serverStarted){
    ownName = null
    q('name').value = ownName
    isSpectator = true
    addMsg('Now spectating the game')
    if(!pollIntervalId) startPolling()
    return
  }
  const mins = Number(q('timerMinutes').value || 5)
  const duration = Math.max(0, Math.floor(mins*60))
  const r = await apiPost('/start', {duration})
  if(r && !r.error) addMsg('Requested start')
}

q('addBotBtn').onclick = async ()=>{
  try{
    await fetch('/spawn_bot', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({})
    })
    // Intentionally ignore any JSON/response body per requirement
  }catch(e){
    console.error('spawn bot failed', e)
    showError && showError('Failed to add bot')
  }
}

q('bidBtn').onclick = async ()=>{
  const quantity = Number(q('bidQty').value)
  const face = Number(q('bidFace').value)
  if(!ownName){ showError('You must join first'); return }
  const r = await apiPost('/bid', {name: ownName, quantity, face})
  if(r && !r.error) clearError()
}

q('challengeBtn').onclick = async ()=>{
  if(!ownName){ showError('You must join first'); return }
  const r = await apiPost('/challenge', {name: ownName})
  if(r && !r.error) clearError()
}

function applyStatus(status){
  if(!status) return
  renderPlayers(status.players || [])
  q('turnIndicator').innerText = `Current: ${status.current || ''}`
  setHighlightCurrent(status.current)
  // track whether a game is in progress on the server
  serverStarted = !!status.started
  // update start button label and join button availability
  q('startBtn').innerText = serverStarted ? 'Spectate' : 'Start Game'
  q('joinBtn').disabled = !!serverStarted
  // enable/disable buttons
  const myTurn = ownName && ownName === status.current
  q('bidBtn').disabled = !myTurn
  q('challengeBtn').disabled = !myTurn
  // show your dice only for joined players (not spectators)
  if(!isSpectator && status.your_dice) q('dice').innerText = status.your_dice.join(', ')
  if(isSpectator) q('dice').innerText = ''
  // update timer smoothing
  if(typeof status.timer_remaining === 'number'){
    timerRemainingFloat = status.timer_remaining
    if(timerRenderInterval) clearInterval(timerRenderInterval)
    updateTimerDisplay(timerRemainingFloat)
    timerRenderInterval = setInterval(()=>{
      timerRemainingFloat -= 0.1
      if(timerRemainingFloat <= 0){ clearInterval(timerRenderInterval); timerRenderInterval = null; updateTimerDisplay(0); return }
      updateTimerDisplay(timerRemainingFloat)
    }, 100)
  }
  // render full per-game message list from server (players and spectators see same list)
  const msgEl = q('messages')
  msgEl.innerHTML = ''
  if(status.messages && status.messages.length){
    status.messages.forEach(m=>{ msgEl.innerHTML += `<div>${m.text || JSON.stringify(m)}</div>` })
    msgEl.scrollTop = msgEl.scrollHeight
  }
}

async function pollOnce(){
  const qs = new URLSearchParams()
  if(ownName) qs.set('name', ownName)
  try{
    const res = await fetch('/status?' + qs.toString())
    let data = null
    try{
      data = await res.json()
    }catch(e){
      showError('Server error: invalid status response')
      return
    }
    if(!res.ok){
      if(data && data.error) showError('Error: ' + data.error)
      else showError('Status request failed')
      return
    }
    clearError()
    applyStatus(data)
  }catch(e){ console.error(e) }
}

function startPolling(){
  if(pollIntervalId) return
  pollOnce()
  pollIntervalId = setInterval(pollOnce, 1000)
}

// Minimal initialization
document.addEventListener('DOMContentLoaded', ()=>{
  // start chat polling and wire chat UI
  fetchChats()
  setInterval(fetchChats, 2000)

  const sendBtn = q('chatSend')
  const input = q('chatText')
  const clearBtn = q('chatClear')

  if(sendBtn){
    sendBtn.addEventListener('click', async ()=>{
      const text = (input && input.value || '').trim()
      if(!text) return
      const name = ownName || (q('name') && q('name').value) || 'Player'
      try{
        await apiPost('/chat/send', {name, text})
        if(input) input.value = ''
        fetchChats()
      }catch(e){ showError('chat send failed') }
    })
  }

  if(clearBtn){
    clearBtn.addEventListener('click', async ()=>{
      try{
        await apiPost('/chat/clear', {})
        fetchChats()
      }catch(e){ showError('chat clear failed') }
    })
  }
})


async function fetchChats(){
  try{
    const res = await fetch('/chat/all')
    if(!res.ok) return
    const data = await res.json()
    const list = Array.isArray(data.chats) ? data.chats : []
    // sort by timestamp ascending
    list.sort((a,b)=>{
      const ta = a.timestamp ? Date.parse(a.timestamp) : 0
      const tb = b.timestamp ? Date.parse(b.timestamp) : 0
      return ta - tb
    })
    const el = q('chatWindow')
    if(!el) return
    el.innerHTML = ''
    list.forEach(item=>{
      const t = item.timestamp ? new Date(item.timestamp).toLocaleTimeString() : ''
      const name = item.name 
      const text = item.text 
      const div = document.createElement('div')
      div.innerHTML = `<strong>${t} ${name}:</strong> ${escapeHtml(text)}`
      el.appendChild(div)
    })
    el.scrollTop = el.scrollHeight
  }catch(e){ showError('fetchChats failed') }
}

function escapeHtml(s){
  return String(s).replace(/[&<>"']/g, c=>({
    '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":"&#39;"
  }[c]))
}
