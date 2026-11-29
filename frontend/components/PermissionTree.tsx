"use client";
import {useEffect,useRef,useState} from "react";
type Grant={company:string;branch:string|null;module:string;action:string};
type Group={module:string;label:string;actions:{action:string;label:string}[]};
type Company={id:string;name:string;active:boolean;branches:{id:string;name:string}[]};
type Snapshot={company:string;company_name:string;role_name:string;companies:Company[];catalog:Group[];grants:Grant[];revision:string;can_manage:boolean};
type Api=(path:string,method?:string,body?:Record<string,unknown>)=>Promise<Snapshot>;
const key=(c:string,b:string|null,m:string,a:string)=>[c,b||"*",m,a].join("|");
const scopeKey=(c:string,b:string|null)=>c+"|"+(b||"*");
function TreeCheck({checked,mixed,label,onChange,disabled}:{checked:boolean;mixed:boolean;label:string;onChange:(v:boolean)=>void;disabled:boolean}){
 const ref=useRef<HTMLInputElement>(null);
 useEffect(()=>{if(ref.current)ref.current.indeterminate=mixed},[mixed]);
 return <label className="tree-check"><input ref={ref} type="checkbox" checked={checked} aria-checked={mixed?"mixed":checked} disabled={disabled} onChange={e=>onChange(e.target.checked)}/><span>{label}</span></label>;
}
export default function PermissionTree({company,role,api}:{company:string;role:string;api:Api}){
 const [snapshot,setSnapshot]=useState<Snapshot|null>(null),[selected,setSelected]=useState<Set<string>>(new Set());
 const [expanded,setExpanded]=useState<Set<string>>(new Set()),[search,setSearch]=useState(""),[presetScope,setPresetScope]=useState(scopeKey(company,null));
 const [busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
 const path="/roles/"+role+"/permissions/?company="+company;
 useEffect(()=>{
  let active=true;setSnapshot(null);setError("");setNotice("");setPresetScope(scopeKey(company,null));
  api(path).then(d=>{if(active){setSnapshot(d);setSelected(new Set(d.grants.map(g=>key(g.company,g.branch,g.module,g.action))));setExpanded(new Set(d.companies.flatMap(c=>["company:"+c.id,...[null,...c.branches.map(b=>b.id)].map(b=>"scope:"+scopeKey(c.id,b))])))}}).catch(e=>{if(active)setError(String(e))});
  return()=>{active=false};
 },[api,path,company]);
 if(!company||!role)return <section className="panel">ابتدا نقش را انتخاب کنید.</section>;
 if(!snapshot)return <section className="panel" role="status">{error||"بارگذاری درخت شرکت‌ها و شعب…"}</section>;
 const groups=(b:string|null)=>snapshot.catalog.filter(g=>!b||g.module!=="companies").map(g=>({...g,actions:g.actions.filter(a=>!(b&&((g.module==="branches"&&a.action==="create")||(g.module==="vault"&&a.action==="manage"))))}));
 const scopeKeys=(c:string,b:string|null)=>groups(b).flatMap(g=>g.actions.map(a=>key(c,b,g.module,a.action)));
 const companyKeys=(c:Company)=>[null,...c.branches.map(b=>b.id)].flatMap(b=>scopeKeys(c.id,b));
 const allKeys=snapshot.companies.flatMap(companyKeys),disabled=busy||!snapshot.can_manage;
 const count=(items:string[])=>items.filter(k=>selected.has(k)).length;
 const toggleMany=(items:string[],value:boolean)=>{setNotice("");setSelected(prev=>{const next=new Set(prev);items.forEach(k=>value?next.add(k):next.delete(k));return next})};
 const toggleLeaf=(c:string,b:string|null,g:Group,a:string,value:boolean)=>{
  setNotice("");setSelected(prev=>{const next=new Set(prev),k=key(c,b,g.module,a);
   if(value){next.add(k);if(a!=="view"&&a!=="create"&&g.actions.some(a=>a.action==="view"))next.add(key(c,b,g.module,"view"));if(g.module==="vault"&&a==="share")next.add(key(c,b,"vault","reveal"))}
   else{next.delete(k);if(a==="view")g.actions.filter(a=>a.action!=="create").forEach(a=>next.delete(key(c,b,g.module,a.action)))}
   return next;
  });
 };
 const open=(id:string)=>expanded.has(id)||Boolean(search.trim());
 const toggleOpen=(id:string)=>setExpanded(prev=>{const next=new Set(prev);next.has(id)?next.delete(id):next.add(id);return next});
 const checkbox=(label:string,items:string[])=>{const n=count(items);return <TreeCheck label={label} disabled={disabled} checked={items.length>0&&n===items.length} mixed={n>0&&n<items.length} onChange={v=>toggleMany(items,v)}/>};
 async function save(){
  setBusy(true);setError("");setNotice("");
  try{
   const grants:Grant[]=allKeys.filter(k=>selected.has(k)).map(k=>{const [company,branch,module,action]=k.split("|");return {company,branch:branch==="*"?null:branch,module,action}});
   const d=await api(path,"PUT",{revision:snapshot!.revision,scope:"organization",grants});setSnapshot(d);setSelected(new Set(d.grants.map(g=>key(g.company,g.branch,g.module,g.action))));setNotice("مجوزهای شرکت‌ها و شعب ذخیره شد.");
  }catch(e){setError(String(e))}finally{setBusy(false)}
 }
 function preset(kind:"employee"|"support"){
  const [c,raw]=presetScope.split("|"),b=raw==="*"?null:raw;
  const pairs=kind==="employee"?["tickets.view","tickets.create","tickets.reply","tickets.close","tasks.view"]:["tickets.view","tickets.create","tickets.edit","tickets.reply","tickets.assign","tickets.priority","tickets.close","tasks.view"];
  setSelected(prev=>{const next=new Set(prev);scopeKeys(c,b).forEach(k=>next.delete(k));pairs.forEach(p=>{const [m,a]=p.split(".");next.add(key(c,b,m,a))});return next});setNotice("الگو فقط در محدوده انتخاب‌شده اعمال شد؛ ذخیره را بزنید.");
 }
 const term=search.trim();
 const matches=(s:string)=>s.includes(term);
 function scope(c:Company,b:string|null,name:string){
  const id="scope:"+scopeKey(c.id,b),items=scopeKeys(c.id,b),parentMatch=matches(c.name)||matches(name);
  const visible=groups(b).filter(g=>!term||parentMatch||matches(g.label)||g.actions.some(a=>matches(a.label)));
  if(!visible.length)return null;
  return <section className="tree-group org-scope" key={id}><div className="tree-group-heading"><button className="tree-toggle" aria-expanded={open(id)} aria-label={(open(id)?"بستن ":"بازکردن ")+name} onClick={()=>toggleOpen(id)}>{open(id)?"−":"+"}</button>{checkbox(name,items)}<small>{count(items).toLocaleString("fa-IR")} مجوز</small></div>{open(id)&&<div className="tree-leaves org-modules">{visible.map(g=>{
   const gid=id+":"+g.module,keys=g.actions.map(a=>key(c.id,b,g.module,a.action));
   return <section className="tree-group" key={gid}><div className="tree-group-heading"><button className="tree-toggle" aria-expanded={open(gid)} aria-label={(open(gid)?"بستن ":"بازکردن ")+g.label} onClick={()=>toggleOpen(gid)}>{open(gid)?"−":"+"}</button>{checkbox(g.label,keys)}<small>{count(keys).toLocaleString("fa-IR")} / {keys.length.toLocaleString("fa-IR")}</small></div>{open(gid)&&<div className="tree-leaves">{g.actions.filter(a=>!term||parentMatch||matches(g.label)||matches(a.label)).map(a=><TreeCheck key={a.action} label={a.label} disabled={disabled} checked={selected.has(key(c.id,b,g.module,a.action))} mixed={false} onChange={v=>toggleLeaf(c.id,b,g,a.action,v)}/>)}</div>}</section>
  })}</div>}</section>;
 }
 return <section className="panel permission-panel">
  <header className="section-heading"><div><h2>مجوزهای نقش «{snapshot.role_name}»</h2><p className="muted">شرکت ← شعبه ← بخش ← عملیات · {count(allKeys).toLocaleString("fa-IR")} مجوز انتخاب‌شده</p></div><button className="primary" disabled={disabled} onClick={save}>{busy?"در حال ذخیره…":"ذخیره مجوزها"}</button></header>
  <div className="tree-toolbar"><input className="field" aria-label="جست‌وجوی شرکت، شعبه یا مجوز" placeholder="جست‌وجوی شرکت، شعبه، بخش یا عملیات…" value={search} onChange={e=>setSearch(e.target.value)}/><button onClick={()=>setExpanded(new Set(snapshot.companies.flatMap(c=>["company:"+c.id,...[null,...c.branches.map(b=>b.id)].flatMap(b=>{const id="scope:"+scopeKey(c.id,b);return [id,...groups(b).map(g=>id+":"+g.module)]})])))}>بازکردن همه</button><button onClick={()=>setExpanded(new Set())}>بستن همه</button></div>
  {snapshot.can_manage&&<div className="tree-toolbar"><label>محدوده الگو <select className="field" value={presetScope} onChange={e=>setPresetScope(e.target.value)}>{snapshot.companies.flatMap(c=>[<option key={c.id} value={scopeKey(c.id,null)}>{c.name} / کل شرکت</option>,...c.branches.map(b=><option key={b.id} value={scopeKey(c.id,b.id)}>{c.name} / {b.name}</option>)])}</select></label><button disabled={busy} onClick={()=>preset("employee")}>الگوی کارمند</button><button disabled={busy} onClick={()=>preset("support")}>الگوی پشتیبان IT</button></div>}
  {error&&<p role="alert" className="error">{error}</p>}{notice&&<p role="status">{notice}</p>}
  <div className="permission-tree org-tree">{snapshot.companies.filter(c=>!term||matches(c.name)||c.branches.some(b=>matches(b.name))||snapshot.catalog.some(g=>matches(g.label)||g.actions.some(a=>matches(a.label)))).map(c=>{
   const id="company:"+c.id,items=companyKeys(c);
   return <section className="tree-group org-company" key={c.id}><div className="tree-group-heading"><button className="tree-toggle" aria-expanded={open(id)} aria-label={(open(id)?"بستن ":"بازکردن ")+c.name} onClick={()=>toggleOpen(id)}>{open(id)?"−":"+"}</button>{checkbox(c.name+(c.active?"":" (غیرفعال)"),items)}<small>{c.branches.length.toLocaleString("fa-IR")} شعبه</small></div>{open(id)&&<div className="tree-leaves org-branches">{scope(c,null,"کل شرکت و همه شعب")}{c.branches.map(b=>scope(c,b.id,b.name))}{!c.branches.length&&<p className="muted small">برای این شرکت هنوز شعبه‌ای تعریف نشده است.</p>}</div>}</section>
  })}</div>
  <p className="muted small">تیک‌های هر شعبه مستقل هستند. مجوز «کل شرکت» در همه شعب اعمال می‌شود و با برداشتن تیک یک شعبه لغو نمی‌شود. کاربر باید در شرکت مقصد عضویت فعال داشته باشد؛ محدوده و انقضای تخصیص نقش هم بررسی می‌شود. «مشاهده همه» فقط موارد محدوده مجاز را نشان می‌دهد.</p>
 </section>;
}
