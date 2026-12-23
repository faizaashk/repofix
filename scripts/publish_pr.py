"""Optional explicit publishing step. Requires git, authenticated gh, and your fork."""
import argparse
import subprocess
from pathlib import Path

def run(*args,cwd):
    return subprocess.run(args,cwd=cwd,check=True,text=True,capture_output=True).stdout.strip()

def main():
    p=argparse.ArgumentParser(description='Publish a reviewed RepoFix bundle to your fork as a draft PR')
    p.add_argument('--repo',required=True,help='Clean local checkout of YOUR fork')
    p.add_argument('--bundle',required=True,help='Directory containing extracted review bundle')
    p.add_argument('--branch',required=True,help='New branch, for example repofix/discount')
    p.add_argument('--title',required=True)
    p.add_argument('--approve',action='store_true',help='Confirm you reviewed the patch and approve committing and pushing it')
    a=p.parse_args()
    repo=Path(a.repo).resolve();bundle=Path(a.bundle).resolve()
    if not a.approve:p.error('Review proposed.patch and PR_DRAFT.md, then explicitly pass --approve')
    if a.branch.startswith('-'):p.error('Invalid branch')
    run('git','check-ref-format','--branch',a.branch,cwd=repo)
    if run('git','status','--porcelain',cwd=repo):p.error('Checkout must be clean')
    patch=bundle/'proposed.patch';body=bundle/'PR_DRAFT.md'
    if not patch.is_file() or not body.is_file():p.error('Missing proposed.patch or PR_DRAFT.md')
    run('git','apply','--check',str(patch),cwd=repo)
    run('git','switch','-c',a.branch,cwd=repo)
    run('git','apply',str(patch),cwd=repo)
    run('git','add','-u',cwd=repo)
    run('git','commit','-m',a.title,cwd=repo)
    run('git','push','-u','origin',a.branch,cwd=repo)
    print(run('gh','pr','create','--draft','--title',a.title,'--body-file',str(body),cwd=repo))

if __name__=='__main__':main()
