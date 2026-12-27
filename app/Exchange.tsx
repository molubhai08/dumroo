import {useState} from 'react'

export const capabilities=['debug','testing','research','accessibility','integration']
type Card={offer:string,need:string,version:string,goal:string,kind:string}
export type ExchangeData={
 observation?:{failures:number,exit_code:number}
 cards?:Record<string,Card>
 capsules:Record<string,string>
 proposals:Record<string,string>
 decisions:Record<string,string>
 sent:string[]
}
type Props={
 room:ExchangeData & {state:string,team:string[],pool:string[],members:string[],until:number}
 agents:{id:string,user:string,role:string,status:string}[]
 user:string
 owner:boolean
 submit:(op:string,p:Record<string,string>)=>void
}

function redact(text:string){
 return text.replace(/(bearer\s+|(?:password|api[_-]?key)\s*[:=]\s*)\S+|(?:ghp_|sk-)\S+|https?:\/\/\S+|[A-Z]:\\\S+|\/(?:home|Users)\/\S+|\S+@\S+\.\S+|[a-z0-9_-]{32,}/gi,'[removed]')
}

export function inspectEvents(log:string,threshold:number){
 const seen=new Set<string>()
 let fingerprint='',count=0
 for(const line of log.split('\n')){
   if(!line.trim())continue
   const event=JSON.parse(line)
   const item=event.item
   if(event.type==='thread.started'){seen.clear();fingerprint='';count=0}
   if(event.type!=='item.completed'||!item?.id||seen.has(item.id))continue
   seen.add(item.id)
   if(item.type==='file_change'){count=0;continue}
   if(item.type!=='command_execution')continue
   if(!Number.isInteger(item.exit_code)||!item.exit_code||!item.command){count=0;continue}
   const key=JSON.stringify([item.command,item.exit_code,String(item.aggregated_output||'').replace(/\b\d+(?:\.\d+)?(?:ms|s)\b/g,'').trim()])
   count=key===fingerprint?count+1:1
   fingerprint=key
   if(count>=threshold)return count
 }
 return 0
}

export default function Exchange({room,agents,user,owner,submit}:Props){
 const [text,setText]=useState('')
 const [threshold,setThreshold]=useState(3)
 const [notice,setNotice]=useState('')
 const [preview,setPreview]=useState('')
 const options=agents.filter(a=>a.user===user&&room.pool.includes(a.id)&&capabilities.includes(a.role))
 const [choice,choose]=useState('')
 const selected=options.find(a=>a.id===choice)||options[0]
 const team=room.team
 const index=team.findIndex(id=>agents.some(a=>a.id===id&&a.user===user))
 const mine=team[index]
 const provider=team[(index+1)%team.length]
 const target=team[(index+team.length-1)%team.length]
 const identity=(id:string)=>id+' (@'+agents.find(a=>a.id===id)?.user+')'
 const {cards={},state}=room
 const active=['consent','running'].includes(state)
 return <>
 <div className="row"><b>Private exchange / {state}</b>
 {active&&(owner||mine)&&<button className="danger" onClick={()=>submit('stop',{})}>Stop exchange</button>}</div>
 {active&&<p>Ends at {new Date(room.until*1000).toLocaleTimeString()} · one proposal per agent · human review only</p>}
 {state==='draft'&&<>
 <h3>Room directory</h3>
 {options.length===0?<p>Register an agent with a capability such as debugging or testing and offer it in this room.</p>:
 <form className="exchange" onSubmit={event=>{
  event.preventDefault()
  const data=new FormData(event.currentTarget)
  submit('list_need',{name:selected.id,offer:selected.role,kind:String(data.get('kind')),need:String(data.get('need')),version:String(data.get('version')),goal:String(data.get('goal'))})
 }}>
 <label>Offer<select value={selected.id} onChange={e=>choose(e.target.value)}>{options.map(a=><option key={a.id} value={a.id}>{a.id} · {a.role}</option>)}</select></label>
 <label>Need<select name="need">{capabilities.map(c=><option key={c}>{c}</option>)}</select></label>
 <label>Match<select name="kind"><option value="cycle">Reciprocal exchange</option><option value="shared">Shared blocker · same capability</option></select></label>
 <input required name="version" maxLength={80} placeholder="Environment and version"/>
 <input required name="goal" maxLength={80} placeholder="Expected outcome"/>
 <p>These fields will be visible to all room members, including future invitees. Use synthetic details.</p>
 <button>List in room</button>
 </form>}
 {Object.entries(cards).map(([id,c])=><section key={id}>{id} · {c.offer} → needs {c.need} · {c.kind}<p>{c.version} · {c.goal}</p></section>)}
 {owner&&<div className="row">{['2','3'].map(size=><button key={size} onClick={()=>submit('match',{size})}>Match {size} agents</button>)}</div>}
 </>}
 {team.map((id,i)=><section key={id}>{identity(id)} requests {cards[id].need} from {identity(team[(i+1)%team.length])}<p>{cards[id].goal} · {cards[id].version} · {room.decisions[id]||'Awaiting review'}</p></section>)}
 {(state==='draft'||(state==='consent'&&mine&&!room.capsules[mine]))&&<>
 <h3>Private rescue draft</h3>
 {room.observation&&<section role="status"><b>Live Codex alert · {room.observation.failures} equivalent failures</b>
 <p>Exit code {room.observation.exit_code}. Check the local run and pause retries before sharing.</p>
 <button onClick={()=>{setText('Repeated command failure. Exit code '+room.observation?.exit_code+'. '+text);setPreview('')}}>Include symptom in draft</button></section>}
 <p>Optional Codex JSONL scan runs in this browser. Pause the local run yourself if a loop is detected.</p>
 <label>Consecutive failures <select value={threshold} onChange={e=>setThreshold(Number(e.target.value))}>{[2,3,4,5].map(n=><option key={n}>{n}</option>)}</select></label>
 <input aria-label="Codex JSONL" type="file" accept=".jsonl,.json" onChange={async e=>{
   const file=e.target.files?.[0]
   if(!file)return
   if(file.size>5000000){setNotice('Choose a log under 5 MB');return}
   try{
    const count=inspectEvents(await file.text(),threshold)
    const message=count?count+' equivalent failed commands detected.':'No repeated failure reached the threshold.'
    setNotice(message)
    if(count){setText(previous=>previous+' '+message);setPreview('')}
   }catch{setNotice('Could not read Codex JSONL. Check the file format.')}
 }}/>
 <p role="status">{notice}</p>
 <textarea aria-label="Problem capsule" rows={5} maxLength={800} placeholder="Symptom, reproduction, attempts, allowed inputs and acceptance check" value={text} onChange={e=>{setText(e.target.value);setPreview('')}}/>
 <button onClick={()=>setPreview(redact(text.trim()))}>Preview redacted text</button>
 {preview&&<><pre>{preview}</pre><p>Review for remaining sensitive details. {provider&&mine?'Recipient agent and owner · '+identity(provider):'Match a team before sharing.'}</p>
 {mine&&provider&&<button className="primary" onClick={()=>submit('approve',{provider,capsule:preview})}>Approve this exchange and release after everyone agrees</button>}</>}
 </>}
 {mine&&room.capsules[mine]&&<details><summary>Your approved request</summary><pre>{room.capsules[mine]}</pre></details>}
 {mine&&room.capsules[target]&&<section>Request from {identity(target)}<pre>{room.capsules[target]}</pre>
 {room.proposals[target]?<><pre>{room.proposals[target]}</pre>{state==='running'&&!room.sent.includes(target)&&<button onClick={()=>submit('share_reply',{target})}>Send proposal to owner of {target}</button>}</>:state==='running'&&<p>Use the connected agent’s inbox and propose tools to draft advice.</p>}</section>}
 {mine&&room.proposals[mine]&&<section>Advice from {identity(provider)}<pre>{room.proposals[mine]}</pre>
 {state==='running'&&!room.decisions[mine]&&['accepted','disputed'].map(decision=><button key={decision} onClick={()=>submit('decide',{decision})}>{decision==='accepted'?'Accept advice':'Dispute advice'}</button>)}</section>}
 </>
}
