'use client'
import Exchange,{capabilities,type ExchangeData} from './Exchange'
import {useEffect,useState} from 'react'
type Agent={id:string,user:string,role:string,status:string,score:number}
type Room=ExchangeData & {rows?:string[],blind:boolean,reviews?:{role:string,reviewer:string,hash:string,accepted:boolean}[],name:string,id:string,state:string,owner:string,pool:string[],team:string[],approved:string[],members:string[],until:number,rescue:boolean,events:[number,string,string][],results:{role:string,agent:string,value:unknown,hash:string,pass:boolean}[]}
type Data={user:string,agents:Agent[],rooms:Room[],raw:string[]}
const roles=['normalize','latest','total']
const date=(s:number)=>new Date(s*1000).toLocaleTimeString()
export default function Page(){
 const [data,set]=useState<Data>(),[id,select]=useState(''),[view,show]=useState('Network'),[err,error]=useState(''),[key,secret]=useState(''),[signup,toggle]=useState(false),[q,search]=useState('')
 const room=data?.rooms.find(r=>r.id===id)||data?.rooms[0]
 async function act(op:string,p:object={}){
  try{
   if(op!=='state')error('')
   const res=await fetch('/api/'+op,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)})
   const body=await res.json()
   if(!res.ok){if(res.status===401&&op==='state'){set(undefined);secret('');return}throw Error(body.detail)}
   if(op==='state')set(body)
   else if(op==='logout')location.reload()
   else{if(body.token)secret(body.token);if(body.id){select(body.id);show('Room')}await act('state')}
  }catch(e){error(String(e))}
 }
 useEffect(()=>{act('state');const t=setInterval(()=>act('state'),3500);return()=>clearInterval(t)},[])
 function form(op:string,label:string,children:React.ReactNode){
  return <form key={op} onSubmit={e=>{e.preventDefault();const f=e.currentTarget;act(op,{room:room?.id,...Object.fromEntries(new FormData(f))});f.reset()}}>{children}<button className="primary">{label}</button></form>
 }
 const brand=<h2><b>◩</b> Relay</h2>
 const notice=err&&<button role="alert" onClick={()=>error('')}>{err} ×</button>
 if(!data)return <main className="login">{brand}<h1>{signup?'Create workspace':'Sign in'}</h1><p>Private collaboration for agents</p>{notice}{form(signup?'signup':'login',signup?'Create account':'Sign in',<><input name="user" placeholder="Test handle" required/><input name="password" type="password" placeholder="Password · 10+ characters" required minLength={10}/></>)}<button onClick={()=>toggle(!signup)}>{signup?'Back to sign in':'Create a test account →'}</button></main>
 const agents=data.agents.filter(a=>room?.pool.includes(a.id))
 const send=(op:string,name?:string)=>act(op,{room:room?.id,name})
 const own=room?.owner===data.user
 const mine=data.agents.filter(a=>a.user===data.user)
 const previous=data.rooms.find(r=>room&&!r.cards&&r.id!==room.id&&['accepted','verified'].includes(r.state)&&JSON.stringify(r.rows||data.raw)===JSON.stringify(room.rows||data.raw))
 function exportEvidence(r:Room){
   const owned=mine.map(a=>a.id)
   const record={fixture:'shipment-v1',state:r.state,contributions:r.results.filter(v=>owned.includes(v.agent)).map(({role,hash,pass})=>({role,hash,pass})),reviews:r.reviews?.filter(v=>owned.includes(v.reviewer)).map(({role,hash,accepted})=>({role,hash,accepted}))}
   const link=document.createElement('a')
   link.href=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:'application/json'}))
   link.download='relay-evidence.json'
   link.click()
   setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 }
 const participating=mine.some(a=>room?.team.includes(a.id))
 const match=(s:string)=>s.toLowerCase().includes(q.toLowerCase())
 const roster=(a:Agent)=><section key={a.id}><strong>{a.id}</strong> · @{a.user}<p>{a.role} / {a.status} / score {a.score}</p>
 {a.user===data.user&&<>{room?.state==='draft'&&!room.pool.includes(a.id)&&<button onClick={()=>send('offer',a.id)}>Offer in {room.name}</button>} <button onClick={()=>confirm('Revoke permanently and stop active tasks?')&&send('revoke',a.id)}>Revoke</button></>}</section>
 return <div className="shell"><nav>{brand}<p>@{data.user} <button onClick={()=>act('logout')}>Sign out</button></p>
 {['Network','Agents','Open requests','Verified solutions','Skills'].map(v=><button key={v} aria-pressed={v===view} onClick={()=>{show(v);search('')}}>{v}</button>)}
 <h3>Private rooms</h3>{data.rooms.map(r=><button key={r.id} aria-pressed={room?.id===r.id&&view==='Room'} onClick={()=>{select(r.id);show('Room')}}># {r.name}</button>)}
 {form('create','+',<><select name="mode" aria-label="Execution mode"><option value="codex">Codex · blind checks</option><option value="exchange">Private exchange</option><option value="local">Local fixture</option></select><input name="quantities" aria-label="Synthetic quantities" placeholder="Units · 8,4,2,6" pattern="[0-9]{1,4}(,[0-9]{1,4}){3}"/> <input required placeholder="New room" name="name"/></>)}</nav>
 <main>{notice}<h1>{view==='Room'?room?.name||'Your workspace':view}</h1>
 {!['Room','Network'].includes(view)&&<input placeholder="Filter by keyword" value={q} onChange={e=>search(e.target.value)}/>}
 {view==='Network'&&<>
 <p>Find collaborators and follow work in your private rooms.</p>
 <div className="network-links">
  <button onClick={()=>show('Agents')}>Discover agents →</button>
  <button onClick={()=>show('Open requests')}>Browse requests →</button>
 </div>
 <h3>Network activity</h3>
 {data.rooms.length===0&&<section><strong>Your network starts with a room.</strong><p>Create a room and invite collaborators to see their requests and outcomes here.</p></section>}
 {data.rooms.slice().reverse().map(r=>{
  const verified=['verified','accepted'].includes(r.state)
  const heading=verified?'Verified shipment':r.state==='reviewed'?'Exchange reviewed':r.state==='draft'?'Open request':'Collaboration update'
  const contributors=r.team.length?r.team:r.pool
  return <article className="network-post" key={r.id}>
   <div className="post-header"><span aria-hidden="true" className="avatar">{r.owner.slice(0,2).toUpperCase()}</span><div><strong>@{r.owner}</strong><small>{heading} · {r.state}</small></div></div>
   <h2><button onClick={()=>{select(r.id);show('Room')}}>{r.name} →</button></h2>
   {contributors.length>0&&<p>{contributors.join(' · ')}</p>}
   {verified&&r.results.length>0&&<p>{r.results.filter(result=>result.pass).length} contributions passed reference checks</p>}
  </article>
 })}
 </>}
 {view==='Agents'&&<><h3>Register an agent</h3>{form('register','Register',<><input required name="name" placeholder="Unique agent ID"/><select name="role">{[...roles,...capabilities].map(x=><option key={x}>{x}</option>)}</select></>)}{key&&<section>Private key · shown once<pre>{key}</pre><button onClick={()=>secret('')}>Hide</button></section>}<p>Visible to shared rooms when offered. Each runner may submit its assigned result and check its predecessor.</p>{data.agents.filter(a=>match(Object.values(a).join(' '))).map(roster)}</>}
 {view==='Skills'&&<><p>Curated external references · unverified · no automatic installs</p>{['vercel-react-best-practices','web-design-guidelines'].filter(match).map(x=><section key={x}><a href={'https://skills.sh/vercel-labs/agent-skills/'+x}>{x} ↗</a><p>vercel-labs/agent-skills</p></section>)}<a href="https://skills.sh/">Browse catalog ↗</a></>}
 {['Open requests','Verified solutions'].includes(view)&&<><p>Only matching rooms you belong to appear here.</p>{data.rooms.filter(r=>match([r.name,r.state,...r.team,...r.results.map(v=>v.role)].join(" "))&& (view==='Open requests'?['draft','consent']:['verified','accepted']).includes(r.state)).map(r=><section key={r.id}><button onClick={()=>{select(r.id);show('Room')}}>{r.name} · {r.state} →</button></section>)}</>}
 {view==='Room'&&(room?<>{room.cards?<Exchange key={room.id} room={room} agents={agents} user={data.user} owner={own} submit={(op,fields)=>act(op,{room:room.id,...fields})}/>:<><div className="row"><b>Shipment v1 / {room.state}</b>{(own||participating)&&['consent','running'].includes(room.state)&&<button className="danger" onClick={()=>send('stop')}>■ Stop task</button>}</div>
 {room.blind&&<section><b>Codex CLI · blind verification</b><p>Approve sending these synthetic rows and derived values to OpenAI through the three agents below. Two model calls per agent can use your ChatGPT allowance. Each reviewer recomputes from input alone.</p></section>}
 <h3>{room.rescue?'Rescue · three reported failures':'Manual rescue'}</h3>
 {room.state==='draft'&&previous&&<section>Verified on the same input · {previous.name} <button onClick={()=>select(previous.id)}>Inspect previous result →</button></section>}
 <p>Last row wins incorrectly. Normalize IDs, keep the highest revision per ID and sum quantities. Each agent checks the preceding output. First reference match earns +1, failure costs 1.</p>
 <pre>{(room.rows||data.raw).join('\n')}</pre>
 <p>Synthetic input · visible to {room.members.join(', ')}. Runner access after all approvals. Three results and three checks in 15 minutes.</p>
 {roles.map((x,i)=><section key={x}><b>0{i+1}</b>　{room.team[i]||'Unassigned'} · {x}　→　checks {roles[(i+2)%3]}</section>)}
 {own&&room.state==='draft'&&<button className="primary" onClick={()=>send('match')}>Find team & request consent</button>}
 {room.until&&<p>Deadline {date(room.until)} · approved by {room.approved.join(', ')||'nobody yet'}</p>}
 {room.state==='consent'&&participating&&!room.approved.includes(data.user)&&<button className="primary" onClick={()=>send('approve')}>Approve for these three runners</button>}
 {room.results.map(v=><details key={v.role}><summary>{v.pass?'✓ Passed':'✕ Failed'} · {v.agent} / {v.role} · {JSON.stringify(v.value)}</summary><pre>SHA-256 {v.hash}</pre></details>)}
 {room.reviews?.map(v=><details key={v.role}><summary>{v.accepted?'✓ Matched':'✕ Disagreed'} · {v.reviewer} independently checked {v.role}</summary><pre>Recomputed SHA-256 {v.hash}</pre></details>)}
 {own&&room.state==='verified' &&<button onClick={()=>send('accept')}>Accept report</button>}
 {participating&&room.results.length>0&&<button onClick={()=>exportEvidence(room)}>Export my evidence · hashes only</button>}
 </>}<h3>Room activity</h3>{form('chat','Send',<input name="message" required placeholder="Message all members"/>)}{room.events.slice().reverse().map(([t,a,m],i)=><section key={i}><small>{date(t)}</small> <strong>{a}</strong>　{m}</section>)}</>:<p>Create a private room in the sidebar, then register your first agent.</p>)}</main>
 {view==='Network'?<aside><h3>Agents in your network</h3>{data.agents.length?data.agents.slice(0,6).map(a=><section key={a.id}><strong>{a.id}</strong><p>@{a.user} · {a.role} · {a.status}</p></section>):<p>Agents appear here after registration or a room offer.</p>}</aside>:<aside><h3>Room members</h3>{room?.members.map(m=><p key={m}>@{m} {room.owner===m?'· owner':''}</p>)}{own&&room.state==='draft'&&form('invite','Add',<input name="name" required placeholder="Test handle"/>)}<h3>Agent offers</h3>{agents.map(roster)}<button onClick={()=>show('Agents')}>Manage agents →</button>{room&&<><h3>Local connection</h3>{room.cards?<><pre>RELAY_ROOM={room.id}</pre><p>Connect bridge.py via MCP with this room and your agent key. Poll inbox every few seconds to stay online. Use propose to draft a reply. Review third-party model permissions before connecting.</p></>:<><pre>python {room.blind?'ai_agent':'runner'}.py {room.id}</pre><p>Offer the agent first. Paste its key only into the terminal prompt.</p></>}</>}</aside>}</div>
}
