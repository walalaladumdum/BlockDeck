const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const {parseHTML}=require('./.qa-dom/node_modules/linkedom');
const {window}=parseHTML(fs.readFileSync('dist/index.html','utf8'));
const {document}=window;
class DOMFormData{constructor(form){this.values=Array.from(form.querySelectorAll('[name]')).filter(field=>!field.disabled).map(field=>[field.getAttribute('name'),field.value])}*[Symbol.iterator](){yield* this.values}get(key){return this.values.find(pair=>pair[0]===key)?.[1]}}
// DOM emulation only: no browser or network is used by this test.
Object.defineProperty(window.HTMLElement.prototype,'elements',{get(){const fields={};for(const field of this.querySelectorAll('[name]'))fields[field.getAttribute('name')]=field;return fields}});
Object.defineProperty(window.HTMLSelectElement.prototype,'value',{configurable:true,get(){return this.querySelector('option[selected]')?.value||this.querySelector('option')?.value||''},set(value){for(const option of this.querySelectorAll('option')){if(option.value===String(value))option.setAttribute('selected','');else option.removeAttribute('selected')}}});
window.HTMLElement.prototype.showModal=function(){this.open=true};window.HTMLElement.prototype.close=function(){this.open=false};
const location={hostname:'mini.example.ts.net',origin:'https://mini.example.ts.net',hash:'#overview'};
const settings={motd:'World',version:'1.20.1',loader:'FABRIC',memory:'6',gamemode:'survival',difficulty:'normal',max_players:'10',view_distance:'8'};
const profile={id:'abcdef123456',name:'Friends',port:25565,running:false,memory:'6',version:'1.20.1',loader:'FABRIC',folder:'/data/minecraft/friends',backup_next_reason:'disabled',pack_updates_enabled:false};
let selected={profile_id:profile.id,profile_name:profile.name,port:25565,running:false,settings,mods:[],capabilities:['profiles-v1','modpacks-v1','curseforge-v1','instances-v1']};let lastRequest=null,sampleNumber=0;let visitorHistory=[];
const context={document,window,location,history:{replaceState(_a,_b,hash){location.hash=hash}},console,Intl,Date,URL,URLSearchParams,AbortSignal,FormData:DOMFormData,confirm:()=>true,prompt:()=>null,navigator:{clipboard:{writeText:async()=>{}}},setInterval:()=>0,clearInterval:()=>{},setTimeout:()=>0,clearTimeout:()=>{},Image:class{},FileReader:class{},fetch:async (url,options)=>({ok:true,json:async()=>{
 if(String(url)==='/blockdeck-info.json')return {self_hosted:false};
 if(String(url).endsWith('/api/status'))return selected;
 if(String(url).endsWith('/api/metrics'))return {cpu_percent:4,memory_usage:'2 GiB',running:false,memory_bytes:2*1024**3,memory_limit_bytes:8*1024**3,sampled_at:++sampleNumber};
 if(String(url).endsWith('/api/profiles'))return {profiles:[{...profile,id:selected.profile_id,name:selected.profile_name}],ram_budget_gb:12};
 if(String(url).endsWith('/api/players'))return {profile_id:selected.profile_id,online:[],history:visitorHistory,notes:[]};
 if(String(url).endsWith('/api/manage/overview'))return {profile_id:selected.profile_id,status:{label:'Spielbereit',detail:'Minecraft antwortet',restarts:0},storage:{total:100*1024**3,free:75*1024**3,used:25*1024**3},addresses:{lan:['192.168.1.4'],tailscale:['100.80.1.2'],public:['8.8.8.8']},restart:{daily_at:'04:00',empty_only:true}};
 if(String(url).endsWith('/api/manage/worlds'))return {active:'world',worlds:[{name:'world',active:true},{name:'Other',active:false}]};
 if(String(url).includes('/api/manage/files?'))return {path:'',entries:[{name:'config.json',directory:false,editable:true,size:2},{name:'config',directory:true}],limited:false};
 if(String(url).includes('/api/manage/file?'))return {path:'config.json',text:'{}',revision:'test'};
 if(String(url).includes('/api/manage/export-check?'))return {size_bytes:5*1024**3,filename:'backup.tar.gz'};
 if(String(url).endsWith('/api/manage/instance-plan'))return {exists:true,folder:'friends',alternative:'friends-2',existing_profile:null,detected:{settings:{loader:'FABRIC',version:'1.20.1'}}};
 if(String(url).endsWith('/api/instances/create')||String(url).endsWith('/api/manage/instance-import')){lastRequest={url,body:JSON.parse(options.body)};return {message:'done'}};
 if(String(url).endsWith('/api/manage/players')){lastRequest={url,body:JSON.parse(options.body)};return {message:'Befehl gesendet'}};
 if(String(url).endsWith('/api/catalog/search'))return {hits:[{id:'Mod12345',name:'Test Mod',description:'test'}]};
 if(String(url).endsWith('/api/catalog/plan'))return {token:'test-plan',download_bytes:20,files:[{name:'Test Mod',version:'v1',channel:'release',present:false}],message:'Dependencies included'};
 throw Error('Unmocked URL '+url);
}})};
vm.createContext(context);
vm.runInContext(fs.readFileSync('dist/app.js','utf8'),context,{filename:'app.js'});
vm.runInContext(fs.readFileSync('dist/management.js','utf8'),context,{filename:'management.js'});
async function settle(){for(let i=0;i<20;i++)await Promise.resolve()}
(async()=>{
 await settle();assert.ok(document.querySelector('#worlds'));assert.ok(document.querySelector('#files'));assert.ok(document.querySelector('#endpoint-display'),'Existing render target must remain present');
 vm.runInContext("endpoint='https://mini.example.ts.net';token='test';",context);await vm.runInContext('refresh()',context);
 assert.equal(document.querySelector('#profile-create').closest('article').hidden,true);assert.equal(document.querySelector('#mods .upload-panel').hidden,true);assert.ok(document.querySelector('.instance-import button'),'Bulk import is still available');
 assert.equal(document.querySelector('#ram-stat').closest('article').hidden,true);assert.equal(document.querySelector('#cpu-stat').closest('article').hidden,true);assert.match(document.querySelector('.metrics-history').textContent,/5 Minuten/);assert.ok(document.querySelector('#backup-announce'));document.querySelector('#backup-announce').checked=true;document.querySelector('#backup-announce').onchange();document.querySelector('#backup-chat-start').checked=false;document.querySelector('#backup-chat-end').checked=true;document.querySelector('#backup-chat-end').onchange();assert.equal(document.querySelector('#backup-chat-start-text').disabled,true);assert.equal(document.querySelector('#backup-chat-end-text').disabled,false);
 assert.ok(document.querySelector('#cpu-history-chart path'));assert.ok(document.querySelector('#ram-history-chart path'));assert.match(document.querySelector('#ram-history-heading').textContent,/2 GiB/);
 const form=document.querySelector('#new-instance-form');for(const [key,value] of Object.entries({name:'Friends',folder:'friends',version:'1.20.1',loader:'FABRIC',memory:'6',loader_version:''}))form.elements[key].value=value;
 await form.onsubmit({preventDefault(){}});assert.equal(document.querySelector('#instance-existing-choice').hidden,false);assert.equal(document.querySelector('#instance-choice-folder').value,'friends-2');await document.querySelector('#instance-choice-new').onclick();assert.equal(lastRequest.body.folder,'friends-2');assert.match(lastRequest.url,/instances\/create$/);
 await form.onsubmit({preventDefault(){}});await document.querySelector('#instance-choice-import').onclick();assert.equal(lastRequest.body.folder,'friends');assert.match(lastRequest.url,/instance-import$/);
 await document.querySelector('#mod-catalog-form').onsubmit({preventDefault(){}});assert.equal(document.querySelectorAll('.mod-catalog-plan').length,1);await vm.runInContext("previewMod('modrinth',{id:'Mod12345'})",context);assert.equal(document.querySelectorAll('#mod-plan-files .management-row').length,1);document.querySelector('#mod-plan-cancel').onclick();
 assert.equal(document.querySelector('#server-status').textContent,'Spielbereit');assert.match(document.querySelector('#disk-stat').textContent,/75/);assert.equal(document.querySelectorAll('.address-row').length,0,'Stopped instance must not advertise stale ports');
 selected={...selected,running:true};await vm.runInContext('refresh()',context);assert.equal(document.querySelectorAll('.address-row').length,3);selected={...selected,running:false};await vm.runInContext('refresh()',context);
 vm.runInContext("page('worlds')",context);await settle();assert.equal(document.querySelector('#worlds').classList.contains('active'),true);assert.equal(document.querySelectorAll('#worlds-list .management-row').length,2);
 assert.equal(document.querySelector('#worlds-list button').disabled,true,'Selected world cannot be selected again');assert.equal(document.querySelectorAll('#worlds-list .management-row')[1].querySelector('button').disabled,false);
 vm.runInContext('busy=true;paint()',context);assert.equal(document.querySelectorAll('#worlds-list .management-row')[1].querySelector('button').disabled,true);vm.runInContext('busy=false;paint()',context);assert.equal(document.querySelectorAll('#worlds-list .management-row')[1].querySelector('button').disabled,false);
 vm.runInContext("page('files')",context);await settle();assert.equal(document.querySelectorAll('#files-list .management-row').length,2);await vm.runInContext("openFile('config.json')",context);assert.equal(document.querySelector('#file-editor-text').value,'{}');
 selected={...selected,profile_id:'123456abcdef',profile_name:'Other server'};await vm.runInContext('refresh()',context);assert.equal(document.querySelector('.file-editor-dialog').open,false,'Profile switch closes stale editor');assert.equal(document.querySelector('#files-list').children.length,0);
 assert.equal(vm.runInContext('metricHistories.get(state.profile_id).length',context),1,'New profile gets its own history');assert.equal(vm.runInContext('metricHistories.size',context),2);
 let downloadLink=null;const originalClick=window.HTMLElement.prototype.click;window.HTMLElement.prototype.click=function(){if(this.tagName==='A')downloadLink=this.href;else originalClick.call(this)};
 vm.runInContext('selfHosted=true;cookieSession=true;token="";',context);await vm.runInContext("downloadManaged('export-snapshot?name=data_1810_120000','backup.tar.gz')",context);
 assert.match(downloadLink,/export-snapshot.*profile=123456abcdef/,'Large backups use an authenticated native download scoped to the profile');assert.equal(vm.runInContext('busy',context),false);

 selected={...selected,settings:{...settings,loader:'PAPER'}};await vm.runInContext('refresh()',context);
 assert.equal(document.querySelector('#mod-catalog-query').placeholder,'Zum Beispiel: LuckPerms');assert.match(document.querySelector('#mod-list').textContent,/keine Plugins/);
 visitorHistory=[{name:'Alex',uuid:'test',online:false,playtime_seconds:7380,deaths:3,mob_kills:17,player_kills:0,playtime_world:'world',worlds:[]}];await vm.runInContext('refreshPlayers()',context);

 assert.ok(document.querySelector('.profile-advanced .danger'),'Delete is under advanced');assert.ok(document.querySelector('.profile-settings-advanced [name=loader_version]'));assert.equal(document.querySelector('#player-action-form').hidden,true);
 selected={...selected,running:true};await vm.runInContext('refresh()',context);await vm.runInContext('refreshPlayers()',context);let controls=document.querySelector('.visitor-actions');assert.equal(controls.querySelectorAll('option').length,7);controls.querySelector('select').value='op';await controls.querySelector('button').onclick();assert.equal(lastRequest.body.name,'Alex');assert.equal(lastRequest.body.action,'op');assert.equal(lastRequest.body.confirm,true);
 selected={...selected,running:false};await vm.runInContext('refresh()',context);assert.equal(document.querySelector('.visitor-actions button').disabled,true);
 assert.equal(document.querySelectorAll('.visitor-card').length,1);assert.match(document.querySelector('#players-history').textContent,/2 Std 3 Min/);assert.match(document.querySelector('#players-history').textContent,/Mob-Kills/);assert.equal(document.querySelector('#players-history').closest('details').open,true);
 selected={...selected,settings};await vm.runInContext('refresh()',context);assert.equal(document.querySelector('#mod-catalog-query').placeholder,'Zum Beispiel: Fabric API');
 vm.runInContext('state=null;paint()',context);assert.equal(document.querySelectorAll('.address-row').length,0);assert.equal(document.querySelector('#file-editor-save').disabled,true);
 assert.equal(vm.runInContext('metricHistories.size',context),0);
 console.log('Management frontend: startup, world and file actions, instance import choice, mod preview, graphs, profile isolation and logout passed.');
})().catch(error=>{console.error(error);process.exitCode=1});
