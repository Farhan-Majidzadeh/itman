"use client";
import {useEffect,useState,useCallback} from "react";
type Api=(path:string,method?:string,body?:any)=>Promise<any>;
type Sch={id:string;title:string;month_days:number[];weekdays:number[];assignee:string|null;branch:string|null;active:boolean};
const WEEKDAYS=["شنبه","یکشنبه","دوشنبه","سه‌شنبه","چهارشنبه","پنجشنبه","جمعه"];
const list=(d:any):any[]=>Array.isArray(d)?d:(d?.results||[]);
const fa=(n:number)=>n.toLocaleString("fa-IR");

export default function ScheduleForm({company,api,permissions,onChange}:{company:string;api:Api;permissions:string[];onChange:()=>void}) {
 const [items,setItems]=useState<Sch[]>([]),[branches,setBranches]=useState<any[]>([]),[members,setMembers]=useState<any[]>([]);
 const [open,setOpen]=useState(false),[error,setError]=useState("");
 const [title,setTitle]=useState(""),[branch,setBranch]=useState(""),[assignee,setAssignee]=useState("");
 const [days,setDays]=useState<number[]>([]),[wd,setWd]=useState<number[]>([]);
 const canCreate=permissions.includes("create"),canDelete=permissions.includes("delete");
 const load=useCallback(async()=>{
  try{
   setItems(list(await api(`/task-schedules/?company=${company}`)).filter((s:Sch)=>s.active));
   if(canCreate){
    setBranches(list(await api(`/branches/?company=${company}`)));
    setMembers(list(await api(`/memberships/?company=${company}`)).filter((m:any)=>m.active));
   }
  }catch(e){setError(String(e))}
 },[api,company,canCreate]);
 useEffect(()=>{load()},[load]);
 const toggle=(arr:number[],set:(v:number[])=>void,v:number)=>set(arr.includes(v)?arr.filter(x=>x!==v):[...arr,v].sort((a,b)=>a-b));
 const save=async()=>{
  setError("");
  if(!title.trim()){setError("عنوان را وارد کنید");return}
  if(!days.length&&!wd.length){setError("حداقل یک روز انتخاب کنید");return}
  try{
   await api(`/task-schedules/?company=${company}`,"POST",{title:title.trim(),branch:branch||null,assignee:assignee||null,month_days:days,weekdays:wd});
   setTitle("");setBranch("");setAssignee("");setDays([]);setWd([]);setOpen(false);await load();onChange();
  }catch(e){setError(String(e))}
 };
 const remove=async(s:Sch)=>{
  if(!confirm(`تکرار «${s.title}» غیرفعال شود؟`))return;
  try{await api(`/task-schedules/${s.id}/?company=${company}`,"DELETE");await load();onChange()}catch(e){setError(String(e))}
 };
 return <section className="panel" aria-label="وظایف تکراری" style={{marginTop:16}}>
  <div className="inline" style={{justifyContent:"space-between",alignItems:"center"}}>
   <h3>وظایف تکراری</h3>
   {canCreate&&<button onClick={()=>setOpen(!open)}>{open?"بستن":"تکرار جدید"}</button>}
  </div>
  {error&&<p role="alert" className="error">{error}</p>}
  {open&&<div>
   <label>عنوان <input value={title} onChange={e=>setTitle(e.target.value)}/></label>
   <label>شعبه <select value={branch} onChange={e=>setBranch(e.target.value)}><option value="">بدون شعبه</option>{branches.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
   <label>مسئول <select value={assignee} onChange={e=>setAssignee(e.target.value)}><option value="">بدون مسئول</option>{members.map(m=><option key={m.id} value={m.user}>{m.display_name||m.username}</option>)}</select></label>
   <p>روز ماه (شمسی):</p>
   <div style={{display:"flex",flexWrap:"wrap",gap:4}}>{Array.from({length:31},(_,i)=>i+1).map(d=><button key={d} type="button" aria-pressed={days.includes(d)} onClick={()=>toggle(days,setDays,d)} style={{minWidth:36,background:days.includes(d)?"#2e7d32":undefined,color:days.includes(d)?"#fff":undefined}}>{fa(d)}</button>)}</div>
   <p>روز هفته (اختیاری):</p>
   <div style={{display:"flex",flexWrap:"wrap",gap:4}}>{WEEKDAYS.map((w,i)=><button key={w} type="button" aria-pressed={wd.includes(i)} onClick={()=>toggle(wd,setWd,i)} style={{background:wd.includes(i)?"#2e7d32":undefined,color:wd.includes(i)?"#fff":undefined}}>{w}</button>)}</div>
   <p className="muted">اگر هر دو انتخاب شود، وظیفه در روزهای ماه و همچنین در روزهای هفته انتخاب‌شده ساخته می‌شود.</p>
   <button onClick={save}>ذخیره</button>
  </div>}
  {items.length===0&&<p className="muted">تکراری تعریف نشده</p>}
  {items.map(s=><p key={s.id}>{s.title} · روز ماه: {s.month_days.map(fa).join("، ")||"—"}{s.weekdays.length?` · ${s.weekdays.map(i=>WEEKDAYS[i]).join("، ")}`:""} {canDelete&&<button onClick={()=>remove(s)}>غیرفعال</button>}</p>)}
 </section>;
}
