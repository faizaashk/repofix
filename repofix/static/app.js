const $=id=>document.getElementById(id);let current=null, publicDemo=false;
const examples={discount:'Applying a 10% discount to two $20 items returns $4 instead of $36. The total without a discount should be $40.',shipping:'Shipping should be free when the subtotal is exactly $50, but shipping(50) returns 5.',rating:'average_rating([]) crashes with division by zero. An item without ratings should return 0.'};
function el(tag,text,parent,cls){const n=document.createElement(tag);n.textContent=text;if(cls)n.className=cls;if(parent)parent.append(n);return n}
async function api(url,body){const r=await fetch(url,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-RepoFix-Client':'local-ui'},body:JSON.stringify(body)});let data;try{data=await r.json()}catch{throw Error('Server returned an unexpected response')}if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));return data}
function error(msg){$('error').textContent=msg;$('error').hidden=false}
function showTab(id){document.querySelectorAll('.panel').forEach(n=>n.hidden=n.id!==id);document.querySelectorAll('[data-tab]').forEach(n=>n.classList.toggle('active',n.dataset.tab===id))}
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>showTab(b.dataset.tab));document.querySelectorAll('[data-example]').forEach(b=>b.onclick=()=>{$('issue').value=examples[b.dataset.example];$('github-url').value='';$('source-folder').value=''});
function configurePublicDemo(){
    publicDemo=true;
    $('github-fields').hidden=true;
    $('mode').value='demo';
    $('mode').disabled=true;
    $('issue').readOnly=true;
    $('issue').value=examples.discount;
    $('baseline').checked=false;
    $('baseline').closest('label').hidden=true;
    $('evaluate').hidden=true;
    $('export').hidden=true;
    document.querySelector('.history').hidden=true;
    document.querySelector('[data-tab="verification"]').hidden=true;
    $('model').textContent='Choose one of the scripted cases below.';
    $('live-hint').textContent='Public demo using bundled examples. Docker verification is available in the local app.';
    $('empty-hint').textContent='Select a sample issue to see the finding, proposed patch, and test.';
    $('status').textContent='Public Python demo';
}
function render(run){current=run;$('empty').hidden=true;$('result').hidden=false;$('error').hidden=true;$('run-type').textContent=run.mode==='demo'?'SCRIPTED DEMO · NOT MODEL RESULTS':run.metrics.model + (
    run.status === 'complete' && !run.patch
        ? ' · IMPLEMENTATION PLAN'
        : run.baseline ? ' · BASELINE' : ' · AGENT'
);$('export').href='/api/runs/'+run.id+'/export';$('metrics').replaceChildren();for(const [v,k] of [[run.metrics.seconds+'s','Duration'],[run.metrics.tokens,'API tokens'],[run.metrics.api_calls,'API attempts'],[run.metrics.cache_hits,'Cache hits']]){const m=el('div','',$('metrics'),'metric');el('strong',v,m);el('span',k,m)}
for(const id of ['finding','patch','trace','verification'])$(id).replaceChildren();for(const t of run.trace){const d=el('details','',$('trace'));el('summary',String(t.step).padStart(2,'0')+' / '+t.kind,d);el('pre',JSON.stringify(t,null,2),d)}
if(run.status==='failed'){error(run.error);showTab('trace');return}const f=run.finding;el('h2',f.summary,$('finding'));el('p',f.cause,$('finding'));el('h3','Evidence · '+f.confidence+' confidence (self-assessed)',$('finding'));if(run.commit)el('p','GitHub source commit: '+run.commit,$('finding'),'hint');for(const c of f.citations)el('span',`${c.path}:${c.start}–${c.end}`,$('finding'),'citation');el('h3','Fix plan',$('finding'));const ol=el('ol','',$('finding'));f.plan.forEach(t=>el('li',t,ol));el('h3','Limits & uncertainty',$('finding'));f.limitations.forEach(t=>el('p',t,$('finding')));el('p','Citations and edit targets were mechanically validated. Test execution is a separate step.',$('finding'),'hint');el('h3','Proposed patch · original files are unchanged',$('patch'));el('pre',run.patch||'No patch proposed.',$('patch'));el('h3','Generated reproduction test',$('patch'));el('pre',f.test_code||'No test proposed.',$('patch'));
const box = $('verification');
if (!run.patch || !f.test_code) {
    el('h3', 'Verification needs a patch and test', box);
    el('p', 'Use the finding and its citations to guide implementation. This result has no patch and test pair to run.', box);
    showTab('finding');
    return;
};if(run.commit){
    el('h3','Verify using a local checkout',box);
    el('p','Download the review bundle and extract run.json. Clone the repository and check out commit '+run.commit+'. Then run this command with your actual paths and Docker running.',box);
    el('pre','repofix verify-bundle --bundle "path/to/run.json" --repo "path/to/repo"',box);
    showTab('finding');
    return;
}el('h3','Reproduce → patch → test again',box);el('p','Runs the generated unittest before and after the patch in Docker, then runs unittest discovery. Requires Docker and the sandbox image.',box);const b=el('button','Run isolated verification',box);b.onclick=async()=>{b.disabled=true;b.textContent='Verifying…';try{render(await api('/api/runs/'+run.id+'/verify',{}));showTab('verification')}catch(e){error(e.message);b.disabled=false;b.textContent='Retry verification'}};if(run.verification){el('h3',run.verification.fixed?'PASS · Reproduced and fixed':'NOT VERIFIED · Inspect execution results',box);for(const key of ['before','after','regression']){el('h3',key+' · exit '+run.verification[key].exit_code,box);el('pre',run.verification[key].output,box)}el('p',run.verification.scope,box)}showTab('finding')}
async function history(){const runs=await api('/api/runs');$('history').replaceChildren();if(!runs.length)el('p','Your investigations will appear here.',$('history'),'hint');runs.forEach(r=>{const b=el('button',(r.status==='complete'?'✓ ':'! ')+r.issue,$('history'));b.onclick=()=>render(r)})}
$('form').onsubmit=async e=>{e.preventDefault();$('error').hidden=true;$('empty').hidden=true;$('result').hidden=true;$('busy').hidden=false;$('submit').disabled=true;try{render(await api('/api/runs',{repo:$('repo').value,github_url:$('github-url').value.trim(),source_folder:$('source-folder').value.trim(),issue:$('issue').value,mode:$('mode').value,baseline:$('baseline').checked}));if(!publicDemo)await history()}catch(e){error(e.message)}finally{$('busy').hidden=true;$('submit').disabled=false}};
(async()=>{try{const c=await api('/api/config');c.repos.forEach(r=>{const o=el('option',r,$('repo'));o.value=r});if(c.public_demo){configurePublicDemo();return}const updateProvider=()=>{const open=$('mode').value==='openrouter'; const ready=open?c.openrouter_ready:c.mistral_ready; $('model').textContent=$('mode').value==='demo'?'Scripted offline examples':(open?c.openrouter_model:c.model)+' · '+(ready?'API key configured':'Add '+(open?'OPENROUTER_API_KEY':'MISTRAL_API_KEY')+' to .env and restart'); $('status').textContent=$('mode').value==='demo'?'Offline demo ready':(ready?'API key configured':'API key needed');}; $('mode').onchange=updateProvider;updateProvider();await history()}catch(e){error(e.message)}})();

$('evaluate').onclick=async()=>{
  $('eval-panel').hidden=!$('eval-panel').hidden;
  if($('eval-panel').hidden)return;
  try{
    const reports=await api('/api/evaluations');const box=$('eval-reports');box.replaceChildren();
    if(!reports.length)el('pre','Run: repofix eval --mode demo --verify --output artifacts/demo-evaluation.json',box);
    for(const item of reports){const r=item.report;el('h3',item.file+' · '+r.mode+(r.baseline?' / baseline':' / agent'),box);el('p',r.note,box,'hint');
      el('pre',JSON.stringify({cases:r.cases,completion_rate:r.completion_rate,file_recall:r.mean_file_recall,file_precision:r.mean_file_precision,verified_fix_rate:r.verified_fix_rate,mean_seconds:r.mean_seconds,api_tokens:r.total_api_tokens},null,2),box);
      const d=el('details','',box);el('summary','Inspect individual cases',d);el('pre',JSON.stringify(r.results,null,2),d);
    }
  }catch(e){error(e.message)}
};
