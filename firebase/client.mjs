import {auth,workspace} from './data.mjs';
import {day,dateKey,atNoon,shift,scheduled,checked,streak,activity,week,stages,edited,setChecked,safeLink} from './model.mjs';
import {onIdTokenChanged,signInWithPopup,GoogleAuthProvider,signInWithEmailAndPassword,createUserWithEmailAndPassword,sendEmailVerification,signOut,sendPasswordResetEmail,updateProfile} from 'firebase/auth';
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pretty=k=>atNoon(k).toLocaleDateString('en',{month:'short',day:'numeric'});
const fmt=k=>atNoon(k).toLocaleDateString('en',{weekday:'long',month:'long',day:'numeric'});
const iso=()=>new Date().toISOString();
const modules={today:'Today',habits:'Habits',tasks:'Tasks',analytics:'Analytics',profile:'Profile'};
const lessons={
 today:'Check off a habit when you finish it. All unfinished tasks stay here until you complete or delete them. Your day resets at 2 a.m. local time.',
 habits:'Add a habit, choose its weekdays and save a class or meeting link. Rest days never break your streak. Archive a habit to keep its history.',
 tasks:'Save a link, due date or attachment. Edit a task to move it between stages. Find completed work under Done and reopen it with the checkmark.',
 analytics:'Choose a date or select a bar to review that day. Rest days are left out of the unfinished habit count.',
 profile:'Edit your name, bio and theme, export a copy of your planner or request a password reset. Download task files from Tasks.'
};
let charts=[];
let api,profile,records=[],stop,generation=0,working=false,mode='login',today=day(),selected=today,weekEnd=today,taskFilter='all',timer;
const sky=document.querySelector('.day-sky'),splash=sky.parentElement;
function theme(v){document.documentElement.dataset.theme=v}
theme(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');
function message(s){$('notice').textContent=s;$('notice').hidden=false;clearTimeout(timer);timer=setTimeout(()=>$('notice').hidden=true,5200)}
function errorText(e){
 const authErrors={'auth/invalid-email':'Please enter a valid email.','auth/popup-blocked':'Allow pop-ups for this site to continue with Google.','auth/popup-closed-by-user':'You closed the sign-in window.','auth/email-already-in-use':'Try signing in or resetting your password.','auth/invalid-credential':'Check your email and password and try again.','auth/weak-password':'Choose a stronger password.','auth/too-many-requests':'Please wait a few minutes and try again.','auth/network-request-failed':'Check your internet connection.','permission-denied':'Your account could not access this planner. Please sign in again.'};
 return authErrors[e.code]||(!e.code && e.name==='Error'?e.message:'Could not complete that action. Please try again.');
}
function showAuth(text=''){
 $('authForm').hidden=false;$('loading').hidden=true;$('authMessage').textContent=text;
 $('resend').hidden=!auth.currentUser||auth.currentUser.emailVerified;
}
function form(m){
 mode=m; const reset=m==='reset',register=m==='register';
 $('authTitle').textContent=register?'Start your planner':reset?'Reset password':'Welcome back';
 $('authNote').textContent=register?'Start with two habits and two open tasks.':reset?'We’ll send a reset link to your sign-in email.':'Use your existing HabitOS email or Google account.';
 $('nameField').hidden=!register;$('username').required=register;
 $('pwField').hidden=reset;$('password').required=!reset;
 $('password').autocomplete=register?'new-password':'current-password';
 $('go').textContent=register?'Create account':reset?'Email reset link':'Sign in';
 $('switch').textContent=m==='login'?'Create account':'Back to sign in';
 $('reset').hidden=reset;$('google').hidden=reset;document.querySelector('.divider').hidden=reset;
 $('authMessage').textContent='';
}
$('switch').onclick=()=>form(mode==='login'?'register':'login');
$('reset').onclick=()=>form('reset');
async function authorize(fn){
 if(working)return; working=true;
 $('go').disabled=true;$('google').disabled=true;
 try{await fn()}catch(e){showAuth(errorText(e))}
 finally{working=false;$('go').disabled=false;$('google').disabled=false}
}
const send=async user=>{
 await sendEmailVerification(user,{url:location.origin+'/'});
 showAuth('Open the verification link in your inbox, then sign in again.');
};
$('resend').onclick=()=>authorize(()=>send(auth.currentUser));
$('google').onclick=()=>authorize(()=>signInWithPopup(auth,new GoogleAuthProvider()));
$('authForm').onsubmit=e=>{
 e.preventDefault();
 authorize(async()=>{
   const email=$('email').value.trim(),pw=$('password').value;
   if(mode==='reset'){
     await sendPasswordResetEmail(auth,email);
     form('login');showAuth('If the account exists, check your inbox for the reset link.');return;
   }
   if(mode==='register'){
     const name=$('username').value.trim();if(!name)throw Error('Enter your name.');
     const {user}=await createUserWithEmailAndPassword(auth,email,pw);
     await updateProfile(user,{displayName:name});
     form('login');$('password').value='';await send(user);return;
   }
   await signInWithEmailAndPassword(auth,email,pw);
   $('password').value='';
 });
};
function disconnect(){
 stop?.();stop=null;api=null;profile=null;records=[];
 $('editor').close();$('editForm').replaceChildren();$('view').replaceChildren();
 $('subtitle').textContent='';$('planner').hidden=true;$('tabs').hidden=true;$('gate').hidden=false;
 splash.prepend(sky);$('notice').hidden=true;
}
let activeUid;
onIdTokenChanged(auth,async user=>{
 // A verified sign-in can reuse the same UID as an unverified session.
 // Ordinary token refreshes must leave unsaved edits alone.
 if(user?.emailVerified && activeUid===user.uid && api)return;
 activeUid=user?.emailVerified?user.uid:null;
 const token=++generation;disconnect();
 if(!user||!user.emailVerified){showAuth(user?'Verify your email before signing in.':'');return}
 $('authForm').hidden=true;$('loading').hidden=false;
 function fail(e){
   if(token!==generation)return;
   disconnect();showAuth(errorText(e));
 }
 try{
   const active=await workspace(user);
   if(token!==generation)return;
   api=active;
   stop=api.subscribe((p,rows)=>{
     if(token!==generation)return;
     profile=p;records=rows;theme(profile.theme);
     $('gate').hidden=true;$('tabs').hidden=false;$('planner').hidden=false;
     $('scene').append(sky); render();
   },fail);
 }catch(e){fail(e)}
});
$('theme').onclick=async()=>{
 const v=document.documentElement.dataset.theme==='dark'?'light':'dark';
 theme(v);if(api)try{await api.profile({theme:v})}catch(e){message(errorText(e))}
};
const route=()=>Object.hasOwn(modules,location.hash.slice(1))?location.hash.slice(1):Object.hasOwn(modules,location.pathname.slice(1))?location.pathname.slice(1):'today';
function button(action,text,style='',id=''){return '<button type="button" class="'+style+'" data-action="'+action+'" data-id="'+esc(id)+'">'+text+'</button>'}
function tag(text){return '<span class="tag">'+esc(text)+'</span>'}
function section(title,action=''){return '<div class="sectionbar"><h2>'+esc(title)+'</h2>'+action+'</div>'}
function metrics(values){return '<div class="metrics">'+values.map(([n,t])=>'<div><b>'+esc(n)+'</b><small>'+esc(t)+'</small></div>').join('')+'</div>'}
function panel(body){return '<section class="panel">'+body+'</section>'}
function entry(r,details=false){
 const habit=r.kind==='habit', done=habit?checked(r,today):r.status==='done', name=habit?r.name:r.title,link=safeLink(habit?r.resource_url:r.website_url);
 const rest=habit&&!scheduled(r,today);
 const history=habit?streak([r],today):null;
 const status=habit?[rest?'Rest day':r.category,history.now+' day streak']:[stages[r.status],r.priority, r.due_date?'Due '+pretty(r.due_date.slice(0,10)):'',done&&r.completed_at?'Finished '+pretty(day(r.completed_at)):''];
 const schedule=habit&&details?(r.days_of_week.length&&r.days_of_week.length!==7?r.days_of_week.map(x=>x.slice(0,3)).join(' · '):'Daily'):'';
 const notes=details&&r.description?'<p>'+esc(r.description)+'</p>':'';
 const files=(r.attachments||[]).map(f=>button('download','↓ '+esc(f.name),'file',r.id+':'+f.id)).join('');
 const href=link?'<a target="_blank" rel="noopener noreferrer" href="'+esc(link)+'">Open link ↗</a>':'';
 const tick=rest?'<span class="tick" aria-hidden="true">–</span>':'<button class="tick" data-action="tick" data-id="'+esc(r.id)+'" aria-pressed="'+done+'" aria-label="'+esc((done?'Reopen ':'Complete ')+name)+'"><span>'+(done?'✓':'')+'</span></button>';
 return '<article class="entry '+(done?'completed':'')+'">'+tick+'<div class="details"><h3>'+esc(name)+'</h3><small>'+esc([...status,r.reminder_time].filter(Boolean).join(' · '))+'</small>'+(schedule?'<small>'+esc(schedule)+'</small>':'')+notes+href+files+'</div>'+button('edit','Edit','edit',r.id)+'</article>';
}
const list=(rows,empty,details=false)=>rows.length?rows.map(r=>entry(r,details)).join(''):'<p class="empty">'+esc(empty)+'</p>';
function graph(habits,tasks,focus){
 if(route()!=='today'&&(focus>weekEnd||focus<shift(weekEnd,-6)))weekEnd=focus>weekEnd?focus:shift(focus,6);
 const end=route()==='today'?today:weekEnd;
 const days=Array.from({length:7},(_,i)=>shift(end,i-6));
 const data=days.map(d=>activity(habits,tasks,d)),max=Math.max(1,...data.map(d=>d.done));
 return '<div class="bars">'+days.map((k,i)=>'<button data-action="select" data-id="'+k+'" aria-pressed="'+(k===focus)+'" aria-label="'+fmt(k)+', '+data[i].done+' habits done"><span>'+data[i].done+'</span><i style="height:'+Math.round(100*data[i].done/max)+'px"></i>'+week[atNoon(k).getDay()].slice(0,3)+'<br>'+atNoon(k).getDate()+'</button>').join('')+'</div>';
}
const quantity=(n,label)=>n+' '+label+(n===1?'':'s');
function render(){
 if(!profile)return;
 const page=route();
 const all=records.filter(r=>r.kind==='habit'),active=all.filter(r=>r.active),due=active.filter(r=>scheduled(r,today)),tasks=records.filter(r=>r.kind==='task');
 const open=tasks.filter(t=>t.status!=='done').sort((a,b)=>(a.due_date||'z').localeCompare(b.due_date||'z'));
 const run=streak(active,today),n=due.filter(h=>checked(h,today)).length;
 $('date').textContent=fmt(today);
 $('heading').textContent=modules[page];
 document.title=modules[page]+' · HabitOS';
 $('subtitle').textContent=({today:due.length?n+' of '+due.length+' habits complete · '+quantity(open.length,'open task'):'No habits scheduled · '+quantity(open.length,'open task'),habits:'Choose your days and keep your streak.',tasks:'All your open tasks, links and files.',analytics:'Your progress, one day at a time.',profile:profile.plus?'HabitOS Plus':'Free plan'})[page];
 $('tabs').innerHTML=Object.entries(modules).map(([k,t])=>'<a href="#'+k+'" '+(page===k?'aria-current="page"':'')+'>'+t+'</a>').join('');
 let content='';
 if(page==='today'){
   content=metrics([[run.now,'Day streak'],[n+' / '+due.length,'Habits today'],[open.length,'Open tasks']])+
   '<div class="cols">'+panel(section('Today’s habits',button('habit','+ Habit'))+list(due,'Nothing scheduled today.'))+
   panel(section('Open tasks',button('task','+ Task'))+list(open,'You’re all caught up.')+button('done','Completed tasks ('+(tasks.length-open.length)+')','link'))+'</div>'+
   '<div class="cols">'+panel(section('Weekly habits','<a href="#analytics">View analytics →</a>')+'<div class="chart-box"><canvas id="weeklyChart" aria-label="Weekly habit completions" role="img"></canvas></div>')+panel(section('Task progress')+'<div class="chart-box"><canvas id="taskChart" aria-label="Tasks by stage" role="img"></canvas></div>')+'</div>';
 }else if(page==='habits'){
   content=section('My habits',button('habit','+ Add habit','primary'))+'<div class="habit-grid">'+(active.length?active.map(h=>panel(entry(h,true)+'<div class="habit-week">'+Array.from({length:7},(_,i)=>{const k=shift(today,i-6);return '<span class="'+(checked(h,k)?'checked':scheduled(h,k)?'due':'rest')+'">'+week[atNoon(k).getDay()].slice(0,1)+'<b>'+(checked(h,k)?'✓':scheduled(h,k)?'·':'–')+'</b></span>'}).join('')+'</div>')).join(''):'<p>No habits yet.</p>')+'</div>';
   const archived=all.filter(h=>!h.active);
   if(archived.length)content+=panel('<details><summary>Archived ('+archived.length+')</summary>'+archived.map(h=>'<div class="row"><strong>'+esc(h.name)+'</strong>'+button('restore','Restore','',h.id)+'</div>').join('')+'</details>');
 }else if(page==='tasks'){
   content=section('My tasks',button('task','+ Add task','primary'))+
   '<div class="filters">'+Object.entries({all:'All',...stages}).map(([k,t])=>button('filter',t,k===taskFilter?'primary':'',k)).join('')+'</div><br>';
   const grouped=taskFilter==='all'?[...open,...tasks.filter(t=>t.status==='done')]:tasks.filter(t=>t.status===taskFilter);
   content+='<div class="task-board">'+Object.entries(stages).filter(([k])=>taskFilter==='all'||taskFilter===k).map(([k,title])=>'<section class="task-column" data-stage="'+k+'"><h3>'+title+' <span>'+tasks.filter(t=>t.status===k).length+'</span></h3><div class="task-drop">'+tasks.filter(t=>t.status===k).map(t=>'<div class="task-card" draggable="true" data-task="'+esc(t.id)+'">'+entry(t,true)+'<label class="move-label">Move to<select data-move="'+esc(t.id)+'" aria-label="Move '+esc(t.title)+'">'+Object.entries(stages).map(([v,label])=>'<option value="'+v+'" '+(v===k?'selected':'')+'>'+label+'</option>').join('')+'</select></label></div>').join('')+'</div></section>').join('')+'</div>';
 }else if(page==='analytics'){
   const a=activity(all,tasks,selected);
   const sum=(from,to)=>Array.from({length:7},(_,i)=>activity(all,tasks,shift(today,i-from))).reduce((s,e)=>s+e[to],0);
   content=section('Daily activity','<input aria-label="Activity date" type="date" id="pick" max="'+today+'" value="'+selected+'">')+
   panel('<h3>'+esc(fmt(selected))+'</h3>'+graph(all,tasks,selected)+metrics([[a.done,'Habits done'],[a.left,'Not done'],[a.finished,'Tasks done']])+
   '<div class="row">'+button('previous','← Earlier')+button('now','Today')+(selected<today?button('next','Later →'):'')+'</div>')+
   '<div class="cols">'+panel(section('Weekly trend')+'<div class="chart-box"><canvas id="weeklyChart" role="img" aria-label="Weekly trend"></canvas></div>')+panel(section('Monthly progress')+'<div class="chart-box"><canvas id="monthlyChart" role="img" aria-label="Monthly progress"></canvas></div>')+'</div>'+panel('<h2>Weekly review</h2><p>'+quantity(sum(6,'done'),'habit check-in')+' and '+quantity(sum(6,'finished'),'finished task')+' in the past seven days.</p><p>The previous week had '+quantity(sum(13,'done'),'check-in')+' and '+quantity(sum(13,'finished'),'finished task')+'.</p>');
 }else{
   content=metrics([[active.length,'Active habits'],[run.best,'Best streak'],[tasks.length-open.length,'Tasks done']])+
   panel(section(profile.name,button('profile','Edit profile'))+'<p>'+esc(auth.currentUser.email)+'</p><p>'+esc(profile.bio)+'</p>'+tag(profile.plus?'Plus · Unlimited habits and tasks':'Free · Two active habits and two open tasks')+
   '<div class="row">'+button('export','Export data')+button('password','Reset password')+button('logout','Sign out','danger')+'</div>')+
   panel('<h3>Planner settings</h3><p>Each day runs from 2 a.m. to 2 a.m. in your local time. Schedule times are saved. Background notifications and new upgrades are paused during the move.</p>');
 }
 charts.forEach(c=>c.destroy());charts=[];
 $('view').innerHTML=content;
 mountCharts(all,tasks);
 if($('pick'))$('pick').onchange=e=>{if(e.target.value&&e.target.value<=today){selected=e.target.value;render()}};
}
const dialog=$('editor');
function modal(title,body,submit,label='Save',left=''){
 dialog.close();
 $('editForm').innerHTML=section(title,button('cancel','Close','link'))+body+'<p role="status" id="formError"></p><div class="row">'+left+(submit?'<button type="submit" class="primary">'+label+'</button>':'')+'</div>';
 $('editForm').onsubmit=async e=>{
  e.preventDefault();if(!submit||working)return;
  working=true; const btn=e.submitter;if(btn)btn.disabled=true;
  try{await submit(new FormData(e.currentTarget));dialog.close();message('Saved')}
  catch(err){$('formError').textContent=errorText(err)}
  finally{working=false;if(btn)btn.disabled=false}
 };
 dialog.showModal();
}
const field=(label,key,value='',type='text',opts='')=>'<label>'+label+'<input type="'+type+'" name="'+key+'" value="'+esc(value)+'" '+opts+'></label>';
const area=(label,key,v)=>'<label>'+label+'<textarea rows="3" maxlength="10000" name="'+key+'">'+esc(v)+'</textarea></label>';
const pick=(label,key,val,opts)=>'<label>'+label+'<select name="'+key+'">'+Object.entries(opts).map(([k,t])=>'<option value="'+esc(k)+'" '+(k===val?'selected':'')+'>'+t+'</option>').join('')+'</select></label>';
function edit(kind,r={}){
 const h=kind==='habit',k=h?'name':'title',l=h?'resource_url':'website_url';
 const cats=['General','Learning','Class / Meeting','Reading','Fitness','Health','Coding'];
 const schedule='<fieldset><legend>Repeat on</legend><div class="week">'+[...week.slice(1),week[0]].map(x=>'<label><input type="checkbox" name="days" value="'+x+'" '+(!r.days_of_week?.length||r.days_of_week.includes(x)?'checked':'')+'>'+x.slice(0,3)+'</label>').join('')+'</div></fieldset>';
 const existing=(r.attachments||[]).map(f=>'<label class="row">Remove '+esc(f.name)+'<input type="checkbox" name="remove" value="'+esc(f.id)+'"></label>').join('');
 const fields=h?field('Category','category',r.category||'General','text','list="categories" maxlength="80"')+'<datalist id="categories">'+cats.map(c=>'<option>'+c+'</option>').join('')+'</datalist>'+schedule:
 '<div class="formpair">'+pick('Stage','status',r.status||'todo',stages)+pick('Priority','priority',r.priority||'medium',{low:'Low',medium:'Medium',high:'High',critical:'Critical'})+'</div>'+field('Due date','due_date',r.due_date?.slice(0,10),'date');
 const body=field(h?'Habit name':'Task title',k,r[k],'text','required maxlength="300"')+fields+
 field('Scheduled time','reminder_time',r.reminder_time,'time')+'<small>Shown in your planner. Background reminders are paused.</small>'+
 field(h?'Class or meeting link':'Website',l,r[l],'text','inputmode="url" maxlength="2048"')+area('Notes','description',r.description)+
 (h?'':existing+'<label>Attach files<input type="file" name="uploads" multiple></label><small>Up to 5 files, 5 MB each and 8 MB total.</small>');
 modal((r.id?'Edit ':'Add ')+kind,body,async form=>{
   const v=Object.fromEntries(form);const link=safeLink(v[l]);
   if(v[l].trim()&&!link)throw Error('Enter a valid web address.');
   if(!v[k].trim())throw Error('Enter a name.');
   const changes={[k]:v[k].trim(),description:v.description,[l]:link,reminder_time:v.reminder_time};
   if(h){
     const days=form.getAll('days');if(!days.length)throw Error('Choose at least one weekday.');
     Object.assign(changes,{category:v.category.trim()||'General',active:true,days_of_week:days});
   }else{
     if(v.reminder_time&&!v.due_date)throw Error('Choose a due date for this time.');
     Object.assign(changes,{status:v.status,priority:v.priority,due_date:v.due_date?v.due_date+'T00:00:00.000Z':null});
   }
   const files=form.getAll('uploads').filter(f=>f.name);
   if(files.some(f=>f.size>5242880)||files.length>5||files.reduce((sum,f)=>sum+f.size,0)>8388608)throw Error('Use up to 5 files, 5 MB each and 8 MB total.');
   await api.save(kind,r.id,old=>{
     if(r.id&&old.updated_at!==r.updated_at)throw Error('This item changed on another device. Reopen it to see the latest version.');
     if(h)return edited({...old,completions:old.completions||[]},changes);
     const attachments=(old.attachments||[]).filter(f=>!form.getAll('remove').includes(f.id));
     return edited({...old,attachments},changes);
   },files);
   taskFilter='all';
 },'Save',r.id?button('remove',h?'Archive':'Delete','danger',r.id):'');
}
function download(data,name){
 const link=document.createElement('a');link.href=URL.createObjectURL(data);link.download=name;link.click();
 setTimeout(()=>URL.revokeObjectURL(link.href),30000);
}
document.addEventListener('click',async e=>{
 const el=e.target.closest('button[data-action]');if(!el||!api||working)return;
 const {action,id=''}=el.dataset;
 const [item,file]=id.split(':');
 const r=records.find(x=>x.id===item);
 el.disabled=true;
 try{
  switch(action){
   case 'cancel': dialog.close();break;
   case 'help':modal(modules[route()],'<p>'+lessons[route()]+'</p>');break;
   case 'profile':modal('Edit profile',field('Name','name',profile.name,'text','required maxlength="80"')+area('Bio','bio',profile.bio),f=>{const name=f.get('name').trim();if(!name)throw Error('Enter your name.');return api.profile({name,bio:f.get('bio')})});break;
   case 'logout':await signOut(auth);form('login');break;
   case 'password':await sendPasswordResetEmail(auth,auth.currentUser.email);message('Check your email to reset your password.');break;
   case 'export':download(new Blob([JSON.stringify({name:profile.name,bio:profile.bio,records},null,2)],{type:'application/json'}),'HabitOS-'+today+'.json');break;
   case 'habit':case 'task':edit(action);break;
   case 'edit':edit(r.kind,r);break;
   case 'remove':{
     const h=r.kind==='habit';
     modal(h?'Archive habit?':'Delete task?', '<p>'+esc(h?'This keeps your previous check-ins.':'This removes the task and its attachments.')+'</p>',()=>api.save(r.kind,r.id,old=>{
      if(old.updated_at!==r.updated_at)throw Error('This item changed. Reopen it to check the latest version.');
      return h?edited(old,{active:false,archived_at:iso()}):null;
     }),h?'Archive habit':'Delete task',button('cancel','Cancel'));break;
   }
   case 'restore':await api.save('habit',r.id,old=>edited(old,{active:true,archived_at:null}));break;
   case 'download':{const f=r.attachments.find(a=>a.id===file);download(await api.download(f),f.name);break}
   case 'tick':{
     const target=el.getAttribute('aria-pressed')!=='true',k=today;
     await api.save(r.kind,r.id,old=>{
       if(r.kind==='task'){
         if(old.status!==r.status&&old.status!==(target?'done':'todo'))throw Error('Task changed on another device. Please try again.');
         return edited(old,{status:target?'done':'todo'});
       }
       if(!old.active||!scheduled(old,k))throw Error('This habit is no longer scheduled.');
       return setChecked(old,k,target);
     });break;
   }
   case 'done':taskFilter='done';location.hash='tasks';break;
   case 'filter':taskFilter=id;render();break;
   case 'select':selected=id;if(route()!=='analytics')location.hash='analytics';else render();break;
   case 'now':selected=today;render();break;
   case 'previous':case 'next':selected=shift(selected,action==='next'?1:-1);if(selected>today)selected=today;render();break;
  }
 }catch(err){message(errorText(err))}
 finally{el.disabled=false}
});
window.addEventListener('hashchange',()=>{dialog.close();if(route()!=='tasks')taskFilter='all';render();window.scrollTo(0,0)});
function refresh(){const d=day();if(d!==today){selected=weekEnd=today=d;render()}}
setInterval(refresh,30000);window.addEventListener('focus',refresh);
if(!TEST_MODE&&'serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});

function mountCharts(habits,tasks){
 if(!window.Chart)return;
 const css=getComputedStyle(document.documentElement),ink=css.getPropertyValue('--text-primary').trim(),green=css.getPropertyValue('--plot').trim();
 function plot(id,type,labels,datasets){
  const canvas=$(id);if(!canvas)return;
  charts.push(new Chart(canvas,{type,data:{labels,datasets},options:{responsive:true,maintainAspectRatio:false,animation:matchMedia('(prefers-reduced-motion: reduce)').matches?false:{duration:280},plugins:{legend:{labels:{color:ink}},tooltip:{enabled:true}},scales:type==='doughnut'?{}:{x:{ticks:{color:ink},grid:{display:false}},y:{beginAtZero:true,ticks:{precision:0,color:ink}}}}}));
 }
 const weekDays=Array.from({length:7},(_,i)=>shift(today,i-6));
 plot('weeklyChart','line',weekDays.map(pretty),[{label:'Habits done',data:weekDays.map(k=>activity(habits,tasks,k).done),borderColor:green,backgroundColor:green,tension:.28,pointRadius:4}]);
 const monthDays=Array.from({length:30},(_,i)=>shift(today,i-29));
 plot('monthlyChart','bar',monthDays.map(pretty),[{label:'Done',data:monthDays.map(k=>activity(habits,tasks,k).done),backgroundColor:green},{label:'Not done',data:monthDays.map(k=>activity(habits,tasks,k).left),backgroundColor:'#bb9476'}]);
 plot('taskChart','doughnut',Object.values(stages),[{data:Object.keys(stages).map(s=>tasks.filter(t=>t.status===s).length),backgroundColor:['#bac9c1','#d5b985','#7ba99d','#30644d'],borderWidth:0}]);
}
let dragging=null;
document.addEventListener('dragstart',e=>{const card=e.target.closest('[data-task]');if(!card)return;dragging=card.dataset.task;e.dataTransfer.setData('text/plain',dragging);e.dataTransfer.effectAllowed='move';card.classList.add('dragging')});
document.addEventListener('dragend',()=>{dragging=null;document.querySelectorAll('.dragging,.drop-target').forEach(e=>e.classList.remove('dragging','drop-target'))});
document.addEventListener('dragover',e=>{const col=e.target.closest('[data-stage]');if(!col||!dragging)return;e.preventDefault();e.dataTransfer.dropEffect='move';document.querySelectorAll('.drop-target').forEach(n=>n.classList.remove('drop-target'));col.classList.add('drop-target')});
async function moveTask(id,status){
 if(!api||!Object.hasOwn(stages,status))return;
 const original=records.find(t=>t.kind==='task'&&t.id===id);
 if(!original||original.status===status)return;
 try{await api.save('task',id,old=>{if(old.status!==original.status)throw Error('This task changed on another device. Try again.');return edited(old,{status})});message('Task moved')}
 catch(e){message(errorText(e));render()}
}
document.addEventListener('drop',e=>{const col=e.target.closest('[data-stage]');if(!col||!dragging)return;e.preventDefault();const id=dragging;dragging=null;moveTask(id,col.dataset.stage)});
document.addEventListener('change',e=>{if(e.target.matches('[data-move]'))moveTask(e.target.dataset.move,e.target.value)});
