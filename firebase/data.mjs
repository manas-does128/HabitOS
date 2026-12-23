import {initializeApp} from 'firebase/app';
import {getAuth,connectAuthEmulator} from 'firebase/auth';
import {getFirestore,doc,collection,runTransaction,getDocFromServer,updateDoc,onSnapshot,connectFirestoreEmulator,Bytes} from 'firebase/firestore';
import config from './webconfig.json';
const app=initializeApp(TEST_MODE?{apiKey:'demo-habitos',projectId:'demo-habitos',authDomain:'demo-habitos.firebaseapp.com'}:config);
export const auth=getAuth(app);
const db=getFirestore(app);
if(TEST_MODE){
  connectAuthEmulator(auth,'http://127.0.0.1:9519',{disableWarnings:true});
  connectFirestoreEmulator(db,'127.0.0.1',9520);
}
export async function workspace(user){
  if(!user.emailVerified)throw new Error('Please verify your email first.');
  const release=(await getDocFromServer(doc(db,'release/current'))).data();
  if(!release?.active)throw new Error('Your planner is still being prepared. Please check back soon.');
  const me=doc(db,'versions',release.active,'members',user.uid);
  await runTransaction(db,async tx=>{
    const member=await tx.get(me);
    if(!member.exists()){
      if(!release.signup)throw new Error('This account has no imported planner. New accounts will open shortly.');
      tx.set(me,{name:(user.displayName||user.email.split('@')[0]||'HabitOS user').slice(0,80),bio:'',theme:matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light',habits:[],tasks:[],plus:false});
    }
  });
  const items=collection(me,'items');
  function subscribe(change,fail){
    let profile,rows;
    const fresh=()=>{if(profile&&rows)change(profile,rows)};
    const stopMember=onSnapshot(me,snap=>{profile=snap.data();fresh()},fail);
    const stopRows=onSnapshot(items,snap=>{
      rows=snap.docs.map(row=>({...row.data().data,id:row.id,kind:row.data().kind})).sort((a,b)=>(b.created_at||'').localeCompare(a.created_at||''));
      fresh();
    },fail);
    return ()=>{stopMember();stopRows()};
  }
  async function save(kind,id,modify,newFiles=[]){
    const key=kind+'s';
    const item=id?doc(items,id):doc(items);
    const pieces=[];
    const added=await Promise.all(newFiles.map(async file=>{
      const fid=crypto.randomUUID(),bytes=new Uint8Array(await file.arrayBuffer());
      const parts=Math.max(1,Math.ceil(bytes.length/524288));
      for(let i=0;i<parts;i++)pieces.push([doc(me,'pieces',fid+'_'+i),Bytes.fromUint8Array(bytes.slice(524288*i,524288*(i+1)))]);
      return {id:fid,name:file.name,size:file.size,parts};
    }));
    await runTransaction(db,async tx=>{
      const p=(await tx.get(me)).data(),prev=(await tx.get(item)).data();
      if(!p||(id&&!prev)||(!id&&prev)||(prev&&prev.kind!==kind))throw new Error('This item has changed. Check your list again.');
      const data=modify(prev?.data||{created_at:new Date().toISOString()});
      const attachments=data?.attachments||[];
      if(data&&added.length){
        if(attachments.length+added.length>5||[...attachments,...added].reduce((n,f)=>n+f.size,0)>8*1024*1024)throw new Error('Use up to five files and 8 MB in total.');
        data.attachments=[...attachments,...added];
      }
      const open=!!data&&(kind==='habit'?data.active:data.status!=='done');
      const ids=p[key].filter(x=>x!==item.id);
      if(open){
        if(!p.plus&&!prev?.open&&ids.length>=2)throw new Error(kind==='habit'?'Your free plan has two active habits. Archive one first.':'Your free plan has two open tasks. Finish one first.');
        ids.push(item.id);
      }
      if(Boolean(prev?.open)!==open)tx.update(me,{[key]:ids});
      for(const file of prev?.data.attachments||[]){
        if(!attachments.some(f=>f.id===file.id))for(let i=0;i<file.parts;i++)tx.delete(doc(me,'pieces',file.id+'_'+i));
      }
      for(const [part,bytes] of pieces)tx.set(part,{bytes});
      if(data)tx.set(item,{kind,open,data});else tx.delete(item);
    });
  }
  async function download(file){
    const data=[];
    if(!Number.isInteger(file.parts)||file.parts<1||file.parts>10)throw new Error('This file needs review.');
    for(let i=0;i<file.parts;i++){
      const piece=await getDocFromServer(doc(me,'pieces',file.id+'_'+i));
      data.push(piece.data().bytes.toUint8Array());
    }
    const blob=new Blob(data,{type:'application/octet-stream'});
    if(blob.size!==file.size)throw new Error('File size mismatch. Please try again.');
    return blob;
  }
  return {save,subscribe,download,profile:updates=>updateDoc(me,updates)};
}
