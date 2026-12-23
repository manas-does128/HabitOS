const {initializeTestEnvironment,assertFails,assertSucceeds}=require('@firebase/rules-unit-testing');
const {doc,collection,getDoc,setDoc,updateDoc,getDocs,writeBatch,deleteDoc,Bytes,setLogLevel}=require("firebase/firestore");
const fs=require("fs");
(async()=>{
  setLogLevel('silent');
  const env=await initializeTestEnvironment({projectId:'demo-habitos',firestore:{rules:fs.readFileSync('firestore.rules','utf8')}});
  try {
    const member='versions/candidate/members/alice',profile={name:'Alice',bio:'',theme:'light',plus:false,habits:[],tasks:[]};
    const db=env.authenticatedContext("alice",{email_verified:true}).firestore(),a=doc(db,member);
    const other=env.authenticatedContext("bob",{email_verified:true}).firestore();
    const unverified=env.authenticatedContext("alice",{email_verified:false}).firestore();
    const guest=env.unauthenticatedContext().firestore();
    await assertFails(setDoc(a,profile));
    await env.withSecurityRulesDisabled(async c=>setDoc(doc(c.firestore(),'release/current'),{active:'candidate',signup:true}));
    await assertFails(setDoc(a,{...profile,plus:true}));
    await assertSucceeds(setDoc(a,profile));
    for(const x of [other,unverified,guest]) {
      await assertFails(getDoc(doc(x,member)));
      await assertFails(getDocs(collection(x,member+'/items')));
      await assertFails(setDoc(doc(x,member),profile));
      await assertFails(getDoc(doc(x,member+'/pieces/file_0')));
    }
    await assertFails(updateDoc(a,{plus:true}));
    await assertFails(setDoc(doc(db,'release/current'),{active:'other'}));
    await assertFails(getDoc(doc(db,'versions/candidate/private/test')));
    await assertFails(getDoc(doc(db,member.replace('candidate','old'))));
    await assertFails(getDocs(collection(db,'versions/candidate/members')));
    for(const kind of ['task','habit']) {
      const field=kind+'s';
      const change=(id,ids,open=true)=>{
        const b=writeBatch(db);
        b.update(a,{[field]:ids});
        b.set(doc(db,member+'/items/'+id),{kind,open,data:kind==='task'?{title:'Plan',status:open?'todo':'done'}:{name:'Walk',days_of_week:[],completions:[],active:open}});
        return b.commit();
      };
      const [one,two,three]=[1,2,3].map(n=>kind+n);
      await assertSucceeds(change(one,[one]));
      await assertSucceeds(change(two,[one,two]));
      await assertFails(change(three,[one,two,three]));
      await assertFails(change(three,[one,three]));
      await assertFails(updateDoc(a,{[field]:[]}));
      await assertSucceeds(change(one,[two],false));
      await assertSucceeds(change(three,[two,three]));
      await assertFails(change(one,[two,three,one]));
      await assertSucceeds(getDocs(collection(db,member+'/items')));
      await assertSucceeds(deleteDoc(doc(db,member+'/items/'+one)));
    }
    await assertSucceeds(setDoc(doc(db,member+'/pieces/file_0'),{bytes:Bytes.fromUint8Array(new Uint8Array([1,2,3]))}));
    await assertFails(getDoc(doc(other,member+'/pieces/file_0')));
    await assertFails(setDoc(doc(db,member+'/pieces/file_1'),{bytes:Bytes.fromUint8Array(new Uint8Array(524289))}));
    await env.withSecurityRulesDisabled(async c=>updateDoc(doc(c.firestore(),member),{plus:true}));
    await assertSucceeds(updateDoc(a,{tasks:['task2','task3','task4']}));
    console.log('PASS access controls, release lock, attachment isolation, free limits, atomic open/close, paid access');
  }finally{await env.cleanup()}
})().catch(e=>{console.error(e);process.exitCode=1});
