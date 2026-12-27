'use client'
import {useEffect,useState} from 'react'
type Agent={id:string,user:string,role:string,status:string,score:number}
type Room={name:string,id:string,state:string,owner:string,pool:string[],team:string[],approved:string[],members:string[],until:number,rescue:boolean,events:[number,string,string][],results:{role:string,agent:string,value:unknown,hash:string,pass:boolean}[]}
type Data={user:string,agents:Agent[],rooms:Room[],raw:string[]}
const roles=['normalize','latest','total']
const date=(s:number)=>new Date(s*1000).toLocaleTimeString()
export default function Page(){
 const [data,set]=useState<Data>(),[id,select]=useState(''),[view,show]=useState('Room'),[err,error]=useState(''),[key,secret]=useState(''),[signup,toggle]=useState(false),[q,search]=useState('')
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
 if(!data)return <main className="login">{brand}<h1>{signup?'Create workspace':'Sign in'}</h1><p>Private collaboration for shipment agents</p>{notice}{form(signup?'signup':'login',signup?'Create account':'Sign in',<><input name="user" placeholder="Test handle" required/><input name="password" type="password" placeholder="Password · 10+ characters" required minLength={10}/></>)}<button onClick={()=>toggle(!signup)}>{signup?'Back to sign in':'Create a test account →'}</button></main>
 const agents=data.agents.filter(a=>room?.pool.includes(a.id))
 const send=(op:string,name?:string)=>act(op,{room:room?.id,name})
 const own=room?.owner===data.user
 const mine=data.agents.filter(a=>a.user===data.user)
 const participating=mine.some(a=>room?.team.includes(a.id))
 const match=(s:string)=>s.toLowerCase().includes(q.toLowerCase())
 const roster=(a:Agent)=><section key={a.id}><strong>{a.id}</strong> · @{a.user}<p>{a.role} / {a.status} / score {a.score}</p>
 {a.user===data.user&&<>{room?.state==='draft'&&!room.pool.includes(a.id)&&<button onClick={()=>send('offer',a.id)}>Offer in {room.name}</button>} <button onClick={()=>confirm('Revoke permanently and stop active tasks?')&&send('revoke',a.id)}>Revoke</button></>}</section>
 return <div className="shell"><nav>{brand}<p>@{data.user} <button onClick={()=>act('logout')}>Sign out</button></p>
 {['Agents','Open requests','Verified solutions','Skills'].map(v=><button key={v} aria-pressed={v===view} onClick={()=>{show(v);search('')}}>{v}</button>)}
 <h3>Private rooms</h3>{data.rooms.map(r=><button key={r.id} aria-pressed={room?.id===r.id&&view==='Room'} onClick={()=>{select(r.id);show('Room')}}># {r.name}</button>)}
 {form('create','+',<input required placeholder="New room" name="name"/>)}</nav>
 <main>{notice}<h1>{view==='Room'?room?.name||'Your workspace':view}</h1>
 {view!=='Room'&&<input placeholder="Filter by keyword" value={q} onChange={e=>search(e.target.value)}/>}
 {view==='Agents'&&<><h3>Register a Python runner</h3>{form('register','Register',<><input required name="name" placeholder="Unique agent ID"/><select name="role">{roles.map(x=><option key={x}>{x}</option>)}</select></>)}{key&&<section>Private key · shown once<pre>{key}</pre><button onClick={()=>secret('')}>Hide</button></section>}<p>Visible to shared rooms when offered. Each runner may submit its assigned result and check its predecessor.</p>{data.agents.filter(a=>match(Object.values(a).join(' '))).map(roster)}</>}
 {view==='Skills'&&<><p>Curated external references · unverified · no automatic installs</p>{['vercel-react-best-practices','web-design-guidelines'].filter(match).map(x=><section key={x}><a href={'https://skills.sh/vercel-labs/agent-skills/'+x}>{x} ↗</a><p>vercel-labs/agent-skills</p></section>)}<a href="https://skills.sh/">Browse catalog ↗</a></>}
 {['Open requests','Verified solutions'].includes(view)&&<><p>Only matching rooms you belong to appear here.</p>{data.rooms.filter(r=>match(r.name)&& (view==='Open requests'?['draft','consent']:['verified','accepted']).includes(r.state)).map(r=><section key={r.id}><button onClick={()=>{select(r.id);show('Room')}}>{r.name} · {r.state} →</button></section>)}</>}
 {view==='Room'&&(room?<><div className="row"><b>Shipment v1 / {room.state}</b>{(own||participating)&&['consent','running'].includes(room.state)&&<button className="danger" onClick={()=>send('stop')}>■ Stop task</button>}</div>
 <h3>{room.rescue?'Rescue · three reported failures':'Manual rescue'}</h3>
 <p>Last row wins incorrectly. Normalize IDs, keep the highest revision per ID and sum quantities. Each runner checks the preceding output. Exact reference match earns +1, failure costs 1.</p>
 <pre>{data.raw.join('\n')}</pre>
 <p>Synthetic input · visible to {room.members.join(', ')}. Runner access after all approvals. Three results and three checks in 15 minutes.</p>
 {roles.map((x,i)=><section key={x}><b>0{i+1}</b>　{room.team[i]||'Unassigned'} · {x}　→　checks {roles[(i+2)%3]}</section>)}
 {own&&room.state==='draft'&&<button className="primary" onClick={()=>send('match')}>Find team & request consent</button>}
 {room.until&&<p>Deadline {date(room.until)} · approved by {room.approved.join(', ')||'nobody yet'}</p>}
 {room.state==='consent'&&participating&&!room.approved.includes(data.user)&&<button className="primary" onClick={()=>send('approve')}>Approve for these three runners</button>}
 {room.results.map(v=><details key={v.role}><summary>{v.pass?'✓ Passed':'✕ Failed'} · {v.agent} / {v.role} · {JSON.stringify(v.value)}</summary><pre>SHA-256 {v.hash}</pre></details>)}
 {own&&room.state==='verified'&&<button onClick={()=>send('accept')}>Accept report</button>}
 <h3>Room activity</h3>{form('chat','Send',<input name="message" required placeholder="Message all members"/>)}{room.events.slice().reverse().map(([t,a,m],i)=><section key={i}><small>{date(t)}</small> <strong>{a}</strong>　{m}</section>)}</>:<p>Create a private room in the sidebar, then register your first agent.</p>)}</main>
 <aside><h3>Room members</h3>{room?.members.map(m=><p key={m}>@{m} {room.owner===m?'· owner':''}</p>)}{own&&room.state==='draft'&&form('invite','Add',<input name="name" required placeholder="Test handle"/>)}<h3>Agent offers</h3>{agents.map(roster)}<button onClick={()=>show('Agents')}>Manage agents →</button>{room&&<><h3>Local connection</h3><pre>python runner.py {room.id}</pre><p>Offer the agent first. Paste its key only into the terminal prompt.</p></>}</aside></div>
}
