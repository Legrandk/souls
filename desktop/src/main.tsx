import React,{useEffect,useState,useRef} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';
type Hit={username:string;filename:string;filesize:number|null;attributes?:[string,string][];upload_speed?:number|null;free_slots?:boolean|null;queue_size?:number|null};
type Transfer=Hit&{state:string;transferred:number;speed:number;local_path?:string;waiting_seconds?:number;queue_position?:number;reason?:string};
type DownloadOutcome={accepted:string[][];duplicates:string[][];failed:{key:string[];error:string}[]};
type Settings={username:string;password:string;download_dir:string;default_extension:string;organize_downloads:boolean;connected?:boolean};
declare global{interface Window{souls:{request:(method:string,params?:unknown)=>Promise<unknown>;directory:()=>Promise<string|null>}}}
const rpc=<T,>(method:string,params?:unknown)=>window.souls.request(method,params) as Promise<T>;
const identity=(h:Hit)=>JSON.stringify([h.username,h.filename]);
const filename=(h:Hit)=>h.filename.split(/[\\/]/).pop()||h.filename;
const folder=(h:Hit)=>h.filename.split(/[\\/]/).slice(-2,-1)[0]||'';
const size=(n:number|null|undefined)=>n==null?'—':n>=1048576?(n/1048576).toFixed(1)+' MB':n>=1024?(n/1024).toFixed(1)+' KB':n+' B';
const percent=(t:Transfer)=>t.filesize?Math.min(100,Math.floor(t.transferred/t.filesize*100)):0;
function App(){
 const [tab,setTab]=useState('Search'),[connected,setConnected]=useState(false),[busy,setBusy]=useState(false),[notice,setNotice]=useState('Loading settings…'),[query,setQuery]=useState(''),[hits,setHits]=useState<Hit[]>([]),[transfers,setTransfers]=useState<Transfer[]>([]),[selected,setSelected]=useState<Set<string>>(new Set()),[focus,setFocus]=useState<string>(''),[settings,setSettings]=useState<Settings>({username:'',password:'',download_dir:'',default_extension:'flac',organize_downloads:true});
 const [queueFeedback,setQueueFeedback]=useState<Map<string,string>>(new Map());
 const [transferFilter,setTransferFilter]=useState('ALL');
 const [retryFeedback,setRetryFeedback]=useState<'idle'|'pending'|'success'|'error'>('idle');
 const retryTimer=useRef<ReturnType<typeof setTimeout>|null>(null);
 const transferGeneration=useRef(0);
 useEffect(()=>()=>{if(retryTimer.current)clearTimeout(retryTimer.current)},[]);
 const [starting,setStarting]=useState(true);
 const running=useRef(false);
 const searchGeneration=useRef(0);
 const submitting=useRef(false);
 const stoppingSearch=useRef(false);
 const [searchState,setSearchState]=useState<'idle'|'searching'|'waiting'|'results'|'error'|'cancelled'>('idle');
 const [searchTerm,setSearchTerm]=useState('');
 const [searchStarted,setSearchStarted]=useState(0);
 useEffect(()=>{
   if(searchState!=='searching')return;
   const timer=setTimeout(()=>setSearchState(s=>s==='searching'?'waiting':s),Math.max(0,20000-(Date.now()-searchStarted)));
   return()=>clearTimeout(timer);
 },[searchState,searchStarted]);
 useEffect(()=>{
   let active=true;
   async function startup(){
     try{
       const saved=await rpc<Settings>('settings');
       if(!active)return;
       const config={...saved,password:''};
       setSettings(config);
       if(!config.username.trim()||!config.download_dir.trim()){
         setTab('Settings');setNotice('Configure your Soulseek account to begin');return;
       }
       setNotice('Connecting to Soulseek…');
       const result=await rpc<{password_saved:boolean}>('connect',config);
       if(!active)return;
       setConnected(true);
       setNotice(result.password_saved?'Connected':'Connected; password not saved in keyring');
     }catch(e){
       if(active){setConnected(false);setTab('Settings');setNotice('Automatic connection failed: '+String(e))}
     }finally{if(active)setStarting(false)}
   }
   void startup();
   return()=>{active=false};
 },[]);
 useEffect(()=>{
   if(connected&&tab==='Search'&&!starting)document.querySelector<HTMLInputElement>('input[aria-label="Search"]')?.focus();
 },[connected,tab,starting]);
 useEffect(()=>{if(!connected)return;let active=true;
 const poll=async()=>{if(running.current)return;running.current=true;const generation=searchGeneration.current;const transferVersion=transferGeneration.current;try{const [h,t]=await Promise.all([rpc<Hit[]>('results'),rpc<Transfer[]>('transfers')]);if(active){if(transferVersion===transferGeneration.current){setTransfers(t);setQueueFeedback(old=>{const next=new Map(old);for(const item of t)next.delete(identity(item));return next})}if(generation===searchGeneration.current&&!submitting.current&&!stoppingSearch.current){setHits(h);if(h.length){setSearchState(s=>s==='searching'||s==='waiting'?'results':s);setNotice(n=>n==='Searching…'?'Results received':n)}}}}catch(e){if(active)setNotice(String(e))}finally{running.current=false}};
 void poll();const timer=setInterval(poll,1000);return()=>{active=false;clearInterval(timer)}},[connected]);
 const act=async(fn:()=>Promise<void>)=>{setBusy(true);try{await fn()}catch(e){setNotice(String(e))}finally{setBusy(false)}};
 const canStop=connected&&['searching','waiting','results'].includes(searchState);
 const stopSearch=async()=>{
   if(!canStop||stoppingSearch.current)return;
   stoppingSearch.current=true;
   const generation=++searchGeneration.current;
   setSearchState('cancelled');setNotice('Search cancelled');
   try{
     const frozen=await rpc<Hit[]>('stop_search');
     if(generation===searchGeneration.current)setHits(frozen);
   }catch(e){if(generation===searchGeneration.current){setSearchState('error');setNotice(String(e))}}
   finally{stoppingSearch.current=false}
 };
 useEffect(()=>{
   const onKey=(e:KeyboardEvent)=>{
     if(e.key==='Escape'&&tab==='Search'&&canStop){e.preventDefault();void stopSearch()}
   };
   window.addEventListener('keydown',onKey);
   return()=>window.removeEventListener('keydown',onKey);
 },[tab,canStop]);
 const navigate=(t:string)=>{setTab(t);setSelected(new Set());setFocus('')};
 const filterOptions=['ALL','DOWNLOADING','QUEUED','FAILED','INCOMPLETE','PAUSED','ABORTED','COMPLETED',...Array.from(new Set(transfers.map(t=>t.state))).filter(s=>!['DOWNLOADING','QUEUED','FAILED','INCOMPLETE','PAUSED','ABORTED','COMPLETE','COMPLETED'].includes(s))];
 const filteredTransfers=transfers.filter(t=>transferFilter==='ALL'||(transferFilter==='COMPLETED'?['COMPLETE','COMPLETED'].includes(t.state):t.state===transferFilter));
 const rows=tab==='Search'?hits:filteredTransfers;
 const current=rows.find(h=>identity(h)===focus);
 const toggle=(h:Hit)=>{const k=identity(h);setFocus(k);setSelected(old=>{const next=new Set(old);next.has(k)?next.delete(k):next.add(k);return next})};
 const chosen=rows.filter(h=>selected.has(identity(h)));const keys=(chosen.length?chosen:current?[current]:[]).map(h=>[h.username,h.filename]);
 const states=new Map(transfers.map(t=>[identity(t),t.state]));
 const rowState=(h:Hit)=>states.get(identity(h))||queueFeedback.get(identity(h))||'Available';
 const downloadable=(h:Hit)=>['Available','QUEUE_ERROR'].includes(rowState(h));
 const downloadKeys=keys.filter(k=>{const h=hits.find(item=>identity(item)===JSON.stringify(k));return h&&downloadable(h)});
 const queueSelected=async()=>{
   const ids=downloadKeys.map(k=>JSON.stringify(k));
   setQueueFeedback(old=>{const next=new Map(old);for(const id of ids)next.set(id,'SUBMITTING');return next});
   setSelected(new Set());
   try{
     const result=await rpc<DownloadOutcome>('download',{keys:downloadKeys});
     setQueueFeedback(old=>{const next=new Map(old);for(const k of result.accepted)next.set(JSON.stringify(k),'QUEUED');for(const k of result.duplicates)next.set(JSON.stringify(k),'QUEUED');for(const item of result.failed)next.set(JSON.stringify(item.key),'QUEUE_ERROR');return next});
     setNotice(result.accepted.length+' queued'+(result.duplicates.length?' · '+result.duplicates.length+' already in transfers':'')+(result.failed.length?' · '+result.failed.length+' failed: '+result.failed[0].error:''));
   }catch(e){
     setQueueFeedback(old=>{const next=new Map(old);for(const id of ids)next.set(id,'QUEUE_ERROR');return next});
     throw e;
   }
 };
 const selectable=rows.filter(h=>tab!=='Search'||downloadable(h));
 const allSelected=selectable.length>0&&selectable.every(h=>selected.has(identity(h)));
 const cancelSelected=async()=>{
   const [ok,errors]=await rpc<[string[][],string[]]>('cancel',{keys,confirmed:true});
   const removed=new Set(ok.map(k=>JSON.stringify(k)));
   transferGeneration.current++;
   setTransfers(old=>old.filter(t=>!removed.has(identity(t))));
   setQueueFeedback(old=>{const next=new Map(old);for(const id of removed)next.delete(id);return next});
   setSelected(old=>new Set([...old].filter(id=>!removed.has(id))));
   if(removed.has(focus))setFocus('');
   setNotice(ok.length+' removed'+(errors.length?' · '+errors.join('; '):''));
 };
 const retryCurrent=async()=>{
   if(retryTimer.current)clearTimeout(retryTimer.current);
   setRetryFeedback('pending');
   try{
     await rpc('retry',{key:JSON.parse(focus)});
     setRetryFeedback('success');setNotice('Retry requested');
   }catch(e){setRetryFeedback('error');throw e}
   finally{retryTimer.current=setTimeout(()=>setRetryFeedback('idle'),1200)}
 };
 const field=<K extends keyof Settings>(k:K,v:Settings[K])=>setSettings(s=>({...s,[k]:v}));
 return <div className="app"><aside><div className="brand">souls<span>.</span></div><div className="subtitle">SOULSEEK CLIENT</div><nav>{['Search','Transfers','Settings'].map((t,i)=><button key={t} className={tab===t?'active':''} disabled={starting} onClick={()=>navigate(t)}><span>{['⌕','↓','⚙'][i]}</span>{t}{t==='Transfers'&&<small>{transfers.length}</small>}</button>)}</nav><div className="connection"><i className={connected?'online':''}/>{connected?'Connected':starting?'Connecting…':'Disconnected'}</div></aside><main><header><div><h1>{tab}</h1><p>{tab==='Search'?'Discover files shared by the community':tab==='Transfers'?'Manage your download queue':'Account and download preferences'}</p></div><span className="pill">{connected?'ONLINE':starting?'CONNECTING':'OFFLINE'}</span></header>
 {tab==='Settings'?<form className="settings" onSubmit={e=>{e.preventDefault();void act(async()=>{setConnected(false);setQueueFeedback(new Map());searchGeneration.current++;setHits([]);setSearchState('idle');const result=await rpc<{password_saved:boolean}>('connect',settings);setConnected(true);field('password','');setNotice(result.password_saved?'Connected':'Connected; password not saved in keyring');navigate('Search')})}}><label>Username<input required value={settings.username} onChange={e=>field('username',e.target.value)}/></label><label>Password<input type="password" autoComplete="current-password" placeholder="Leave empty to use saved password" value={settings.password} onChange={e=>field('password',e.target.value)}/></label><label>Download directory<div className="inline"><input required value={settings.download_dir} onChange={e=>field('download_dir',e.target.value)}/><button type="button" onClick={()=>void window.souls.directory().then(p=>p&&field('download_dir',p))}>Browse</button></div></label><label>Default extension<input value={settings.default_extension} onChange={e=>field('default_extension',e.target.value)} placeholder="All formats"/></label><label className="check"><input type="checkbox" checked={settings.organize_downloads} onChange={e=>field('organize_downloads',e.target.checked)}/>Organize downloads by folder</label><button className="primary" disabled={busy||starting}>Save and connect</button></form>:<>
 {tab==='Search'?<form className="toolbar" onSubmit={e=>{e.preventDefault();if(!connected||busy||submitting.current||stoppingSearch.current||!query.trim())return;
 submitting.current=true;searchGeneration.current++;setHits([]);setSelected(new Set());setFocus('');setSearchTerm(query.trim());setSearchStarted(Date.now());setSearchState('searching');setNotice('Searching…');
 void act(async()=>{try{await rpc('search',{query:query.trim()})}catch(e){if(!stoppingSearch.current)setSearchState('error');throw e}finally{submitting.current=false}})}}><input aria-label="Search" placeholder="Artist, album or filename" value={query} onChange={e=>setQuery(e.target.value)}/><span className="pill">{settings.default_extension.toUpperCase()||'ALL'} default</span><button className="primary" disabled={!connected||busy||!query.trim()}>Search</button>{canStop&&<button type="button" onClick={()=>void stopSearch()} title="Stop search (Esc)">Stop · Esc</button>}</form>:<div className="toolbar"><span>{transfers.filter(t=>t.state==='DOWNLOADING').length} active · {transfers.filter(t=>t.state==='QUEUED').length} queued · {transfers.filter(t=>['COMPLETE','COMPLETED'].includes(t.state)).length} completed</span><label className="transfer-filter">Status <select aria-label="Filter transfers by status" value={transferFilter} onChange={e=>{setTransferFilter(e.target.value);setSelected(new Set());setFocus('')}}>{filterOptions.map(s=><option key={s} value={s}>{s==='ALL'?'All statuses':s}</option>)}</select></label></div>}
 <div className="actions"><span>{rows.length} files · {chosen.length} selected</span><button disabled={!selectable.length||busy} onClick={()=>setSelected(allSelected?new Set():new Set(selectable.map(identity)))}>{allSelected?'Unselect all':'Select all'}</button>{tab==='Search'?<button className="primary" disabled={!connected||busy||!downloadKeys.length} onClick={()=>void act(queueSelected)}>Download</button>:<><button disabled={busy||!keys.length} onClick={()=>{if(confirm('Cancel selected transfers? Partial files may be deleted.'))void act(cancelSelected)}}>Cancel</button><button className={'retry-button retry-'+retryFeedback} disabled={busy||!current||!['QUEUED','FAILED','INCOMPLETE','ABORTED','PAUSED'].includes((current as Transfer).state)} onClick={()=>void act(retryCurrent)}>{retryFeedback==='pending'?'Retrying…':retryFeedback==='success'?'✓ Retried':retryFeedback==='error'?'Retry failed':'Retry'}</button></>}</div>
 <div className="table"><table><thead><tr><th></th><th>File / Folder</th><th>Peer</th><th>Size</th><th>Status</th></tr></thead><tbody>{rows.map(h=><tr key={identity(h)} className={(focus===identity(h)?'focused ':'')+(tab==='Search'&&rowState(h)!=='Available'?'processed '+rowState(h).toLowerCase():'')} onClick={()=>setFocus(identity(h))}><td><input type="checkbox" aria-label={'Select '+filename(h)} checked={selected.has(identity(h))} disabled={tab==='Search'&&!downloadable(h)} onChange={()=>toggle(h)}/></td><td><strong>{filename(h)}</strong><small>{folder(h)}</small></td><td>{h.username}</td><td>{size(h.filesize)}</td><td><span className={'state '+rowState(h).toLowerCase()}>{rowState(h)==='SUBMITTING'?'Queuing…':rowState(h)==='QUEUE_ERROR'?'Queue failed':rowState(h)}</span>{tab==='Transfers'&&<><progress max={100} value={percent(h as Transfer)}/><small>{percent(h as Transfer)}% · {size((h as Transfer).speed)}/s</small></>}</td></tr>)}</tbody></table>{!rows.length&&<div className="empty">{tab==='Search'?(searchState==='searching'?<div className="search-feedback" role="status"><span className="search-spinner" aria-hidden="true"/><strong>Searching…</strong><span>Looking for {searchTerm} on Soulseek</span></div>:searchState==='waiting'?<div className="search-feedback" role="status"><strong>No results yet</strong><span>Still listening for peer responses. Results may arrive later.</span></div>:searchState==='cancelled'?'Search cancelled':searchState==='error'?'Search failed. Try again.':searchState==='idle'?(starting?<div className="search-feedback" role="status"><span className="search-spinner" aria-hidden="true"/><strong>Connecting…</strong><span>Preparing Souls for your search</span></div>:'Enter an artist, album or filename to search.'):'No results yet'):(transferFilter==='ALL'?'No transfers yet':'No transfers with this status')}</div>}</div>
 <section className="inspector"><h3>{tab==='Search'?'FILE DETAILS':'TRANSFER DETAILS'}</h3>{current?<><strong>{filename(current)}</strong><p>{current.username} · {size(current.filesize)}</p><p className="path">{current.filename}</p>{tab==='Transfers'&&<p className="path">Destination: {(current as Transfer).local_path||'Not assigned'} · Queue: {(current as Transfer).queue_position??'Unknown'} · {(current as Transfer).reason||''}</p>}</>:<p>Select a file to inspect its details.</p>}</section></>}
 <footer role="status">{notice}</footer></main></div>
}
createRoot(document.getElementById('root')!).render(<App/>);
