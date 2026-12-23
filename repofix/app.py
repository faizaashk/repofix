import io
import json
import os
import threading
import zipfile

import httpx
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from .models import RunRequest
from .agent import investigate
from .sandbox import verify
from .github import github_snapshot
from . import store
load_dotenv()
app = FastAPI(title='RepoFix', version='1.0.0', docs_url=None, redoc_url=None)
static = Path(__file__).parent/'static'
app.mount('/static', StaticFiles(directory=static), name='static')
lock = threading.Lock()
DEMO_REPO = Path(__file__).resolve().parents[1] / 'examples' / 'shop'
DEMO_ISSUES = {
    'Applying a 10% discount to two $20 items returns $4 instead of $36. The total without a discount should be $40.',
    'Shipping should be free when the subtotal is exactly $50, but shipping(50) returns 5.',
    'average_rating([]) crashes with division by zero. An item without ratings should return 0.',
}

def public_demo():
    return os.getenv('REPOFIX_PUBLIC_DEMO') == '1'

@app.get('/health')
def health():
    return {'ok': True}


@app.middleware('http')
async def local_origin(request: Request, call_next):
    # Prevent a remote website from initiating local API actions.
    if request.method not in ('GET','HEAD','OPTIONS'):
        origin = request.headers.get('origin')
        if not public_demo() and origin and origin != str(request.base_url).rstrip('/'):
            return Response('Cross-origin action rejected',status_code=403)
        if request.headers.get('x-repofix-client') != 'local-ui':
            return Response('Missing local client header',status_code=403)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'"
    return response

@app.get('/')
def index():
    return FileResponse(static/'index.html')

@app.get('/api/config')
def config():
    if public_demo():
        return {'public_demo': True, 'repos': ['shop']}
    root = Path(os.getenv('REPOFIX_REPOS','examples')).resolve()
    repos = [p.name for p in root.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith('.')] if root.is_dir() else []
    return {'repos':repos, 'openrouter_ready':bool(os.getenv('OPENROUTER_API_KEY')), 'openrouter_model':os.getenv('OPENROUTER_MODEL','nvidia/nemotron-3-ultra-550b-a55b:free'), 'mistral_ready':bool(os.getenv('MISTRAL_API_KEY')), 'model':os.getenv('MISTRAL_MODEL','mistral-small-latest')}

@app.get('/api/runs')
def runs():
    return [] if public_demo() else store.history()

@app.post('/api/runs')
def run(request: RunRequest):
    if public_demo():
        if (request.repo != 'shop' or request.mode != 'demo'
                or request.baseline or request.github_url or request.issue not in DEMO_ISSUES):
            raise HTTPException(400, 'Choose one of the three bundled demo issues')
        result = investigate(DEMO_REPO, request.issue, persist=False)
        result['repo'] = 'Bundled shop example'
        return result
    if request.github_url.strip():
        return run_github(request)
    root = Path(os.getenv('REPOFIX_REPOS','examples')).resolve()
    target = (root/request.repo).resolve()
    if not target.is_relative_to(root) or target==root:
        raise HTTPException(400,'Select a repository inside REPOFIX_REPOS')
    if not lock.acquire(blocking=False):
        raise HTTPException(409,'Another investigation or verification is running')
    try:
        return investigate(target, request.issue, request.mode, request.baseline)
    finally:
        lock.release()

def run_github(request):
    if request.mode == 'demo':
        raise HTTPException(400, 'Choose a live investigator to use a GitHub URL')
    if not lock.acquire(blocking=False):
        raise HTTPException(409, 'Another investigation or verification is running')
    try:
        with github_snapshot(request.github_url, request.issue, request.source_folder) as (root, url, commit):
            result = investigate(root, request.issue, request.mode, request.baseline, persist=False)
            result.update(repo=url, commit=commit)
            store.save(result)
            return result
    except httpx.HTTPError:
        raise HTTPException(502, 'Could not download source from GitHub. Try again.') from None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    finally:
        lock.release()

def load(run_id):
    if public_demo():
        raise HTTPException(404, 'This action is available in the local app')
    run = store.get(run_id)
    if not run:
        raise HTTPException(404,'Run not found')
    return run

@app.post('/api/runs/{run_id}/verify')
def verification(run_id: str):
    run = load(run_id)
    if run.get('commit'):
        raise HTTPException(400, 'Verify a GitHub investigation using a clean local checkout at the recorded commit')
    if run['status'] != 'complete':
        raise HTTPException(400,'Investigation did not complete')
    if not lock.acquire(blocking=False):
        raise HTTPException(409,'Another operation is running')
    try:
        run['verification'] = verify(run)
        store.save(run)
        return run
    except (ValueError, OSError) as exc:
        raise HTTPException(400,str(exc)) from None
    finally:
        lock.release()

@app.get('/api/runs/{run_id}/export')
def export(run_id: str):
    run = load(run_id)
    out = io.BytesIO()
    finding = run.get('finding',{})
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('run.json',json.dumps(run,indent=2))
        archive.writestr('proposed.patch',run.get('patch',''))
        archive.writestr('reproduction_test.py',finding.get('test_code',''))
        archive.writestr('PR_DRAFT.md', '# '+finding.get('summary','Investigation')+'\n\n'+finding.get('cause','')+'\n\n## Validation\n\n'+json.dumps(run.get('verification'),indent=2)+'\n\nReview the patch and test before publishing. Generated recommendations require human review.\n')
    return Response(out.getvalue(),media_type='application/zip',headers={'Content-Disposition':f'attachment; filename="repofix-{run_id[:8]}.zip"'})

@app.get('/api/evaluations')
def evaluations():
    if public_demo():
        return []
    reports = []
    for name in ('demo-evaluation.json', 'agent-evaluation.json', 'baseline-evaluation.json', 'evaluation.json'):
        path = Path('artifacts')/name
        if path.is_file():
            try:
                reports.append({'file':name, 'report':json.loads(path.read_text())})
            except (ValueError, OSError):
                continue
    return reports
