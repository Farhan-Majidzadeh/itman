"use client";
import {FormEvent,useCallback,useEffect,useRef,useState} from "react";
type Api=(path:string,method?:string,body?:any)=>Promise<any>;
type Category={branch:string|null;branch_name:string;id:string;name:string;assignee_name:string};
type Options={company_create?:boolean;categories:Category[];branches:{id:string;name:string}[];staff:{id:string;name:string;branch_ids:string[]|null}[]};
type Ticket={branch:string|null;id:string;title:string;description:string;category:string|null;category_name:string;assignee:string|null;assignee_name:string;creator_name:string;priority:string;status:string;revision:number;updated_at:string;capabilities:Record<string,boolean> & {remote?:boolean;remote_available?:boolean}};
type Message={id:number;author:string;author_name:string;body:string;created_at:string;attachments:{id:string;original_name:string;size:number;download_url:string}[]};
type Event={id:number;actor_name:string;action:string;created_at:string;changes:Record<string,any>};
const STATUS:Record<string,string>={open:"باز",in_progress:"در حال رسیدگی",done:"انجام‌شده",closed:"بسته"};
const PRIORITY:Record<string,string>={low:"کم",normal:"عادی",high:"زیاد",urgent:"فوری"};
const FIELD:Record<string,string>={status:"وضعیت",priority:"اولویت",assignee:"مسئول",category:"دسته",title:"عنوان",description:"شرح",branch:"شعبه"};
const time=(s:string)=>new Date(s).toLocaleString("fa-IR");
const emptyOptions:Options={categories:[],branches:[],staff:[]};

export default function TicketDesk({company,api,permissions,userId}:{company:string;api:Api;permissions:string[];userId:string}) {
 const [options,setOptions]=useState<Options>(emptyOptions),[rows,setRows]=useState<Ticket[]>([]),[next,setNext]=useState<string|null>(null);
 const [selected,setSelected]=useState<Ticket|null>(null),[messages,setMessages]=useState<Message[]>([]),[history,setHistory]=useState<Event[]>([]);
 const [search,setSearch]=useState(""),[filter,setFilter]=useState(""),[categoryFilter,setCategoryFilter]=useState(""),[priorityFilter,setPriorityFilter]=useState(""),[tab,setTab]=useState("related");
 const [error,setError]=useState(""),[notice,setNotice]=useState(""),[busy,setBusy]=useState(false),[loading,setLoading]=useState(false);
 const [compose,setCompose]=useState(false),[form,setForm]=useState({title:"",description:"",category:"",branch:"",priority:"normal",assignee:""});
 const [reply,setReply]=useState(""),[files,setFiles]=useState<File[]>([]),[remoteUrl,setRemoteUrl]=useState(""),[remoteBusy,setRemoteBusy]=useState(false);
 const [change,setChange]=useState<Record<string,string>>({});
 const fileRef=useRef<HTMLInputElement>(null),listSeq=useRef(0),detailSeq=useRef(0);
 const can=(a:string)=>permissions.includes(a);
 const query="?company="+company;
 const listPath="/tickets/"+query+"&search="+encodeURIComponent(search)+(filter?"&status="+filter:"")+(categoryFilter?"&category="+categoryFilter:"")+(priorityFilter?"&priority="+priorityFilter:"")+(tab==="mine"?"&mine=1":tab==="inbox"?"&inbox=1":"");
 const loadList=useCallback(async()=>{
  const seq=++listSeq.current;setLoading(true);
  try{const d=await api(listPath);if(seq===listSeq.current){setRows(d.results);setNext(d.next)}}finally{if(seq===listSeq.current)setLoading(false)}
 },[api,listPath]);
 useEffect(()=>{
  let active=true;
  api("/ticket-options/"+query).then(d=>{if(active)setOptions(d)}).catch(e=>{if(active)setError(String(e))});
  return()=>{active=false;listSeq.current++;detailSeq.current++};
 },[api,query]);
 useEffect(()=>{loadList().catch(e=>setError(String(e)))},[loadList]);
 const selectedId=selected?.id;
 useEffect(()=>{
  if(!selectedId)return;
  let active=true,running=false;
  const poll=async()=>{
   if(running||document.visibilityState==="hidden")return;
   running=true;
   try{
    const [ticket,msgs]=await Promise.all([api("/tickets/"+selectedId+"/"+query),api("/tickets/"+selectedId+"/messages/"+query)]);
    if(active){setSelected(ticket);setMessages(msgs)}
   }catch(e){if(active){setError(String(e));setSelected(null);setMessages([]);setHistory([])}}
   finally{running=false}
  };
  const timer=setInterval(poll,5000);
  return()=>{active=false;clearInterval(timer)};
 },[api,selectedId,query]);
 async function openTicket(id:string){
  const seq=++detailSeq.current;setError("");setNotice("");setChange({});setReply("");setFiles([]);
  if(fileRef.current)fileRef.current.value="";
  try{
   const [ticket,msgs,events]=await Promise.all([api("/tickets/"+id+"/"+query),api("/tickets/"+id+"/messages/"+query),api("/tickets/"+id+"/history/"+query)]);
   if(seq===detailSeq.current){setSelected(ticket);setMessages(msgs);setHistory(events)}
  }catch(e){if(seq===detailSeq.current)setError(String(e))}
 }
 async function createTicket(e:FormEvent){
  e.preventDefault();setBusy(true);setError("");setNotice("");
  try{
   const body:any={...form,category:form.category||null,branch:form.branch||null};
   if(!body.assignee)delete body.assignee;
   const ticket=await api("/tickets/"+query,"POST",body);
   setCompose(false);setForm({title:"",description:"",category:"",branch:"",priority:"normal",assignee:""});
   setNotice("تیکت ثبت شد و بر اساس دسته به مسئول ارجاع شد.");await loadList();await openTicket(ticket.id);
  }catch(e){setError(String(e))}finally{setBusy(false)}
 }
 async function send(e:FormEvent){
  e.preventDefault();if(!selected)return;setBusy(true);setError("");
  try{
   const body=new FormData();body.append("body",reply);files.forEach(f=>body.append("files",f));
   await api("/tickets/"+selected.id+"/messages/"+query,"POST",body);
   setReply("");setFiles([]);if(fileRef.current)fileRef.current.value="";
   await openTicket(selected.id);await loadList();
  }catch(e){setError(String(e))}finally{setBusy(false)}
 }
 async function update(body:Record<string,unknown>){
  if(!selected)return;setBusy(true);setError("");setNotice("");
  try{await api("/tickets/"+selected.id+"/"+query,"PATCH",{...body,expected_revision:selected.revision});await openTicket(selected.id);await loadList();setNotice("تغییرات ذخیره شد.")}
  catch(e){setError(String(e))}finally{setBusy(false)}
 }
 async function launchRemoteAccess(){
  if(!selected)return;
  if(!window.confirm('برای اتصال به رایانه «'+selected.creator_name+'»، درخواست در تاریخچه تیکت ثبت می‌شود و MeshCentral باید تأیید کاربر را نمایش دهد. ادامه می‌دهید؟'))return;
  const popup=window.open('about:blank','_blank');
  if(popup){popup.opener=null;popup.document.title='در حال آماده‌سازی دسترسی ریموت';popup.document.body.textContent='در حال اتصال به رایانه کاربر…';}
  setRemoteBusy(true);setError('');setRemoteUrl('');
  try{const result=await api('/tickets/'+selected.id+'/remote-access/'+query,'POST');if(popup)popup.location.href=result.url;else setRemoteUrl(result.url);await openTicket(selected.id)}
  catch(e){popup?.close();setError(String(e))}finally{setRemoteBusy(false)}
 }
 async function archive(){
  if(!selected||!window.confirm("این تیکت بایگانی شود؟ تاریخچه و فایل‌ها حفظ می‌شوند."))return;
  setBusy(true);setError("");
  try{await api("/tickets/"+selected.id+"/"+query,"DELETE");setSelected(null);setMessages([]);setHistory([]);await loadList();setNotice("تیکت بایگانی شد.")}
  catch(e){setError(String(e))}finally{setBusy(false)}
 }
 const closed=selected&&["done","closed"].includes(selected.status);
 return <div className="ticket-desk">
  <section className="panel"><header className="section-heading"><div><h2>کارتابل تیکت‌ها</h2><p className="muted">{can("view_all")?"دسترسی به تیکت‌های شرکت":"فقط تیکت‌های ثبت‌شده توسط شما یا ارجاع‌شده به شما"}</p></div>{can("create")&&<button className="primary" onClick={()=>setCompose(v=>!v)}>{compose?"بستن فرم":"ارسال تیکت جدید"}</button>}</header>
   <div className="ticket-tabs">{[["related",can("view_all")?"همه تیکت‌ها":"موارد مرتبط"],["mine","تیکت‌های من"],["inbox","ارجاع‌شده به من"]].map(([value,label])=><button key={value} aria-pressed={tab===value} onClick={()=>setTab(value)}>{label}</button>)}</div>
   <form className="ticket-filters" onSubmit={e=>{e.preventDefault();loadList().catch(e=>setError(String(e)))}}>
    <input className="field" aria-label="جست‌وجوی تیکت" placeholder="عنوان یا شرح…" value={search} onChange={e=>setSearch(e.target.value)}/>
    <select className="field" aria-label="فیلتر وضعیت" value={filter} onChange={e=>setFilter(e.target.value)}><option value="">همه وضعیت‌ها</option>{Object.entries(STATUS).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>
    <select className="field" aria-label="فیلتر دسته" value={categoryFilter} onChange={e=>setCategoryFilter(e.target.value)}><option value="">همه دسته‌ها</option>{options.categories.map(c=><option key={c.id} value={c.id}>{c.name}{c.branch?" · "+c.branch_name:""}</option>)}</select>
    <select className="field" aria-label="فیلتر اولویت" value={priorityFilter} onChange={e=>setPriorityFilter(e.target.value)}><option value="">همه اولویت‌ها</option>{Object.entries(PRIORITY).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select>
    <button type="submit">به‌روزرسانی</button>
   </form>
   <div className="table-scroll"><table><thead><tr><th>عنوان / دسته</th><th>وضعیت</th><th>اولویت</th><th>مسئول</th><th>آخرین تغییر</th><th>مشاهده</th></tr></thead><tbody>{rows.map(t=><tr key={t.id}><td><strong>{t.title}</strong><br/><small>{t.category_name||"بدون دسته"}</small></td><td><span className={"status-badge status-"+t.status}>{STATUS[t.status]}</span></td><td><span className={"priority-badge priority-"+t.priority}>{PRIORITY[t.priority]}</span></td><td>{t.assignee_name}</td><td><small>{time(t.updated_at)}</small></td><td><button onClick={()=>openTicket(t.id)}>بازکردن</button></td></tr>)}</tbody></table></div>
   {!rows.length&&!loading&&<p className="muted">تیکتی با این شرایط وجود ندارد.</p>}{loading&&<p role="status">بارگذاری…</p>}
   {next&&<button onClick={async()=>{try{const u=new URL(next,window.location.origin),d=await api(u.pathname.replace(/^\/api/,"")+u.search);setRows(d.results);setNext(d.next)}catch(e){setError(String(e))}}}>صفحه بعد</button>}
  </section>
  {error&&<p className="error" role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
  {compose&&<section className="panel"><h3>ارسال تیکت</h3><form onSubmit={createTicket}><div className="form-grid">
   <label>عنوان<input className="field" required maxLength={240} value={form.title} onChange={e=>setForm({...form,title:e.target.value})}/></label>
   <label>دسته<select className="field" required={options.categories.length>0} value={form.category} onChange={e=>{const c=options.categories.find(c=>c.id===e.target.value);setForm({...form,category:e.target.value,branch:c?.branch||form.branch,assignee:""})}}><option value="">انتخاب دسته</option>{options.categories.map(c=><option key={c.id} value={c.id}>{c.name}{c.branch?" · "+c.branch_name:""}</option>)}</select><small className="muted">مسئول پیش‌فرض: {options.categories.find(c=>c.id===form.category)?.assignee_name||"تعیین نشده"}</small></label>
   <label>شعبه<select className="field" value={form.branch} required={!options.company_create} onChange={e=>setForm({...form,branch:e.target.value,category:"",assignee:""})}><option value="">{options.company_create?"بدون شعبه":"انتخاب شعبه مجاز"}</option>{options.branches.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
   <label>اولویت<select className="field" value={form.priority} onChange={e=>setForm({...form,priority:e.target.value})}>{Object.entries(PRIORITY).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
   {can("assign")&&<label>مسئول دستی<select className="field" value={form.assignee} onChange={e=>setForm({...form,assignee:e.target.value})}><option value="">طبق دسته‌بندی</option>{options.staff.filter(s=>s.branch_ids===null||Boolean(form.branch&&s.branch_ids.includes(form.branch))).map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>}
  </div><label>شرح مشکل<textarea className="field" required rows={4} value={form.description} onChange={e=>setForm({...form,description:e.target.value})}/></label><button className="primary" disabled={busy}>ثبت و ارسال</button><p className="muted small">پس از ثبت، فایل‌ها را در بخش گفت‌وگوی تیکت اضافه کنید.</p></form></section>}
  {selected&&<section className="panel ticket-detail"><header className="section-heading"><div><small className="muted">تیکت {selected.id.slice(0,8)}</small><h2>{selected.title}</h2><p>{selected.category_name||"بدون دسته"} · ثبت‌کننده: {selected.creator_name} · مسئول: {selected.assignee_name}</p></div><button onClick={()=>{detailSeq.current++;setSelected(null);setMessages([]);setHistory([])}}>بستن نمایش</button></header><p className="ticket-description">{selected.description}</p>
   <div className="ticket-controls">
    {selected.capabilities.edit&&<label>وضعیت رسیدگی<select className="field" value={change.status??selected.status} onChange={e=>setChange({...change,status:e.target.value})}><option value={selected.status}>{STATUS[selected.status]}</option>{["open","in_progress"].filter(s=>s!==selected.status).map(s=><option key={s} value={s}>{STATUS[s]}</option>)}</select></label>}
    {selected.capabilities.priority&&<label>اولویت<select className="field" value={change.priority??selected.priority} onChange={e=>setChange({...change,priority:e.target.value})}>{Object.entries(PRIORITY).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>}
    {selected.capabilities.assign&&<><label>دسته<select className="field" value={change.category??selected.category??""} onChange={e=>setChange({...change,category:e.target.value})}><option value="">بدون دسته</option>{options.categories.filter(c=>!c.branch||c.branch===selected.branch).map(c=><option key={c.id} value={c.id}>{c.name}{c.branch?" · "+c.branch_name:""}</option>)}</select></label><label>ارجاع به<select className="field" value={change.assignee??selected.assignee??""} onChange={e=>setChange({...change,assignee:e.target.value})}><option value="">بدون مسئول</option>{options.staff.filter(s=>s.branch_ids===null||Boolean(selected.branch&&s.branch_ids.includes(selected.branch))).map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label></>}
    {Object.keys(change).length>0&&<button className="primary" disabled={busy} onClick={()=>update(Object.fromEntries(Object.entries(change).map(([k,v])=>[k,["category","assignee"].includes(k)?v||null:v])))}>ذخیره تغییرات</button>}
    {selected.capabilities.close&&<button disabled={busy} onClick={()=>update({status:closed?"open":"closed"})}>{closed?"بازگشایی تیکت":"بستن تیکت"}</button>}
    {selected.capabilities.remote&&<button disabled={remoteBusy||busy||closed||!selected.capabilities.remote_available} title={!selected.capabilities.remote_available?"آدرس MeshCentral، دستگاه کاربر یا سیاست تأیید کاربر تنظیم نشده است":undefined} onClick={launchRemoteAccess}>{remoteBusy?"در حال اتصال…":"Remote Access"}</button>}
    {selected.capabilities.delete&&<button className="danger" disabled={busy} onClick={archive}>بایگانی تیکت</button>}
   </div>
   {selected.capabilities.remote&&!selected.capabilities.remote_available&&<p className="muted small">دسترسی ریموت پس از اتصال MeshCentral، ثبت شناسه دستگاه کاربر و فعال‌سازی درخواست تأیید کاربر در دسترس می‌شود.</p>}
   {remoteUrl&&<p role="status">پنجره باز نشد. <a href={remoteUrl} target="_blank" rel="noopener noreferrer">بازکردن دسترسی ریموت</a></p>}
   <div className="ticket-conversation"><div className="section-heading"><h3>گفت‌وگو و پیوست‌ها</h3><small className="muted">به‌روزرسانی خودکار هر ۵ ثانیه</small></div><div className="messages" aria-live="polite" aria-relevant="additions">{messages.map(m=><article key={m.id} className={"message "+(m.author===userId?"message-own":"")}><header><strong>{m.author_name}</strong><time>{time(m.created_at)}</time></header>{m.body&&<p>{m.body}</p>}{m.attachments.map(a=><a className="attachment-link" key={a.id} href={a.download_url}>📎 {a.original_name} <small>({Math.ceil(a.size/1024).toLocaleString("fa-IR")} کیلوبایت)</small></a>)}</article>)}{!messages.length&&<p className="muted">هنوز پیامی ثبت نشده است.</p>}</div>
    {selected.capabilities.reply&&!closed?<form onSubmit={send}><label>پیام<textarea className="field" rows={3} maxLength={10000} value={reply} onChange={e=>setReply(e.target.value)}/></label><label className="upload-label">پیوست<input ref={fileRef} type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.txt,.docx,.xlsx" onChange={e=>{const picked=Array.from(e.target.files||[]);if(picked.length>5||picked.some(f=>f.size>10*1024*1024)){setError("حداکثر ۵ فایل، هر فایل تا ۱۰ مگابایت");e.target.value="";setFiles([])}else{setFiles(picked);setError("")}}}/></label>{files.map((f,i)=><small className="file-chip" key={i}>{f.name}</small>)}<p className="muted small">PDF، تصویر، TXT، DOCX و XLSX · حداکثر ۵ فایل، هر فایل ۱۰ مگابایت</p><button className="primary" disabled={busy||(!reply.trim()&&!files.length)}>ارسال پیام و فایل</button></form>:<p className="muted">{closed?"تیکت بسته است؛ برای ادامه گفت‌وگو بازگشایی کنید.":"مجوز ارسال پیام ندارید."}</p>}
   </div>
   <details className="ticket-history"><summary>تاریخچه تیکت</summary>{history.map(h=><div key={h.id}><strong>{h.actor_name}</strong> · {({create:"ثبت",update:"تغییر",reply:"ارسال پیام",archive:"بایگانی",remote_access:"درخواست دسترسی ریموت"} as Record<string,string>)[h.action]||h.action} · <small>{time(h.created_at)}</small>{Object.entries(h.changes).map(([k,v])=><p key={k}>{FIELD[k]||k}: {typeof v==="object"&&v!==null?((STATUS[v.from]||PRIORITY[v.from]||v.from||"—")+" ← "+(STATUS[v.to]||PRIORITY[v.to]||v.to||"—")):String(v)}</p>)}</div>)}</details>
  </section>}
 </div>;
}
