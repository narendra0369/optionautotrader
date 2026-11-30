import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

const app=readFileSync(new URL('./app.mjs',import.meta.url),'utf8');
const markup=readFileSync(new URL('./index.html',import.meta.url),'utf8');
const recovery=app.slice(app.indexOf("const recoveryGate=byId("),app.indexOf("byId('signOut').addEventListener"));
const callback=app.slice(app.indexOf('const recoveryHash='),app.indexOf('const client=recoveryLink'));
const origin='https://optionx-v7-frontend-test-staging.onrender.com';
function setup(hash='',{mfa=false}={}){
 const elements=new Map(),calls=[],shell={};
 const byId=id=>{
  if(!elements.has(id)){
   assert.ok(markup.includes('id="'+id+'"'),id);
   elements.set(id,{value:'',focus(){},reset(){},addEventListener(event,handler){this[event]=handler;}});
  }
  return elements.get(id);
 };
 const auth={
  async resetPasswordForEmail(email,{redirectTo}){calls.push(['email',email,redirectTo]);return {error:null};},
  async setSession({access_token,refresh_token}){calls.push(['session',access_token,refresh_token]);return {data:{session:{}}};},
  mfa:{
   async getAuthenticatorAssuranceLevel(){return {data:{currentLevel:'aal1',nextLevel:mfa?'aal2':'aal1'}};},
   async listFactors(){return {data:{totp:[{id:'factor',status:'verified'}]}};},
   async challengeAndVerify({factorId,code}){calls.push(['mfa',factorId,code]);return {error:code==='123456'?null:{}};}
  },
  async updateUser({password}){calls.push(['update',password]);return {error:null};},
  async signOut({scope}){calls.push(['signout',scope]);}
 };
 const location={hash,origin,pathname:'/',search:'',reload(){calls.push(['reload']);}};
 const context={
  byId,location,URLSearchParams,gate:byId('authGate'),client:{auth},sessionUser:null,mode(){},
  history:{replaceState(_state,_title,path){calls.push(['replace URL',path]);}},
  document:{querySelector(){return shell;}},
  setText(id,text){byId(id).textContent=text;},
  window:{supabase:{createClient(_url,_key,{auth:options}){
   assert.equal(options.persistSession,false);
   assert.equal(options.detectSessionInUrl,false);
   return {auth};
  }}},
  SUPABASE_URL:'https://example.invalid',SUPABASE_PUBLISHABLE:'test'
 };
 const ready=runInNewContext(callback+recovery+'\nif(recoveryLink)startRecovery();',context);
 return {ready,byId,calls,shell,submit:()=>byId('recoveryForm').submit({preventDefault(){}})};
}

const request=setup();
request.byId('email').value=' tester@example.invalid ';
request.byId('forgotPassword').click();
await request.submit();
assert.deepEqual(request.calls,[['email','tester@example.invalid',origin+'/']]);
assert.match(request.byId('recoveryStatus').textContent,/If an account exists/);
assert.equal(request.shell.inert,true);
await request.byId('recoveryBack').click();
assert.equal(request.byId('authGate').hidden,false);

const expired=setup('#error_code=otp_expired');
await expired.ready;
assert.deepEqual(expired.calls,[['replace URL','/']]);
assert.equal(expired.byId('recoverySubmit').disabled,true);
await expired.byId('recoveryBack').click();
assert.deepEqual(expired.calls.slice(1),[['replace URL','/#signin'],['reload']]);

for(const mfa of [false,true]){
 const reset=setup('#type=recovery&access_token=access&refresh_token=refresh',{mfa});
 await reset.ready;
 assert.deepEqual(reset.calls,[['replace URL','/'],['session','access','refresh']]);
 assert.equal(reset.byId('recoverySubmit').disabled,false);
 reset.byId('newPassword').value='new test password';
 reset.byId('confirmPassword').value='different';
 await reset.submit();
 assert.match(reset.byId('recoveryStatus').textContent,/do not match/);
 assert.equal(reset.calls.length,2);
 reset.byId('confirmPassword').value='new test password';
 if(mfa){
  reset.byId('recoveryMfa').value='000000';
  await reset.submit();
  assert.deepEqual(reset.calls.at(-1),['mfa','factor','000000']);
  assert.match(reset.byId('recoveryStatus').textContent,/verification failed/);
  reset.byId('recoveryMfa').value='123456';
 }
 await reset.submit();
 assert.deepEqual(reset.calls.slice(2),[
  ...(mfa?[['mfa','factor','000000'],['mfa','factor','123456']]:[]),
  ['update','new test password'],['signout','local'],['replace URL','/#password-updated'],['reload']
 ]);
}
console.log('PASS: password reset request, expired link, password match, MFA, isolated session and fixed redirect');
