import io
import json
import zipfile
from pathlib import Path
import httpx
import pytest
from fastapi.testclient import TestClient
from repofix.agent import investigate, validate_finding, demo_finding
from repofix.retrieval import Repository
from repofix.provider import Mistral
from repofix.app import app

ROOT = Path(__file__).resolve().parents[1]

@pytest.fixture(autouse=True)
def isolated(monkeypatch,tmp_path):
    monkeypatch.setenv('REPOFIX_DATA',str(tmp_path/'data'))
    monkeypatch.setenv('REPOFIX_REPOS',str(ROOT/'examples'))

@pytest.mark.parametrize('issue',['discount is wrong','shipping at exactly 50','empty ratings crashes'])
def test_complete_demo(issue):
    result=investigate(ROOT/'examples/shop',issue)
    assert result['status']=='complete'
    assert result['patch'].startswith('--- a/cart.py')
    assert result['metrics']['api_calls']==0
    assert result['verification'] is None

def test_repository_boundaries(tmp_path):
    (tmp_path/'safe.py').write_text('def billing_total():\n    return 12\n')
    (tmp_path/'.env').write_text('SECRET=private')
    (tmp_path/'credentials.json').write_text('{"key":"private"}')
    (tmp_path/'linked.py').symlink_to('/etc/passwd')
    repo=Repository(tmp_path)
    assert set(repo.files)=={'safe.py'}
    assert repo.search('billing')[0]['path']=='safe.py'
    with pytest.raises(ValueError):repo.read('../etc/passwd')

def test_validation_rejects_unseen_and_ambiguous_edits():
    repo=Repository(ROOT/'examples/shop');finding=demo_finding(repo,'discount')
    with pytest.raises(ValueError,match='not observed'):validate_finding(finding,repo,[])
    finding.edits[0].old='return'
    with pytest.raises(ValueError,match='exactly once'):validate_finding(finding,repo,[repo.read('cart.py')])

def test_invalid_citation():
    repo=Repository(ROOT/'examples/shop');finding=demo_finding(repo,'discount')
    finding.citations[0].end=1000
    with pytest.raises(ValueError,match='Invalid citation'):validate_finding(finding,repo,[repo.read('cart.py')])

def test_api_and_export():
    client=TestClient(app)
    assert client.get('/').status_code==200
    assert client.get('/api/config').json()['repos']==['shop']
    assert client.post('/api/runs',json={'issue':'discount calculation'}).status_code==403
    headers={'X-RepoFix-Client':'local-ui'}
    assert client.post('/api/runs',headers={**headers,'Origin':'https://evil.example'},json={'issue':'discount calculation'}).status_code==403
    assert client.post('/api/runs',headers=headers,json={'repo':'../..','issue':'discount calculation'}).status_code==400
    result=client.post('/api/runs',headers=headers,json={'issue':'discount calculation'}).json()
    assert result['status']=='complete'
    bundle=client.get('/api/runs/'+result['id']+'/export')
    with zipfile.ZipFile(io.BytesIO(bundle.content)) as z:
        assert set(z.namelist())=={'run.json','proposed.patch','reproduction_test.py','PR_DRAFT.md'}
        assert 'subtotal * (1 - discount)' in z.read('proposed.patch').decode()

def test_mistral_retry_cache_and_contract(monkeypatch):
    monkeypatch.setenv('MISTRAL_API_KEY','test-key')
    calls=[]
    def post(url,**kwargs):
        calls.append(kwargs)
        if len(calls)==1:return httpx.Response(429,headers={'retry-after':'0'})
        return httpx.Response(200,json={'choices':[{'message':{'content':'{"action":"search","query":"total"}'}}],'usage':{'total_tokens':42}})
    monkeypatch.setattr('repofix.provider.httpx.post',post)
    monkeypatch.setattr('repofix.provider.time.sleep',lambda _:None)
    provider=Mistral();messages=[{'role':'user','content':'issue'}]
    assert provider.complete(messages)['action']=='search'
    assert provider.complete(messages)['query']=='total'
    assert provider.calls==2 and provider.cache_hits==1 and provider.tokens==42
    assert calls[0]['json']['response_format']=={'type':'json_object'}

def test_live_agent_with_mocked_model(monkeypatch):
    monkeypatch.setenv('MISTRAL_API_KEY','test-key')
    finding=demo_finding(Repository(ROOT/'examples/shop'),'discount')
    responses=iter([{'action':'read','path':'cart.py'},{'action':'finish','finding':finding.model_dump()}])
    monkeypatch.setattr(Mistral,'complete',lambda self,messages:next(responses))
    result=investigate(ROOT/'examples/shop','wrong discount','mistral')
    assert result['status']=='complete'
    assert any(x['kind']=='read' for x in result['trace'])

def test_budget_and_invalid_model_output(monkeypatch):
    monkeypatch.setenv('MISTRAL_API_KEY','test-key');monkeypatch.setenv('REPOFIX_MAX_STEPS','2')
    monkeypatch.setattr(Mistral,'complete',lambda self,messages:{'action':'shell','command':'bad'})
    result=investigate(ROOT/'examples/shop','wrong discount','mistral')
    assert result['status']=='failed'
    assert sum(x['kind']=='validation_error' for x in result['trace'])==2

def test_missing_key_fails_cleanly(monkeypatch):
    monkeypatch.delenv('MISTRAL_API_KEY',raising=False)
    result=investigate(ROOT/'examples/shop','wrong discount','mistral')
    assert result['status']=='failed' and 'MISTRAL_API_KEY' in result['error']

def test_cannot_edit_existing_tests():
    repo=Repository(ROOT/'examples/shop');finding=demo_finding(repo,'discount')
    finding.edits[0].path='test_cart.py'
    with pytest.raises(ValueError,match='Existing tests'):validate_finding(finding,repo,[repo.read('cart.py'),repo.read('test_cart.py')])

def test_patch_without_final_newline(tmp_path):
    from repofix.models import Finding
    (tmp_path/'a.py').write_text('value = 1')
    repo=Repository(tmp_path)
    f=Finding(summary='Boundary',cause='Wrong constant',confidence='low',citations=[{'path':'a.py','start':1,'end':1}],plan=['Review'],test_code='',edits=[{'path':'a.py','old':'1','new':'2'}])
    patch,_=validate_finding(f,repo,[repo.read('a.py')])
    assert patch.count('\\ No newline at end of file')==2

def test_sandbox_rejects_stale_repository(tmp_path,monkeypatch):
    import shutil
    from repofix.sandbox import verify
    target=tmp_path/'repo';shutil.copytree(ROOT/'examples/shop',target)
    result=investigate(target,'discount failure')
    (target/'cart.py').write_text((target/'cart.py').read_text()+'\n# changed\n')
    # Modify an observed line rather than appending outside observed range.
    (target/'cart.py').write_text((target/'cart.py').read_text().replace('subtotal * discount','subtotal * 0.5'))
    monkeypatch.setattr('repofix.sandbox.shutil.which',lambda name:'/usr/bin/docker')
    class OK:returncode=0
    monkeypatch.setattr('repofix.sandbox.subprocess.run',lambda *a,**kw:OK())
    with pytest.raises(ValueError,match='changed since'):verify(result)

def test_openrouter_contract(monkeypatch):
    from repofix.provider import OpenRouter
    monkeypatch.setenv('OPENROUTER_API_KEY','test-openrouter')
    def post(url,**kwargs):
        assert url=='https://openrouter.ai/api/v1/chat/completions'
        assert kwargs['json']['model']=='nvidia/nemotron-3-ultra-550b-a55b:free'
        assert 'response_format' not in kwargs['json']
        return httpx.Response(200,json={'choices':[{'message':{'content':'```json\n{"action":"search","query":"discount"}\n```'}}]})
    monkeypatch.setattr('repofix.provider.httpx.post',post)
    assert OpenRouter().complete([])['action']=='search'

def test_billing_error_stops_without_retries(monkeypatch):
    monkeypatch.setenv('OPENROUTER_API_KEY','test-openrouter')
    calls=[]
    def post(*args,**kwargs):
        calls.append(1)
        return httpx.Response(402,json={'error':{'message':'No API budget'}})
    monkeypatch.setattr('repofix.provider.httpx.post',post)
    result=investigate(ROOT/'examples/shop','discount total is wrong','openrouter')
    assert result['status']=='failed' and 'No API budget' in result['error']
    assert len(calls)==1
    assert not any(t['kind']=='validation_error' for t in result['trace'])

def test_openrouter_rejects_paid_models(monkeypatch):
    from repofix.provider import OpenRouter, ProviderError
    monkeypatch.setenv('OPENROUTER_API_KEY','test-openrouter')
    monkeypatch.setenv('OPENROUTER_MODEL','paid-model')
    with pytest.raises(ProviderError,match=':free'):OpenRouter()

def test_public_bundle_requires_exact_clean_commit(tmp_path,monkeypatch):
    import subprocess
    from repofix.import_bundle import verify_bundle
    repo=tmp_path/'repo';repo.mkdir()
    subprocess.run(['git','init',str(repo)],check=True,capture_output=True)
    (repo/'a.py').write_text('x = 1\n')
    subprocess.run(['git','add','.'],cwd=repo,check=True)
    subprocess.run(['git','-c','user.name=Test','-c','user.email=test@example.test','commit','-m','fixture'],cwd=repo,check=True,capture_output=True)
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
    bundle=tmp_path/'run.json';bundle.write_text(json.dumps({'commit':commit,'status':'complete','trace':[]}))
    monkeypatch.setattr('repofix.import_bundle.verify',lambda run:{'fixed':True,'repo':run['repo']})
    assert verify_bundle(bundle,repo)['fixed']
    (repo/'a.py').write_text('x = 2\n')
    with pytest.raises(ValueError,match='clean checkout'):verify_bundle(bundle,repo)
