"""Verify a browser-exported investigation against an exact local Git revision."""
import json
import subprocess
from pathlib import Path
from .sandbox import verify

def verify_bundle(bundle, root):
    path=Path(bundle)
    if path.stat().st_size>4_000_000:
        raise ValueError('Bundle exceeds 4 MB')
    run=json.loads(path.read_text(encoding='utf-8'))
    root=Path(root).resolve()
    commit=run.get('commit','')
    if len(commit)!=40 or any(x not in '0123456789abcdef' for x in commit):
        raise ValueError('Bundle must specify an immutable Git commit')
    actual=subprocess.run(['git','rev-parse','HEAD'],cwd=root,check=True,capture_output=True,text=True).stdout.strip()
    if actual!=commit:
        raise ValueError('Check out the commit recorded in the bundle before verification')
    status=subprocess.run(['git','status','--porcelain'],cwd=root,check=True,capture_output=True,text=True).stdout.strip()
    if status:
        raise ValueError('Use a clean checkout for imported verification')
    if run.get('status')!='complete' or not isinstance(run.get('trace'),list):
        raise ValueError('Bundle does not contain a completed investigation')
    run['repo']=str(root)
    return verify(run)
