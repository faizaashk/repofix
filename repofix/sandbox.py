"""Generated code executes only inside an ephemeral, restricted Docker container."""
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from .retrieval import Repository
from .models import Finding
from .agent import validate_finding

IMAGE = 'repofix-sandbox:1'

def execute(folder, command):
    name = 'repofix-'+uuid.uuid4().hex
    args = ['docker','run','--rm','--name',name,'--network','none','--read-only',
            '--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','64',
            '--memory','256m','--cpus','1','--user','65534:65534',
            '--tmpfs','/tmp:rw,noexec,nosuid,size=32m',
            '--mount',f'type=bind,src={folder.resolve()},dst=/repo,readonly',
            '-w','/repo','-e','PYTHONDONTWRITEBYTECODE=1','-e','PYTHONPATH=/repo',IMAGE,*command]
    # Redirect to disk to avoid unbounded memory use from generated output.
    with tempfile.TemporaryFile() as log:
        try:
            process = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT, timeout=35)
            code = process.returncode
        except subprocess.TimeoutExpired:
            subprocess.run(['docker','rm','-f',name], capture_output=True, timeout=10)
            code = 124
        log.seek(0)
        output = log.read(16000).decode(errors='replace')
    return {'exit_code':code,'output':output}

def verify(run):
    if not shutil.which('docker'):
        raise ValueError('Install Docker and build the sandbox image; see README')
    check = subprocess.run(['docker','image','inspect',IMAGE],capture_output=True,timeout=10)
    if check.returncode:
        raise ValueError('Start Docker and run: docker build -f Dockerfile.sandbox -t repofix-sandbox:1 .')
    repo = Repository(Path(run['repo']))
    evidence = []
    for item in run['trace']:
        evidence.extend(item.get('results', []))
        if 'result' in item:
            evidence.append(item['result'])
    # Ensure evidence has not changed since investigation.
    for e in evidence:
        current = repo.files.get(e['path'],'').splitlines()
        expected = e['text']
        if e['end'] == len(current)+1 and repo.files.get(e['path'],'').endswith('\n') and expected.endswith('\n'):
            expected = expected[:-1]
        if '\n'.join(current[e['start']-1:e['end']]) != expected:
            raise ValueError('Repository changed since investigation; investigate again')
    finding = Finding.model_validate(run['finding'])
    _, changed = validate_finding(finding, repo, evidence)
    if not finding.test_code or not finding.edits:
        raise ValueError('Verification requires both a generated test and an edit')
    with tempfile.TemporaryDirectory(prefix='repofix-') as tmp:
        folder = Path(tmp)
        folder.chmod(0o755)
        for name, text in repo.files.items():
            path = folder/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(text)
            path.chmod(0o644)
        testname = '_repofix_'+uuid.uuid4().hex+'.py'
        (folder/testname).write_text(finding.test_code)
        (folder/testname).chmod(0o644)
        before = execute(folder, ['python',testname])
        for name, text in changed.items():
            (folder/name).write_text(text)
        after = execute(folder, ['python',testname])
        regression = execute(folder, ['python','-m','unittest','discover','-s','.','-p','test*.py'])
    reproduced = before['exit_code']==1 and ('FAIL:' in before['output'] or 'ERROR:' in before['output']) and 'Ran ' in before['output']
    passed = after['exit_code']==0 and 'Ran ' in after['output'] and 'Ran 0 tests' not in after['output']
    return {'before':before,'after':after,'regression':regression,
            'reproduced':reproduced,'fixed':reproduced and passed and regression['exit_code']==0,
            'scope':'Generated unittest reproduction + unittest discovery in filtered repository snapshot. Dependency-heavy projects need a custom sandbox image; no claim of complete correctness.'}
