"use client";
import {useState,useEffect,FormEvent} from 'react';
import {Plus,Trash2} from 'lucide-react';
type Row=Record<string,any>;
type Props={company:string;api:(path:string,method?:string,body?:Row)=>Promise<any>;permissions:string[];userId:string;refs:Record<string,Row[]>};

export default function TaskManager({company,api,permissions,userId,refs}:Props){
 const [tab,setTab]=useState<'create'|'for-me'|'created-by-me'>('create');
 const [form,setForm]=useState<Row>({title:'',description:'',branch:'',assignee:'',deadline_type:'one_time',due_date:'',start_date:'',end_date:'',weekdays:[],interval_weeks:1});
 const [items,setItems]=useState<{title:string;description:string}[]>([]);
 const [tasks,setTasks]=useState<Row[]>([]);
 const [error,setError]=useState('');
 const [notice,setNotice]=useState('');
 const [busy,setBusy]=useState(false);
 const [calendarYear,setCalendarYear]=useState(0);
 const [calendarMonth,setCalendarMonth]=useState(0);
 const [selectedTask,setSelectedTask]=useState<Row|null>(null);

 useEffect(()=>{
  const now=new Date();
  setCalendarYear(now.getFullYear());
  setCalendarMonth(now.getMonth()+1);
 },[]);

 useEffect(()=>{
  if(tab!=='for-me'&&tab!=='created-by-me')return;
  loadTasks();
 },[tab,company,calendarYear,calendarMonth]);

 async function loadTasks(){
  if(!company)return;
  setError('');
  try{
   const endpoint=tab==='for-me'?'/tasks/for_me/':'/tasks/created_by_me/';
   const params=tab==='for-me'?`?company=${company}&year=${calendarYear}&month=${calendarMonth}`:`?company=${company}`;
   const data=await api(endpoint+params);
   const taskList=Array.isArray(data)?data:(data.results||[]);
   setTasks(taskList);
  }catch(e){
   setTasks([]);
   setError(String(e));
  }
 }

 async function createTask(e:FormEvent){
  e.preventDefault();
  setBusy(true);
  setError('');
  setNotice('');
  try{
   const body:Row={
    title:form.title,
    description:form.description,
    branch:form.branch||null,
    assignee:form.assignee||null,
    status:'open',
    priority:'normal',
    items_data:items,
   };
   if(form.deadline_type==='one_time'){
    if(form.due_date){
     const dt=new Date(form.due_date);
     body.due_at=dt.toISOString();
    }
   }else{
    const schedule={
     title:form.title,
     description:form.description,
     branch:form.branch||null,
     assignee:form.assignee||null,
     start_date:form.start_date,
     end_date:form.end_date,
     weekdays:form.weekdays,
     interval_weeks:form.interval_weeks,
    };
    const schedData=await api('/task-schedules/?company='+company,'POST',schedule);
    await api('/task-schedules/'+schedData.id+'/generate/?company='+company,'POST');
   }
   setNotice('وظیفه ثبت شد');
   setForm({title:'',description:'',branch:'',assignee:'',deadline_type:'one_time',due_date:'',start_date:'',end_date:'',weekdays:[],interval_weeks:1});
   setItems([]);
  }catch(e){setError(String(e))}finally{setBusy(false)}
 }

 function toggleWeekday(day:number){
  const wd=[...form.weekdays];
  const idx=wd.indexOf(day);
  if(idx>=0)wd.splice(idx,1);
  else wd.push(day);
  setForm({...form,weekdays:wd});
 }

 function jalaliToGregorian(jy:number,jm:number,jd:number):{year:number;month:number;day:number}{
  const g_d_m=[0,31,59,90,120,151,181,212,243,273,304,334];
  const jy2=jm>8?jy+1:jy;
  let days=365*jy+Math.floor((jy2+3)/4)-Math.floor((jy2+99)/100)+Math.floor((jy2+399)/400)-80+jd+g_d_m[jm-1];
  let gy=400*Math.floor(days/146097);
  days%=146097;
  let leap=true;
  if(days>=36525){days--;gy+=100*Math.floor(days/36524);days%=36524;if(days>=365)days++;else leap=false}
  gy+=4*Math.floor(days/1461);days%=1461;
  if(days>=366){leap=false;days--;gy+=Math.floor(days/365);days%=365}
  const sal_a=[0,31,leap?29:28,31,30,31,30,31,31,30,31,30,31];
  let gm=0;
  for(let i=0;i<13;i++){if(days<sal_a[i]){gm=i;break}days-=sal_a[i]}
  return {year:gy,month:gm,day:days+1};
 }

 function gregorianToJalali(gy:number,gm:number,gd:number):{year:number;month:number;day:number}{
  const g_d_m=[0,31,59,90,120,151,181,212,243,273,304,334];
  const gy2=gm>2?gy+1:gy;
  let days=365*gy+Math.floor((gy2+3)/4)-Math.floor((gy2+99)/100)+Math.floor((gy2+399)/400)-80+gd+g_d_m[gm-1];
  const jy=400*Math.floor(days/146097);days%=146097;
  let leap=true;
  if(days>=36525){days--;days%=36524;if(days>=365)days++;else leap=false}
  days%=1461;
  if(days>=366){leap=false;days--;days%=365}
  const jm=days<186?1+Math.floor(days/31):7+Math.floor((days-186)/30);
  const jd=1+(days<186?days%31:(days-186)%30);
  return {year:jy,month:jm,day:jd};
 }

 function renderCalendar(){
  const jToday=gregorianToJalali(new Date().getFullYear(),new Date().getMonth()+1,new Date().getDate());
  const monthNames=['','فروردین','اردیبهشت','خرداد','تیر','مرداد','شهریور','مهر','آبان','آذر','دی','بهمن','اسفند'];
  const firstDay=jalaliToGregorian(calendarYear,calendarMonth,1);
  const firstWeekday=new Date(firstDay.year,firstDay.month-1,firstDay.day).getDay();
  const daysInMonth=calendarMonth<=6?31:calendarMonth<12?30:((calendarYear%33===1||calendarYear%33===5||calendarYear%33===9||calendarYear%33===13||calendarYear%33===17||calendarYear%33===22||calendarYear%33===26||calendarYear%33===30)?30:29);
  const cells:any[]=[];
  for(let i=0;i<firstWeekday;i++)cells.push(<div key={'empty-'+i} className="calendar-cell empty"/>);
  for(let d=1;d<=daysInMonth;d++){
   const greg=jalaliToGregorian(calendarYear,calendarMonth,d);
   const dateStr=`${greg.year}-${String(greg.month).padStart(2,'0')}-${String(greg.day).padStart(2,'0')}`;
   const dayTasks=tasks.filter(t=>t.occurrence_date===dateStr||(t.due_at&&t.due_at.startsWith(dateStr)));
   const isToday=jToday.year===calendarYear&&jToday.month===calendarMonth&&jToday.day===d;
   cells.push(
    <div key={d} className={'calendar-cell'+(dayTasks.length?' has-tasks':'')+(isToday?' today':'')} title={`${calendarYear}/${calendarMonth}/${d}`} onClick={()=>{if(dayTasks.length)setSelectedTask(dayTasks[0])}}>
     <span className="day-number">{d}</span>
     {dayTasks.length>0&&<span className="task-badge">{dayTasks.length}</span>}
    </div>
   );
  }
  return <div className="calendar-grid">{cells}</div>;
 }

 const can=(action:string)=>permissions.includes(action);

 return <div>
  <div className="inline">
   <button aria-pressed={tab==='create'} onClick={()=>setTab('create')}>ثبت وظیفه</button>
   <button aria-pressed={tab==='for-me'} onClick={()=>setTab('for-me')}>وظایف برای من</button>
   <button aria-pressed={tab==='created-by-me'} onClick={()=>setTab('created-by-me')}>وظایفی که برای دیگران ثبت کردم</button>
  </div>
  {error&&<div role="alert" className="error">{error}</div>}
  {notice&&<p role="status">{notice}</p>}

  {tab==='create'&&can('create')&&<section className="panel">
   <h3>ثبت وظیفه جدید</h3>
   <form onSubmit={createTask} style={{maxWidth:'600px'}}>
    <div style={{display:'grid',gridTemplateColumns:'1fr 1fr',gap:'16px'}}>
     <label>عنوان<input className="field" required value={form.title} onChange={e=>setForm({...form,title:e.target.value})}/></label>
     <label>مسئول<select className="field" value={form.assignee} onChange={e=>setForm({...form,assignee:e.target.value})}><option value="">انتخاب</option>{(refs.users||[]).map(u=><option key={u.id} value={u.id}>{u.display_name||u.username}</option>)}</select></label>
    </div>
    <label>توضیحات<textarea className="field" value={form.description} onChange={e=>setForm({...form,description:e.target.value})} style={{minHeight:'80px'}}/></label>
    <label>شعبه<select className="field" value={form.branch} onChange={e=>setForm({...form,branch:e.target.value})}><option value="">کل شرکت</option>{(refs.branches||[]).map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
    
    <h4 style={{marginTop:'24px'}}>چک‌لیست اقدامات</h4>
    <div style={{display:'grid',gap:'12px'}}>
     {items.map((item,idx)=><div key={idx} style={{display:'grid',gridTemplateColumns:'1fr 1fr 40px',gap:'8px',alignItems:'end'}}>
      <input className="field" placeholder="عنوان" value={item.title} onChange={e=>{const arr=[...items];arr[idx].title=e.target.value;setItems(arr)}} style={{margin:'0'}}/>
      <input className="field" placeholder="توضیحات" value={item.description} onChange={e=>{const arr=[...items];arr[idx].description=e.target.value;setItems(arr)}} style={{margin:'0'}}/>
      <button type="button" onClick={()=>setItems(items.filter((_,i)=>i!==idx))} style={{padding:'10px'}}><Trash2 size={16}/></button>
     </div>)}
    </div>
    <button type="button" onClick={()=>setItems([...items,{title:'',description:''}])} style={{marginTop:'12px',marginBottom:'12px'}}><Plus size={16}/> افزودن آیتم چک‌لیست</button>

    <h4 style={{marginTop:'24px'}}>مهلت</h4>
    <div style={{display:'flex',gap:'24px',marginBottom:'16px'}}>
     <label><input type="radio" checked={form.deadline_type==='one_time'} onChange={()=>setForm({...form,deadline_type:'one_time'})}/>یک‌بار</label>
     <label><input type="radio" checked={form.deadline_type==='recurring'} onChange={()=>setForm({...form,deadline_type:'recurring'})}/>تکرارشونده</label>
    </div>
    
    {form.deadline_type==='one_time'?<label>تاریخ و زمان<input className="field" type="datetime-local" value={form.due_date} onChange={e=>setForm({...form,due_date:e.target.value})}/></label>:
    <>
     <div style={{display:'grid',gridTemplateColumns:'1fr 1fr',gap:'16px'}}>
      <label>از تاریخ<input className="field" type="date" required value={form.start_date} onChange={e=>setForm({...form,start_date:e.target.value})}/></label>
      <label>تا تاریخ<input className="field" type="date" required value={form.end_date} onChange={e=>setForm({...form,end_date:e.target.value})}/></label>
     </div>
     <label style={{marginTop:'16px'}}>روزهای هفته
      <div style={{display:'grid',gridTemplateColumns:'repeat(4,1fr)',gap:'8px',marginTop:'8px'}}>
       {['شنبه','یکشنبه','دوشنبه','سه‌شنبه','چهارشنبه','پنج‌شنبه','جمعه'].map((name,idx)=><label key={idx} style={{margin:'0'}}><input type="checkbox" checked={form.weekdays.includes((idx+6)%7)} onChange={()=>toggleWeekday((idx+6)%7)}/>{name}</label>)}
      </div>
     </label>
     <label style={{marginTop:'16px'}}>تکرار هر چند هفته<input className="field" type="number" min="1" value={form.interval_weeks} onChange={e=>setForm({...form,interval_weeks:parseInt(e.target.value)||1})}/></label>
    </>}
    
    <button className="primary" disabled={busy||!company}>ذخیره</button>
   </form>
  </section>}

  {tab==='for-me'&&<section className="panel">
   <h3>وظایف برای من</h3>
   {tasks.length===0?<p className="muted">وظایفی یافت نشد</p>:<>
    <div className="inline">
     <button onClick={()=>{const prevMonth=calendarMonth===1?12:calendarMonth-1;const prevYear=calendarMonth===1?calendarYear-1:calendarYear;setCalendarYear(prevYear);setCalendarMonth(prevMonth)}}>ماه قبل</button>
     <span>{calendarYear}/{calendarMonth}</span>
     <button onClick={()=>{const nextMonth=calendarMonth===12?1:calendarMonth+1;const nextYear=calendarMonth===12?calendarYear+1:calendarYear;setCalendarYear(nextYear);setCalendarMonth(nextMonth)}}>ماه بعد</button>
    </div>
    {renderCalendar()}
    {selectedTask&&<div className="panel">
     <h4>{selectedTask.title}</h4>
     <p>{selectedTask.description}</p>
     {selectedTask.items?.map((item:Row)=><div key={item.id}>
      <label><input type="checkbox" checked={item.status==='done'} onChange={async()=>{
       try{
        await api('/task-items/'+item.id+'/?task='+selectedTask.id,'PATCH',{status:item.status==='done'?'pending':'done'});
        await loadTasks();
       }catch(e){setError(String(e))}
      }}/>{item.title}</label>
      <p className="small">{item.description}</p>
     </div>)}
     <button onClick={()=>setSelectedTask(null)}>بستن</button>
    </div>}
   </>}
  </section>}

  {tab==='created-by-me'&&<section className="panel">
   <h3>وظایفی که برای دیگران ثبت کردم</h3>
   {tasks.length===0?<p className="muted">وظایفی یافت نشد</p>:<table><thead><tr><th>عنوان</th><th>مسئول</th><th>وضعیت</th><th>عملیات</th></tr></thead><tbody>
    {tasks.map(t=><tr key={t.id}>
     <td>{t.title}</td>
     <td>{t.assignee_name}</td>
     <td>{{open:'باز',in_progress:'در حال انجام',done:'انجام شده',closed:'بسته'}[t.status as 'open'|'in_progress'|'done'|'closed']||t.status}</td>
     <td>
      {can('edit')&&<button onClick={()=>{}}>ویرایش</button>}
      {can('delete')&&<button onClick={async()=>{
       if(confirm('وظیفه «'+t.title+'» حذف شود؟')){
        try{await api('/tasks/'+t.id+'/?company='+company,'DELETE');await loadTasks();setNotice('وظیفه حذف شد')}catch(e){setError(String(e))}
       }
      }}>حذف</button>}
     </td>
    </tr>)}
   </tbody></table>}
  </section>}
 </div>;
}
