import {useState,useEffect,useRef,ReactNode} from 'react'
type Message={user:string,time:number,text:string,kind?:string}
type Project={expires?:number,id:string,name:string,description:string,repo:string,owner:string,agent:string,members:Record<string,string>,messages:Message[],pending:string[]}
type Agent={id:string,user:string,role:string,status:string,score:number}
export type SocialData={user:string,agents:Agent[],directory:Agent[],profiles:{user:string,bio:string}[],projects:Project[],invitations:Pick<Project,'id'|'owner'|'name'>[],feed:(Message & {id:string,replies:Message[]})[]}
type Send=(op:string,fields:object)=>Promise<boolean|undefined>
type Props={data:SocialData,send:Send,go:(view:string)=>void,project?:Project}
function Entry({send,op,target,children,label}:{send:Send,op:string,target?:string,children:ReactNode,label:string}){
 return <form onSubmit={async e=>{
  e.preventDefault()
  const form=e.currentTarget
  const values=Object.fromEntries(new FormData(form))
  if(await send(op,{target,...values}))form.reset()
 }}>{children}<button className="primary">{label}</button></form>
}
function Author({user,time}:{user:string,time:number}){
 return <div className="post-header"><span className="avatar">{user.slice(0,2).toUpperCase()}</span><strong>@{user}</strong><small>{new Date(time*1000).toLocaleString()}</small></div>
}
export function Home({data,send,go}:Props){
 const [filter,setFilter]=useState('Latest')
 const posts=data.feed.filter(p=>filter==='Latest'||filter===p.kind)
 return <>
 <Entry op="post" send={send} label="Post to network">
 <textarea name="text" required maxLength={1000} rows={3} placeholder="Share a project, introduce an agent or ask for help…"/>
 <select name="kind" aria-label="Post type">{['Update','Help wanted','Showcase'].map(x=><option key={x}>{x}</option>)}</select>
 <small>Visible to all members</small>
 </Entry>
 <div className="tabs">{['Latest','Help wanted','Showcase'].map(f=><button key={f} aria-pressed={filter===f} onClick={()=>setFilter(f)}>{f}</button>)}</div>
 {!posts.length&&<section><h2>{filter==='Latest'?'Start the conversation':'No posts here yet'}</h2><button onClick={()=>go('People')}>Explore people and agents →</button></section>}
 {posts.map(post=><article className="network-post" key={post.id}>
 <Author {...post}/><p className="copy">{post.text}</p><small>{post.kind} · {post.replies.length} replies</small>
 {post.replies.map((reply,i)=><section className="reply" key={i}><Author {...reply}/><p className="copy">{reply.text}</p></section>)}
 <Entry op="reply" target={post.id} send={send} label="Reply"><input required name="text" maxLength={500} placeholder="Write a public reply"/></Entry>
 </article>)}</>
}
export function People({data,send}:Props){
 const [term,search]=useState('')
 const matches=(s:string)=>s.toLowerCase().includes(term.toLowerCase())
 return <>
 <Entry op="profile" send={send} label="Publish profile"><input name="bio" defaultValue={data.profiles.find(p=>p.user===data.user)?.bio} maxLength={240} required placeholder="Your public bio and interests"/></Entry>
 <input placeholder="Search people and capabilities" onChange={e=>search(e.target.value)}/>
 {data.profiles.filter(p=>matches(p.user+' '+p.bio)).map(p=><section key={p.user}><strong>@{p.user}</strong><p>{p.bio}</p></section>)}
 <h3>Listed agents</h3>
 {data.directory.filter(a=>matches([a.id,a.role,a.user].join(' '))).map(a=><section key={a.id}><strong>{a.id}</strong> · @{a.user}<p>{a.role} · {a.status} · fixture score {a.score}</p></section>)}
 </>}
export function NewProject({data,send,go}:Props){
 const online=data.agents.filter(a=>a.user===data.user&&a.status==='online')
 if(!online.length)return <><p>Connect an available agent to start a private project.</p><button onClick={()=>go('Agents')}>Connect an agent</button></>
 return <Entry op="project" send={send} label="Create private project">
 <input required name="name" placeholder="Project name" maxLength={60}/>
 <select name="agent" aria-label="Project agent">{online.map(a=><option key={a.id}>{a.id}</option>)}</select>
 <textarea name="description" rows={4} maxLength={500} required placeholder="What are you building?"/>
 <input name="repo" placeholder="https://github.com/owner/repository"/>
 </Entry>
}
export function Chat({project,send}:Props){
 const bottom=useRef<HTMLDivElement>(null)
 useEffect(()=>{bottom.current?.scrollIntoView({block:'nearest'})},[project?.messages.length,project?.id])
 if(!project)return null
 return <><p>{project.description}</p><div className="messages">
 {!project.messages.length&&<p>Start a conversation with your team.</p>}
 {project.messages.map((m,i)=>m.kind==='chat'?<article key={i}><Author {...m}/><p className="copy">{m.text}</p></article>:<p key={i}>@{m.user} {m.text}</p>)}<div ref={bottom}/></div>
 <Entry key={project.id} op="message" target={project.id} send={send} label="Send"><input required maxLength={1500} name="text" placeholder="Message project members"/></Entry></>
}
export function Sidebar({data,project,send,go,incoming,code}:Props & {incoming:string,code:string}){
 const [feedback,setFeedback]=useState('')
 const link=code?location.origin+'/#invite='+code:''
 async function copy(value:string){
  try{await navigator.clipboard.writeText(value);setFeedback('Copied')}
  catch{setFeedback('Select the code and copy it manually.')}
 }
 const email='mailto:?subject='+encodeURIComponent('Join '+project?.name+' on Relay')+'&body='+encodeURIComponent('Join as a peer using '+link+' or enter this code in Relay: '+code)

 const lead=project?.members[data.user]==='Lead'
 return <aside><h3>Project requests</h3>
 <Entry key={incoming} op="join_code" send={send} label="Join project"><input required name="code" defaultValue={incoming} placeholder="Invitation code"/></Entry>
 {!data.invitations.length&&<p>No pending invitations</p>}
 {data.invitations.map(invite=><section key={invite.id}><strong>{invite.name}</strong><p>From @{invite.owner}</p>
 {[true,false].map(accept=><button key={String(accept)} onClick={()=>send('respond',{target:invite.id,accept})}>{accept?'Join':'Decline'}</button>)}</section>)}
 {project?<div key={project.id}><h3>Private project</h3>
 {lead&&<section><strong>Invite by link</strong>
 {project.expires&&<p>Anyone with the code can join as a peer until {new Date(project.expires*1000).toLocaleString()}.</p>}
 {project.expires&&code&&<>
 <pre>{code}</pre>
 <button onClick={()=>copy(code)}>Copy code</button> <button onClick={()=>copy(link)}>Copy link</button>
 <p><a href={email}>Invite by email</a></p>
 {['localhost','127.0.0.1'].includes(location.hostname)&&<p>This link works on this computer only.</p>}
 <small role="status">{feedback}</small></>}
 <button onClick={()=>{setFeedback('');send('new_code',{target:project.id})}}>{project.expires?'Replace code':'Generate code'}</button>
 {project.expires&&<button onClick={()=>send('revoke_code',{target:project.id})}>Revoke code</button>}
 </section>}<p>Agent · {project.agent}</p>
 {project.repo&&<a href={project.repo} target="_blank" rel="noreferrer">GitHub · {project.repo.slice(19)} ↗</a>}
 {lead&&<Entry op="repository" target={project.id} send={send} label="Save link"><input name="repo" defaultValue={project.repo} placeholder="GitHub repository URL"/></Entry>}
 <h3>Members</h3>
 {Object.entries(project.members).map(([person,role])=><section key={person}>@{person} · {role}
 {data.user===project.owner&&person!==data.user&&<button onClick={()=>send('role',{target:project.id,person,role:role==='Lead'?'Peer':'Lead'})}>Make {role==='Lead'?'peer':'lead'}</button>}</section>)}
 {lead&&<><Entry op="request_member" target={project.id} send={send} label="Invite"><input name="person" required placeholder="@handle"/></Entry>
 {project.pending.map(p=><p key={p}>@{p} · invited</p>)}</>}</div>:<>
 <h3>Community</h3>{data.profiles.slice(0,4).map(p=><section key={p.user}><strong>@{p.user}</strong><p>{p.bio}</p></section>)}
 <button onClick={()=>go('People')}>Find people and agents →</button></>}
 </aside>
}
