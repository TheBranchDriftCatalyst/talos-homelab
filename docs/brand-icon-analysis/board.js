'use strict'
const $ = id => document.getElementById(id)
const key = 'catalyst.tab-lab.3'
let filter = 'all', votes = {}
const letter = n => String.fromCharCode(65+n)
const has = id => Boolean(votes[id]?.picks.length || votes[id]?.note.trim())
const title = (r,j) => r.pick === null ? r.titles[j] : ['Fine cut','Block cut'][j]
function parse(text) {
  const {round,entries} = JSON.parse(text)
  if(round!==3 || !entries || typeof entries!=='object' || Array.isArray(entries)) throw Error('Expected Round Three')
  const result={}
  for(const [id,v] of Object.entries(entries)){
    const r=projects.find(p=>p.id===id)
    if(!r || !Array.isArray(v.picks) || typeof v.note!=='string' ||
      v.picks.some(j=>!Number.isInteger(j)||!r.pixels[j])) throw Error('Invalid vote')
    result[id]={picks:[...new Set(v.picks)],note:v.note}
  }
  return result
}
function ballot(){
  const entries={}
  for(const r of projects) if(has(r.id)){
    const v=votes[r.id]
    entries[r.id]={project:r.name,...v,selected:v.picks.map(j=>letter(j)+' '+title(r,j))}
  }
  return JSON.stringify({round:3,entries},null,2)
}
function save(){
  $('summary').textContent=projects.filter(r=>has(r.id)).length+' / '+projects.length+' reviewed'
  try{localStorage.setItem(key,ballot())}catch{$('status').textContent='Browser storage unavailable. Save notes to keep a copy.'}
}
function node(parent,tag,cls,text){
  const e=document.createElement(tag)
  if(cls)e.className=cls
  if(text)e.textContent=text
  parent.append(e)
  return e
}
function pixel(parent,colors){
  const c=node(parent,'canvas')
  c.width=c.height=16
  const ctx=c.getContext('2d')
  colors.forEach((color,i)=>{
    if(color){ctx.fillStyle=color;ctx.fillRect(i%16,Math.floor(i/16),1,1)}
  })
}
function drawCard(grid,r,j,v) {
  const btn=node(grid,'button','card')
  const colors=pixels16(r.pixels[j])
  const art=node(btn,'span','art')
  const old=node(art,'span','pane'), cut=node(art,'span','pane')
  const ref=node(old,'span','sample')
  const rows=r.sheet===1?5:6
  const col=r.pick??j
  ref.style.backgroundImage='url(tab-lab-r2-'+r.sheet+'.png)'
  ref.style.backgroundSize='400% '+rows*100+'%'
  ref.style.backgroundPosition=(col*100/3)+'% '+(r.line*100/(rows-1))+'%'
  node(old,'span','','Original · '+letter(col))
  pixel(cut,colors)
  node(cut,'span','','16 px enlarged')
  node(btn,'span','pick')
  const bar=node(btn,'span','strip')
  node(bar,'b','',letter(j)+' / '+title(r,j))
  const tabs=node(btn,'span','examples')
  for(const theme of ['tab','tab light','tab large']){
    const tab=node(tabs,'span',theme)
    pixel(tab,colors)
    tab.append(theme==='tab large'?'32':r.name.split(' ')[0].slice(0,8))
  }
  btn.setAttribute('aria-label',r.name+' '+letter(j)+' '+title(r,j))
  btn.setAttribute('aria-pressed',v.picks.includes(j))
  btn.onclick=()=>{
    const on=!v.picks.includes(j)
    v.picks=on?[...v.picks,j].sort():v.picks.filter(x=>x!==j)
    btn.setAttribute('aria-pressed',on)
    save()
  }
}
function render(){
  const q=$('search').value.trim().toLowerCase()
  $('board').replaceChildren()
  for(const b of document.querySelectorAll('[data-set]')){
    b.setAttribute('aria-pressed',filter===b.dataset.set)
  }
  for(const r of projects){
    if(q && ![r.name,...r.titles].join(' ').toLowerCase().includes(q))continue
    if(filter==='open'&&r.pick!==null || filter==='voted'&&r.pick===null || filter==='shortlist'&&!has(r.id))continue
    const section=node($('board'),'section')
    const line=node(section,'div','line')
    node(line,'small','',r.id)
    node(line,'h2','',r.name)
    node(line,'small','',r.pick===null?'Open vote':'Round two · '+letter(r.pick)+' '+r.titles[0])
    const grid=node(section,'div','grid')
    const v=votes[r.id]??={picks:[],note:''}
    r.pixels.forEach((_,j)=>drawCard(grid,r,j,v))
    const note=node(section,'textarea')
    note.rows=1
    note.value=v.note
    note.placeholder='Riff on '+r.name+'…'
    note.setAttribute('aria-label',r.name+' notes')
    note.oninput=()=>{v.note=note.value;save()}
  }
  if(!$('board').children.length)node($('board'),'p','','No entries here yet. Try All or pick a study.')
}
function refresh(){render();window.scrollTo(0,0)}
for(const b of document.querySelectorAll('[data-set]'))b.onclick=()=>{
  filter=b.dataset.set
  $('search').value=''
  refresh()
}
$('search').oninput=()=>{filter='all';refresh()}
$('compact').onclick=()=>$('compact').setAttribute('aria-pressed',document.body.classList.toggle('compact'))
$('save').onclick=()=>{
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([ballot()],{type:'application/json'}))
  link.download='tab-lab-round-three.json'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1500)
}
$('load').onclick=()=>$('file').click()
$('file').onchange=async e=>{
  try {
    const data=parse(await e.target.files[0].text())
    if(projects.some(p=>has(p.id))&&!confirm('Replace this Round Three draft with the saved file?'))return
    votes=data
    $('status').textContent='Round Three notes loaded.'
    save();refresh()
  } catch { $('status').textContent='Please choose a valid Round Three JSON file.' }
  finally { e.target.value='' }
}
$('review').onclick=()=>{
  $('brief').value=Object.values(JSON.parse(ballot()).entries).map(v=>v.project+' · '+v.selected.join(' + ')+'\n'+v.note.trim()).join('\n\n')
  $('brief').placeholder='Select a design or add a note to build your brief.'
  $('msg').textContent=''
  document.querySelector('dialog').showModal()
}
$('close').onclick=()=>document.querySelector('dialog').close()
$('copy').onclick=async()=>{
  if(!$('brief').value)return
  try{await navigator.clipboard.writeText($('brief').value);$('msg').textContent='Copied'}
  catch{$('brief').select();$('msg').textContent='Press ⌘C or Ctrl+C'}
}
try{votes=parse(localStorage.getItem(key)||'{"round":3,"entries":{}}')}
catch{$('status').textContent='Could not load the saved Round Three draft.'}
for(const [id,count] of Object.entries({all:projects.length,open:projects.filter(p=>p.pick===null).length,voted:projects.filter(p=>p.pick!==null).length})){
  const b=document.querySelector('[data-set="'+id+'"]')
  b.textContent=b.textContent.replace(/\d+$/,count)
}
render();save()
