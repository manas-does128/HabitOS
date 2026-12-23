export const week=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
export const stages={todo:'To do',started:'Started',in_progress:'In progress',done:'Done'};
const pad=n=>String(n).padStart(2,'0');
export const dateKey=d=>[d.getFullYear(),pad(d.getMonth()+1),pad(d.getDate())].join('-');
export function day(value=new Date()){
  const d=new Date(value);
  if(d.getHours()<2)d.setDate(d.getDate()-1);
  return dateKey(d);
}
export const atNoon=k=>new Date(k+'T12:00:00');
export function shift(k,n){const d=atNoon(k);d.setDate(d.getDate()+n);return dateKey(d)}
export const scheduled=(h,k)=>!h.days_of_week?.length||h.days_of_week.includes(week[atNoon(k).getDay()]);
export const checked=(h,k)=>h.completions.some(x=>day(x)===k);
export function streak(habits,end=day()){
  const earned=new Set();
  for(const h of habits)for(const stamp of h.completions){const d=day(stamp);if(d<=end&&scheduled(h,d))earned.add(d)}
  function missed(prev,next){
    if(!prev)return false;
    return habits.some(h=>{
      const start=h.created_at?day(h.created_at):prev;
      let d=start>prev?start:shift(prev,1);
      for(let i=0;i<7&&d<next;i++,d=shift(d,1))if(scheduled(h,d))return true;
      return false;
    });
  }
  let prev,run=0,best=0;
  for(const d of [...earned].sort()){
    run=missed(prev,d)?1:run+1;
    prev=d;best=Math.max(best,run);
  }
  return {now:missed(prev,end)?0:run,best};
}
export function activity(habits,tasks,k){
  let done=0,left=0;
  for(const h of habits){
    if(checked(h,k))done++;
    else if((!h.created_at||day(h.created_at)<=k)&&(h.active||h.archived_at&&day(h.archived_at)>k)&&scheduled(h,k))left++;
  }
  const finished=tasks.filter(t=>[...(t.previous_completions||[]),t.status==='done'&&(t.completed_at||t.updated_at)].some(v=>v&&day(v)===k)).length;
  return {done,left,finished};
}
export function setChecked(h,k,target,iso=new Date().toISOString()){
  if(day(iso)!==k)throw new Error('The tracking day changed. Check today’s list again.');
  if(checked(h,k)===target)return h;
  return {...h,completions:target?[...h.completions,iso]:h.completions.filter(s=>day(s)!==k)};
}
export function edited(old,changes,iso=new Date().toISOString()){
  let d={...old,...changes,updated_at:iso};
  if(d.status==='done'&&old.status!=='done')d.completed_at=iso;
  if(old.status==='done'&&d.status!=='done'){
    const previous=old.completed_at||old.updated_at;
    if(previous)d.previous_completions=[...(old.previous_completions||[]),previous];
    d.completed_at=null;
  }
  return d;
}
export function safeLink(input){
  const v=String(input||'').trim();
  if(!v||v.length>2048||/[\s\\]/.test(v)||v.startsWith('//'))return '';
  try{
    const url=new URL(/^[a-z][a-z0-9+.-]*:/i.test(v)?v:'https://'+v);
    if(!['https:','http:'].includes(url.protocol)||url.username||url.password||!url.hostname)return '';
    return url.href;
  }catch{return ''}
}
