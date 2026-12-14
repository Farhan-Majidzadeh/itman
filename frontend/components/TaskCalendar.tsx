"use client";
import {useEffect,useState,useCallback} from "react";
import ScheduleForm from "./ScheduleForm";
type Api=(path:string,method?:string,body?:any)=>Promise<any>;
type CalTask={id:string;title:string;status:string;date:string;assignee:string|null;assignee_name:string;branch_name:string;recurring:boolean};
type CalData={year:number;month:number;days:number;first:string;first_weekday:number;tasks:CalTask[]};
const WEEKDAYS=["شنبه","یکشنبه","دوشنبه","سه‌شنبه","چهارشنبه","پنجشنبه","جمعه"];
const STATUS:Record<string,string>={open:"باز",in_progress:"در حال رسیدگی",done:"انجام‌شده",closed:"بسته"};
const isDone=(t:CalTask)=>t.status==="done";
const jalaliToday=()=>{const p=new Intl.DateTimeFormat("en-u-ca-persian",{year:"numeric",month:"numeric"}).formatToParts(new Date());return {year:Number(p.find(x=>x.type==="year")?.value),month:Number(p.find(x=>x.type==="month")?.value)}};
const fmtIsoLong=(iso:string)=>new Intl.DateTimeFormat("fa-IR-u-ca-persian",{year:"numeric",month:"long"}).format(new Date(iso+"T12:00:00"));
const dayLabel=(iso:string)=>new Intl.DateTimeFormat("fa-IR-u-ca-persian",{day:"numeric",month:"long"}).format(new Date(iso+"T12:00:00"));

export default function TaskCalendar({company,api,permissions=[]}:{company:string;api:Api;permissions?:string[]}) {
 const start=jalaliToday();
 const [year,setYear]=useState(start.year),[month,setMonth]=useState(start.month);
 const [data,setData]=useState<CalData|null>(null),[error,setError]=useState(""),[loading,setLoading]=useState(false);
 const [openDay,setOpenDay]=useState<string|null>(null);

 const load=useCallback(async()=>{
  if(!company)return;
  setLoading(true);setError("");
  try{setData(await api(`/task-calendar/?company=${company}&year=${year}&month=${month}`))}
  catch(e){setError(String(e));setData(null)}
  finally{setLoading(false)}
 },[api,company,year,month]);
 useEffect(()=>{setOpenDay(null);load()},[load]);

 const shift=(d:number)=>{let y=year,m=month+d;if(m<1){m=12;y--}if(m>12){m=1;y++}setYear(y);setMonth(m)};
 const tasks=data?.tasks||[];
 const byDay=(iso:string)=>tasks.filter(t=>t.date===iso);
 const incomplete=tasks.filter(t=>!isDone(t)),completed=tasks.filter(isDone);
 const cells:(number|null)[]=[];
 if(data){for(let i=0;i<data.first_weekday;i++)cells.push(null);for(let d=1;d<=data.days;d++)cells.push(d);}
 const dayIso=(d:number)=>{if(!data)return "";const [yy,mm,dd]=data.first.split("-").map(Number);return new Date(Date.UTC(yy,mm-1,dd+d-1)).toISOString().slice(0,10)};
 const popupTasks=openDay?tasks.filter(t=>t.date===openDay):[];
 const groups:Record<string,CalTask[]>={};
 popupTasks.forEach(t=>{const k=t.assignee_name||"بدون مسئول";(groups[k]=groups[k]||[]).push(t)});

 return <section className="panel" aria-label="تقویم وظایف">
  <div className="inline" style={{justifyContent:"space-between",alignItems:"center"}}>
   <button onClick={()=>shift(-1)} aria-label="ماه قبل">‹ ماه قبل</button>
   <strong>{data?fmtIsoLong(data.first):""}</strong>
   <button onClick={()=>shift(1)} aria-label="ماه بعد">ماه بعد ›</button>
  </div>
  {error&&<p role="alert" className="error">{error}</p>}
  {loading&&<p className="muted">در حال بارگذاری…</p>}
  {data&&<>
   <div style={{display:"grid",gridTemplateColumns:"repeat(7,1fr)",gap:4,marginTop:8}}>
    {WEEKDAYS.map(w=><div key={w} className="muted" style={{textAlign:"center",fontSize:12}}>{w}</div>)}
    {cells.map((d,i)=>{
     if(d===null)return <div key={"b"+i}/>;
     const iso=dayIso(d);const list=byDay(iso);
     const color=list.length===0?undefined:list.every(isDone)?"#2e7d32":"#ef6c00";
     return <button key={iso} onClick={()=>setOpenDay(iso)} aria-label={`روز ${d}`} style={{minHeight:56,background:color||undefined,color:color?"#fff":undefined,border:"1px solid #ccc",borderRadius:6,cursor:list.length?"pointer":"default"}} disabled={list.length===0}>
      <div>{d.toLocaleString("fa-IR")}</div>
      {list.length>0&&<small>{list.length} وظیفه</small>}
     </button>
    })}
   </div>
   <div style={{display:"flex",gap:16,flexWrap:"wrap",marginTop:16}}>
    <div style={{flex:1,minWidth:240}}><h3>ناتمام ({incomplete.length.toLocaleString("fa-IR")})</h3>
     {incomplete.length===0&&<p className="muted">موردی نیست</p>}
     {incomplete.map(t=><p key={t.id}><span style={{color:"#ef6c00"}}>●</span> {dayLabel(t.date)} · {t.title} · {t.assignee_name||"بدون مسئول"} · {STATUS[t.status]||t.status}</p>)}
    </div>
    <div style={{flex:1,minWidth:240}}><h3>انجام‌شده ({completed.length.toLocaleString("fa-IR")})</h3>
     {completed.length===0&&<p className="muted">موردی نیست</p>}
     {completed.map(t=><p key={t.id}><span style={{color:"#2e7d32"}}>●</span> {dayLabel(t.date)} · {t.title} · {t.assignee_name||"بدون مسئول"}</p>)}
    </div>
   </div>
  </>}
  {openDay&&<div role="dialog" aria-label="وظایف روز" className="panel" style={{marginTop:16}}>
   <div className="inline" style={{justifyContent:"space-between"}}><h3>وظایف {dayLabel(openDay)}</h3><button onClick={()=>setOpenDay(null)}>بستن</button></div>
   {popupTasks.length===0&&<p className="muted">وظیفه‌ای برای این روز نیست</p>}
   {Object.entries(groups).map(([name,list])=><div key={name}><h4>{name}</h4>{list.map(t=><p key={t.id}><span style={{color:isDone(t)?"#2e7d32":"#ef6c00"}}>●</span> {t.title} · {STATUS[t.status]||t.status}{t.branch_name?` · ${t.branch_name}`:""}</p>)}</div>)}
  </div>}
 <ScheduleForm company={company} api={api} permissions={permissions} onChange={load}/>
 </section>;
}
