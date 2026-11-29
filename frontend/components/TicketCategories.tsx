"use client";
import {FormEvent,useCallback,useEffect,useState} from "react";
type Api=(path:string,method?:string,body?:any)=>Promise<any>;
type Category={branch:string|null;branch_name:string;id:string;name:string;description:string;default_assignee:string|null;assignee_name:string;active:boolean};
const empty={branch:"",name:"",description:"",default_assignee:"",active:true};
export default function TicketCategories({company,api,permissions}:{company:string;api:Api;permissions:string[]}) {
 const [rows,setRows]=useState<Category[]>([]),[staff,setStaff]=useState<{id:string;name:string;branch_ids:string[]|null}[]>([]),[branches,setBranches]=useState<{id:string;name:string}[]>([]),[form,setForm]=useState(empty),[edit,setEdit]=useState("");
 const [busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
 const query="?company="+company;
 const can=(a:string)=>permissions.includes(a);
 const reload=useCallback(async()=>{
  const [list,options]=await Promise.all([api("/ticket-categories/"+query),api("/ticket-options/"+query)]);
  let all:Category[]=list.results;let next=list.next;
  while(next){const u=new URL(next,window.location.origin),page=await api(u.pathname.replace(/^\/api/,"")+u.search);all=all.concat(page.results);next=page.next}
  setRows(all);setStaff(options.staff);setBranches(options.branches);
 },[api,query]);
 useEffect(()=>{reload().catch(e=>setError(String(e)))},[reload]);
 async function save(e:FormEvent){
  e.preventDefault();setBusy(true);setError("");setNotice("");
  try{await api("/ticket-categories/"+(edit?edit+"/":"")+query,edit?"PATCH":"POST",{...form,branch:form.branch||null,default_assignee:form.default_assignee||null});setForm(empty);setEdit("");await reload();setNotice("دسته و مسیر ارجاع ذخیره شد.")}
  catch(e){setError(String(e))}finally{setBusy(false)}
 }
 return <section className="panel"><header className="section-heading"><div><h2>دسته‌بندی و مسیریابی تیکت‌ها</h2><p className="muted">هر تیکت جدید به مسئول پیش‌فرض دسته وارد می‌شود؛ تیکت‌های قبلی خودکار جابه‌جا نمی‌شوند.</p></div></header>
  {error&&<p role="alert" className="error">{error}</p>}{notice&&<p role="status">{notice}</p>}
  <div className="table-scroll"><table><thead><tr><th>دسته</th><th>مسئول پیش‌فرض</th><th>وضعیت</th><th>عملیات</th></tr></thead><tbody>{rows.map(c=><tr key={c.id}><td>{c.name}<br/><small>{c.branch_name||"کل شرکت"} · {c.description}</small></td><td>{c.assignee_name||"تعیین نشده"}</td><td>{c.active?"فعال":"غیرفعال"}</td><td>{can("edit")&&<button onClick={()=>{setEdit(c.id);setForm({branch:c.branch||"",name:c.name,description:c.description,default_assignee:c.default_assignee||"",active:c.active})}}>ویرایش</button>}{can("delete")&&c.active&&<button disabled={busy} onClick={async()=>{setBusy(true);try{await api("/ticket-categories/"+c.id+"/"+query,"DELETE");await reload()}catch(e){setError(String(e))}finally{setBusy(false)}}}>غیرفعال‌سازی</button>}</td></tr>)}</tbody></table></div>
  {can(edit?"edit":"create")&&<form className="category-form" onSubmit={save}><h3>{edit?"ویرایش دسته":"افزودن دسته"}</h3><div className="form-grid"><label>محدوده دسته<select className="field" value={form.branch} onChange={e=>setForm({...form,branch:e.target.value,default_assignee:""})}><option value="">کل شرکت</option>{branches.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label><label>نام دسته<input className="field" required maxLength={160} placeholder="مثلاً مشکلات ویندوزی" value={form.name} onChange={e=>setForm({...form,name:e.target.value})}/></label><label>مسئول پیش‌فرض<select className="field" value={form.default_assignee} onChange={e=>setForm({...form,default_assignee:e.target.value})}><option value="">بدون مسئول پیش‌فرض</option>{staff.filter(u=>u.branch_ids===null||(form.branch&&u.branch_ids.includes(form.branch))).map(u=><option key={u.id} value={u.id}>{u.name}</option>)}</select></label><label>توضیحات<textarea className="field" value={form.description} onChange={e=>setForm({...form,description:e.target.value})}/></label><label><input type="checkbox" checked={form.active} onChange={e=>setForm({...form,active:e.target.checked})}/> دسته فعال است</label></div><p className="muted small">مسئول باید عضو فعال شرکت و دارای مجوز «مشاهده تیکت» در محدوده همین دسته باشد؛ برای گفت‌وگو مجوز «گفت‌وگو و ارسال فایل» را نیز به نقش او بدهید.</p><button className="primary" disabled={busy}>ذخیره دسته</button>{edit&&<button type="button" onClick={()=>{setEdit("");setForm(empty)}}>لغو</button>}</form>}
 </section>;
}
