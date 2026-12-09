'use strict';
const $ = (s, root=document) => root.querySelector(s);
const $$ = (s, root=document) => [...root.querySelectorAll(s)];
const state = { input:null, results:{}, reviews:{}, strategy:null, tab:'schedule', completed:new Set(), controller:null, final:false, rounds:0, allApproved:false, promptVersion:'2.0.0' };
const agents=['mastermind','workhorse','devil'];
const locales={NGN:'en-NG',USD:'en-US',GBP:'en-GB',EUR:'en-IE',GHS:'en-GH',KES:'en-KE',ZAR:'en-ZA',CAD:'en-CA',AUD:'en-AU'};
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function iso(d){return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')}
function dateText(v,opt={day:'numeric',month:'short',year:'numeric'}){if(!v)return 'Date to confirm';const d=new Date(v+'T12:00:00');return Number.isNaN(+d)?v:new Intl.DateTimeFormat(undefined,opt).format(d)}
function money(v,c='NGN'){try{return new Intl.NumberFormat(locales[c]||'en',{style:'currency',currency:c,maximumFractionDigits:2}).format(Number(v||0))}catch{return c+' '+Number(v||0).toLocaleString()}}
function setAgent(name,mode,status,msg,warn=false){const card=$('#agent-'+name);if(!card)return;card.classList.remove('is-busy','is-done','has-issue');if(mode==='busy')card.classList.add('is-busy');if(mode==='done')card.classList.add('is-done');if(mode==='issue')card.classList.add('has-issue');$('.agent-state-text',card).textContent=status;if(msg){const log=$('.agent-log',card);$('.log-placeholder',log)?.remove();const e=document.createElement('span');e.className='log-entry'+(warn?' log-warning':'');e.textContent=msg;log.append(e);while($$('.log-entry',log).length>5)$$('.log-entry',log)[0].remove()}}
function resetAgents(){agents.forEach(n=>{const c=$('#agent-'+n);c.classList.remove('is-busy','is-done','has-issue');$('.agent-state-text',c).textContent='Waiting';const l=$('.agent-log',c);l.replaceChildren();const p=document.createElement('span');p.className='log-placeholder';p.textContent=n==='mastermind'?'Ready to map the work.':n==='workhorse'?'Ready to build the plan.':'Ready to challenge the details.';l.append(p)});$('#workflowStatus').textContent='Standing by';$('.workflow-caption').classList.remove('is-running')}
function reset(){state.input=null;state.results={};state.reviews={};state.strategy=null;state.tab='schedule';state.completed=new Set();state.controller=null;state.final=false;state.rounds=0;state.allApproved=false;$('#resultsSection').hidden=true;$('#formError').hidden=true;$('#assumptionsPanel').hidden=true;$('#printDocument').innerHTML='';document.body.classList.remove('printing-all');resetAgents();setTabs('schedule')}
function setTabs(tab){state.tab=tab;$$('.result-tab').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.tab===tab)));$('#resultPanel').setAttribute('aria-labelledby','tab-'+tab);renderContent()}
function status(d){const r=state.reviews[d];return !r?['Waiting for review','review-pending']:r.approved?['Reviewed','review-approved']:['Needs attention','review-concerns']}
function issues(d){const r=state.reviews[d];return r&&!r.approved&&r.issues?.length?'<div class="review-issues"><h4>Items to resolve before you commit</h4><ul>'+r.issues.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul></div>':''}
function renderSchedule(d){if(!d?.items?.length)return '<p>Schedule is being prepared.</p>';return '<div class="schedule-list">'+d.items.map(x=>'<article class="schedule-row"><div class="schedule-date"><b>'+esc(dateText(x.date,{day:'numeric',month:'short'}))+'</b><span>'+esc(dateText(x.date,{weekday:'short',year:'numeric'}))+'</span></div><div class="schedule-details"><div class="schedule-title-row"><h4>'+esc(x.title)+'</h4><span class="time-chip">'+esc(x.time||'Time to confirm')+'</span></div><p>'+esc(x.details)+'</p><span class="owner-label">Owner: <b>'+esc(x.owner||'To assign')+'</b></span></div></article>').join('')+'</div>'}
function renderBudget(d){if(!d?.lines?.length)return '<p>Budget split is being prepared.</p>';const total=Number(state.input?.budget||0),cur=state.input?.currency||'NGN';return '<div class="budget-total"><span>Total planned budget</span><b>'+esc(money(total,cur))+'</b></div><div class="budget-list">'+d.lines.map(x=>'<div class="budget-row"><div class="budget-row-top"><b>'+esc(x.category)+'</b><strong>'+esc(money(x.amount,cur))+'</strong></div><div class="budget-track"><span style="width:'+Math.max(0,Math.min(100,Number(x.share_percent)||0))+'%"></span></div><div class="budget-row-foot"><span>'+esc(x.share_percent)+'%</span><span>'+esc(x.notes)+'</span></div></div>').join('')+'</div>'}
function renderChecklist(d){if(!d?.items?.length)return '<p>Checklist is being prepared.</p>';const order=['high','medium','low'];return '<div class="checklist-list">'+d.items.map((x,i)=>{const key=i+':'+x.task,done=state.completed.has(key);return '<label class="checklist-row '+(done?'is-complete':'')+'"><input type="checkbox" data-check="'+esc(key)+'" '+(done?'checked':'')+'><span class="checklist-box"></span><span class="checklist-copy"><b>'+esc(x.task)+'</b><small>'+esc(x.details||x.category)+' · Due '+esc(dateText(x.due))+'</small></span><span class="priority priority-'+(order.includes(x.priority)?x.priority:'low')+'">'+esc(x.priority)+'</span></label>'}).join('')+'</div>'}
function renderContent(){const d=state.tab;const [label,cls]=status(d);const description=d==='schedule'?'A sequenced timeline from preparation through closeout.':d==='budget'?'An allocation that adds up to your stated budget.':'Actions, dates and priorities to keep the event on track.';const data=d==='schedule'?renderSchedule(state.results.schedule):d==='budget'?renderBudget(state.results.budget):renderChecklist(state.results.checklist);$('#deliverableContent').innerHTML='<div class="deliverable-topline"><p>'+description+'</p><span class="deliverable-state '+cls+'">'+label+'</span></div>'+data+issues(d);$('#resultPanel').setAttribute('aria-labelledby','tab-'+d);$$('.result-tab').forEach(b=>{const r=state.reviews[b.dataset.tab];b.classList.toggle('is-approved',!!r?.approved);b.classList.toggle('has-concerns',!!r&&!r.approved)})}
function render(){const i=state.input||{};$('#resultsSection').hidden=false;$('#resultsTitle').textContent=state.final?'Your event plan is ready.':'A plan is taking shape.';$('#resultsSummary').textContent=state.strategy?.summary||'Your agents are drafting and reviewing the event details.';$('#revisionNote').textContent=state.final?'Review passes: '+state.rounds+' · Prompt '+state.promptVersion:'Live updates from your planning team';$('#planMeta').innerHTML='<span class="meta-chip"><b>'+esc(i.event_type||'Event')+'</b></span><span class="meta-chip">◷ <b>'+esc(dateText(i.date))+'</b></span><span class="meta-chip">♧ <b>'+esc(Number(i.guests||0).toLocaleString())+' guests</b></span><span class="meta-chip">◎ <b>'+esc(money(i.budget,i.currency))+'</b></span>'+(i.location?'<span class="meta-chip">⌖ '+esc(i.location)+'</span>':'');const a=state.strategy?.assumptions||[],r=state.strategy?.risks_to_watch||[];$('#assumptionsPanel').hidden=!(a.length||r.length);$('#assumptionsContent').innerHTML='<div class="assumption-group"><h4>Assumptions</h4><ul>'+a.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul></div><div class="assumption-group"><h4>Risks to watch</h4><ul>'+r.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul></div>';const approved=['schedule','budget','checklist'].filter(k=>state.reviews[k]?.approved).length;const pill=$('#overallReview');pill.className='review-pill '+(state.final&&approved===3?'review-approved':state.final?'review-concerns':'review-pending');pill.innerHTML='<i></i> '+(state.final&&approved===3?'All three passed review':approved+'/3 reviewed'+(state.final?' · review open items':''));renderContent()}
function handle(e){if(e.type==='progress'){const who={mastermind:'Mastermind',workhorse:'Workhorse',devil:"Devil's Advocate"}[e.agent]||'EventMind';const action=e.state==='start'?'is working on':e.state==='done'?'finished':'is updating';$('#workflowStatus').textContent=who+' '+action+(e.deliverable?' '+e.deliverable:'');return}if(e.agent==='mastermind'&&e.type==='plan'){state.strategy={summary:e.summary,assumptions:e.assumptions||[],risks_to_watch:e.risks_to_watch||[]};setAgent('mastermind','done','Plan mapped','Strategy and work packages complete.');setAgent('workhorse','busy','Building drafts','Preparing schedule, budget and checklist.');$('#workflowStatus').textContent='Workhorse is building'}else if(e.agent==='workhorse'&&e.type==='draft'){state.results[e.deliverable]=e.data;setAgent('workhorse','done','Draft '+(Number(e.round||0)+1)+' delivered','Completed the '+e.deliverable+'.');setAgent('devil','busy','Reviewing drafts','Checking the '+e.deliverable+'.');$('#workflowStatus').textContent='Devil’s Advocate is reviewing';render()}else if(e.agent==='devil'&&e.type==='review'){state.reviews[e.deliverable]={approved:!!e.approved,issues:e.issues||[]};if(e.approved){setAgent('devil','busy','Reviewing','Reviewed '+e.deliverable+'.')}else{setAgent('devil','issue','Fixes requested',(e.issues||[])[0]||'Review concerns remain.',true);setAgent('workhorse','busy','Revising drafts','Working through review feedback.')}$('#workflowStatus').textContent=e.approved?'Devil’s Advocate is reviewing':'Workhorse is making fixes';render()}else if(e.type==='final'){state.results=e.results||state.results;state.reviews=e.reviews||state.reviews;state.strategy=e.strategy||state.strategy;state.rounds=Number(e.rounds||0);state.allApproved=!!e.all_approved;state.promptVersion=e.prompt_version||'2.0.0';state.final=true;setAgent('mastermind','done','Plan mapped','Strategy and work packages complete.');setAgent('workhorse','done','Deliverables ready','All requested sections have a draft.');setAgent('devil',state.allApproved?'done':'issue',state.allApproved?'All checks passed':'Review items remain',state.allApproved?'All three deliverables passed review.':'Some items still need organiser attention.',!state.allApproved);$('#workflowStatus').textContent=state.allApproved?'Review complete':'Draft ready · review items remain';$('.workflow-caption').classList.remove('is-running');render()}else if(e.type==='error'){showError(e.message||'The planning run failed.');$('#workflowStatus').textContent='Run stopped';$('.workflow-caption').classList.remove('is-running')}}
function showError(m){$('#formError').textContent=m;$('#formError').hidden=false}
function parseBlock(block){const raw=block.split('\n').filter(x=>x.startsWith('data:')).map(x=>x.slice(5).trim()).join('\n');if(raw)try{handle(JSON.parse(raw))}catch(err){console.error('Invalid stream event',err)}}
async function consume(response){if(!response.body)throw Error('The server did not open a response stream.');const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='';while(true){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true}).replace(/\r\n/g,'\n');let n;while((n=buffer.indexOf('\n\n'))>=0){parseBlock(buffer.slice(0,n));buffer=buffer.slice(n+2)}}buffer+=decoder.decode();if(buffer.trim())parseBlock(buffer)}
function running(v){$('#submitButton').disabled=v;$('#submitButton').querySelector('span:first-child').textContent=v?'Agents are working…':'Build my event plan';$('#cancelButton').hidden=!v;$('#eventForm').setAttribute('aria-busy',String(v))}
function collect(){const v=Object.fromEntries(new FormData($('#eventForm')).entries());v.guests=Number(v.guests);v.location=v.location.trim();v.notes=v.notes.trim();return v}
async function start(e){e.preventDefault();$('#formError').hidden=true;const form=$('#eventForm');if(!form.reportValidity())return;reset();state.input=collect();state.controller=new AbortController();running(true);setAgent('mastermind','busy','Reading the brief','Reviewing event details and constraints.');$('#workflowStatus').textContent='Mastermind is mapping the work';$('.workflow-caption').classList.add('is-running');try{const res=await fetch('/api/plan',{method:'POST',headers:{'Content-Type':'application/json','Accept':'text/event-stream'},body:JSON.stringify(state.input),signal:state.controller.signal});if(!res.ok){let msg='The server returned an error ('+res.status+').';try{const p=await res.json();msg=Array.isArray(p.detail)?p.detail.map(x=>x.msg).join(' '):p.detail||msg}catch{}throw Error(msg)}await consume(res);if(!state.final&&!$('#formError').hidden)return;if(!state.final)throw Error('The stream ended before the plan was completed.')}catch(err){if(err.name==='AbortError'){showError('Planning was cancelled. Your form details are still here.');$('#workflowStatus').textContent='Run cancelled'}else{console.error(err);showError(err.message||'Something went wrong.');$('#workflowStatus').textContent='Run stopped'}$('.workflow-caption').classList.remove('is-running')}finally{state.controller=null;running(false)}}
function exportPlan(){const data={app:'EventMind',exported_at:new Date().toISOString(),input:state.input,strategy:state.strategy,results:state.results,reviews:state.reviews,all_approved:state.allApproved,review_passes:state.rounds,prompt_version:state.promptVersion,checklist_completed:[...state.completed]};const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='eventmind-plan.json';a.click();URL.revokeObjectURL(url)}
function printPlan(){const old=state.tab;const parts=['schedule','budget','checklist'].map(k=>{state.tab=k;renderContent();return '<section class="print-section"><h2>'+k+'</h2>'+$('#deliverableContent').innerHTML+'</section>'}).join('');state.tab=old;$('#printDocument').innerHTML='<h1>'+esc(state.input?.event_type||'Event plan')+'</h1>'+parts;document.body.classList.add('printing-all');window.print();document.body.classList.remove('printing-all');renderContent()}
function newPlan(){state.controller?.abort();reset();running(false);window.scrollTo({top:0,behavior:'smooth'})}

const voiceState = {
  active: false, stopping: false, stream: null, context: null, source: null,
  processor: null, frames: [], frameCount: 0, queue: Promise.resolve(),
  transcript: '', lastRendered: '', baseText: '', sampleRate: 0,
  startedAt: 0, timer: null, segmentCount: 0, error: null
};

function setTheme(theme) {
  const dark = theme === 'dark';
  document.body.dataset.theme = dark ? 'dark' : 'light';
  const toggle = $('#themeToggle');
  if (toggle) {
    toggle.setAttribute('aria-pressed', String(dark));
    toggle.setAttribute('aria-label', dark ? 'Switch to light mode' : 'Switch to dark mode');
    $('#themeGlyph').textContent = dark ? '☀' : '☾';
    $('#themeLabel').textContent = dark ? 'Light mode' : 'Dark mode';
  }
  const meta = $('meta[name="theme-color"]');
  if (meta) meta.content = dark ? '#11131a' : '#f6f5f1';
  try { localStorage.setItem('eventmind-theme', dark ? 'dark' : 'light'); } catch (_) {}
}

function toggleTheme() {
  setTheme(document.body.dataset.theme === 'dark' ? 'light' : 'dark');
}

function mergeFloatFrames(frames) {
  const length = frames.reduce((sum, frame) => sum + frame.length, 0);
  const merged = new Float32Array(length);
  let offset = 0;
  for (const frame of frames) {
    merged.set(frame, offset);
    offset += frame.length;
  }
  return merged;
}

function encodeWav(samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const write = (offset, value) => {
    for (let i = 0; i < value.length; i++) view.setUint8(offset + i, value.charCodeAt(i));
  };
  write(0, 'RIFF');
  view.setUint32(4, 36 + samples.length * 2, true);
  write(8, 'WAVE');
  write(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  write(36, 'data');
  view.setUint32(40, samples.length * 2, true);
  let offset = 44;
  for (let i = 0; i < samples.length; i++, offset += 2) {
    const sample = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
  }
  return new Blob([buffer], { type: 'audio/wav' });
}

function removeRepeatedBoundary(previous, next) {
  const left = previous.trim().split(/\\s+/).filter(Boolean);
  const right = next.trim().split(/\\s+/).filter(Boolean);
  const normal = word => word.toLowerCase().replace(/[^\\p{L}\\p{N}]/gu, '');
  let overlap = 0;
  for (let size = Math.min(12, left.length, right.length); size > 0; size--) {
    const a = left.slice(-size).map(normal);
    const b = right.slice(0, size).map(normal);
    if (a.every((word, index) => word && word === b[index])) { overlap = size; break; }
  }
  return right.slice(overlap).join(' ');
}

function renderVoiceTranscript() {
  const box = $('#notes');
  const current = box.value;
  if (voiceState.lastRendered && current.endsWith(voiceState.lastRendered)) {
    voiceState.baseText = current.slice(0, -voiceState.lastRendered.length).trimEnd();
  } else if (!voiceState.lastRendered) {
    voiceState.baseText = current;
  } else if (current !== voiceState.baseText) {
    voiceState.baseText = current;
  }
  const prefix = voiceState.baseText.trimEnd();
  box.value = [prefix, voiceState.transcript].filter(Boolean).join(prefix ? ' ' : '');
  voiceState.lastRendered = voiceState.transcript;
  $('#notesCount').textContent = box.value.length + ' / 1200';
  box.dispatchEvent(new Event('input', { bubbles: true }));
}

function queueVoiceSegment(samples) {
  if (!samples || samples.length < voiceState.sampleRate * 0.5) return;
  const wav = encodeWav(samples, voiceState.sampleRate);
  const segmentNumber = ++voiceState.segmentCount;
  voiceState.queue = voiceState.queue.then(async () => {
    if (voiceState.error) return;
    $('#speechStatus').textContent = 'Transcribing speech segment ' + segmentNumber + '…';
    const form = new FormData();
    form.append('audio', wav, 'dictation.wav');
    const response = await fetch('/api/transcribe', { method: 'POST', body: form });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || 'Speech transcription failed.');
    const text = String(payload.text || '').trim();
    if (text) {
      const addition = voiceState.transcript
        ? removeRepeatedBoundary(voiceState.transcript, text)
        : text;
      voiceState.transcript = [voiceState.transcript, addition].filter(Boolean).join(' ').trim();
      renderVoiceTranscript();
    }
    if (voiceState.active) {
      $('#speechStatus').textContent = text ? 'Live transcript updated. Keep speaking…' : 'Listening…';
    }
  }).catch(error => {
    voiceState.error = error;
    $('#speechStatus').textContent = error.message || 'Could not transcribe this segment.';
    if (voiceState.active) setTimeout(() => stopDictation('error'), 0);
  });
}

function formatRemaining(seconds) {
  const safe = Math.max(0, seconds);
  return '00:' + String(safe).padStart(2, '0') + ' remaining';
}

async function startDictation() {
  const getUserMedia = navigator.mediaDevices?.getUserMedia?.bind(navigator.mediaDevices);
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!getUserMedia || !AudioContextClass) {
    $('#speechStatus').textContent = 'This browser does not support microphone dictation. Try the latest Chrome or Safari.';
    return;
  }
  if (!window.isSecureContext) {
    $('#speechStatus').textContent = 'Microphone access requires a secure HTTPS connection.';
    return;
  }
  try {
    voiceState.error = null;
    voiceState.transcript = '';
    voiceState.lastRendered = '';
    voiceState.baseText = $('#notes').value;
    voiceState.frames = [];
    voiceState.frameCount = 0;
    voiceState.queue = Promise.resolve();
    voiceState.segmentCount = 0;
    voiceState.stream = await getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
    });
    voiceState.context = new AudioContextClass();
    await voiceState.context.resume();
    voiceState.sampleRate = voiceState.context.sampleRate;
    voiceState.source = voiceState.context.createMediaStreamSource(voiceState.stream);
    voiceState.processor = voiceState.context.createScriptProcessor(4096, 1, 1);
    voiceState.processor.onaudioprocess = event => {
      if (!voiceState.active) return;
      const input = event.inputBuffer.getChannelData(0);
      voiceState.frames.push(new Float32Array(input));
      voiceState.frameCount += input.length;
      const target = Math.round(voiceState.sampleRate * 10);
      const overlap = Math.round(voiceState.sampleRate * 0.6);
      if (voiceState.frameCount >= target) {
        let combined = mergeFloatFrames(voiceState.frames);
        while (combined.length >= target) {
          queueVoiceSegment(combined.slice(0, target));
          combined = combined.slice(target - overlap);
        }
        voiceState.frames = combined.length ? [combined] : [];
        voiceState.frameCount = combined.length;
      }
      event.outputBuffer.getChannelData(0).fill(0);
    };
    voiceState.source.connect(voiceState.processor);
    voiceState.processor.connect(voiceState.context.destination);
    voiceState.startedAt = Date.now();
    voiceState.active = true;
    $('#voiceButtonLabel').textContent = 'Stop dictation';
    $('#voiceButton').classList.add('is-recording');
    $('#speechStatus').textContent = 'Listening. Your transcript will update as each segment is recognised.';
    voiceState.timer = setInterval(() => {
      const elapsed = Math.floor((Date.now() - voiceState.startedAt) / 1000);
      const remaining = Math.max(0, 60 - elapsed);
      $('#voiceTimer').textContent = formatRemaining(remaining);
      if (remaining <= 0) stopDictation('limit');
    }, 250);
    $('#voiceTimer').textContent = formatRemaining(60);
  } catch (error) {
    console.error('Microphone setup failed:', error);
    voiceState.stream?.getTracks().forEach(track => track.stop());
    voiceState.active = false;
    $('#voiceButtonLabel').textContent = 'Dictate';
    $('#voiceButton').classList.remove('is-recording');
    $('#speechStatus').textContent = error.name === 'NotAllowedError'
      ? 'Microphone permission was denied. Allow microphone access in your browser settings and try again.'
      : 'Could not start the microphone. Please try again.';
  }
}

async function stopDictation(reason = 'manual') {
  if (voiceState.stopping || (!voiceState.active && !voiceState.stream)) return;
  voiceState.stopping = true;
  voiceState.active = false;
  if (voiceState.timer) clearInterval(voiceState.timer);
  voiceState.timer = null;

  const remaining = mergeFloatFrames(voiceState.frames);
  voiceState.frames = [];
  voiceState.frameCount = 0;
  if (remaining.length > voiceState.sampleRate * 0.6) queueVoiceSegment(remaining);

  try { voiceState.processor?.disconnect(); } catch (_) {}
  try { voiceState.source?.disconnect(); } catch (_) {}
  voiceState.stream?.getTracks().forEach(track => track.stop());
  voiceState.stream = null;
  if (voiceState.context && voiceState.context.state !== 'closed') {
    try { await voiceState.context.close(); } catch (_) {}
  }
  voiceState.context = null;
  voiceState.processor = null;
  voiceState.source = null;
  $('#voiceButtonLabel').textContent = 'Dictate';
  $('#voiceButton').classList.remove('is-recording');
  $('#voiceButton').disabled = true;
  $('#speechStatus').textContent = reason === 'limit'
    ? 'One-minute limit reached. Dictation stopped automatically.'
    : reason === 'error'
      ? (voiceState.error?.message || 'Dictation stopped because transcription failed.')
      : 'Dictation stopped. You can edit the transcript or tap Dictate again.';
  await voiceState.queue;
  if (voiceState.error) $('#speechStatus').textContent = voiceState.error.message || 'Transcription failed.';
  else if (voiceState.transcript && reason !== 'limit') $('#speechStatus').textContent = 'Transcript ready. You can edit it before building your plan.';
  else if (voiceState.transcript && reason === 'limit') $('#speechStatus').textContent = 'One-minute limit reached. Your transcript is ready to edit.';
  $('#voiceTimer').textContent = 'Up to 60 seconds';
  $('#voiceButton').disabled = false;
  voiceState.stopping = false;
}

function bind(){const today=new Date(),tomorrow=new Date(today.getFullYear(),today.getMonth(),today.getDate()+1),suggested=new Date(today.getFullYear(),today.getMonth(),today.getDate()+30);$('#eventDate').min=iso(tomorrow);$('#eventDate').value=iso(suggested);$('#eventForm').addEventListener('submit',start);$('#cancelButton').addEventListener('click',()=>state.controller?.abort());$('#downloadButton').addEventListener('click',exportPlan);$('#printButton').addEventListener('click',printPlan);$('#newPlanButton').addEventListener('click',newPlan);document.querySelectorAll('.result-tab').forEach(b=>b.addEventListener('click',()=>setTabs(b.dataset.tab)));$('#notes').addEventListener('input',e=>$('#notesCount').textContent=e.target.value.length+' / 1200');$('#voiceButton').addEventListener('click',()=>voiceState.active?stopDictation('manual'):startDictation());$('#themeToggle').addEventListener('click',toggleTheme);let savedTheme='light';try{savedTheme=localStorage.getItem('eventmind-theme')||'light'}catch(_){}setTheme(savedTheme);$('#deliverableContent').addEventListener('change',e=>{const key=e.target.dataset.check;if(key){if(e.target.checked)state.completed.add(key);else state.completed.delete(key);renderContent()}})}
document.addEventListener('DOMContentLoaded',bind);
