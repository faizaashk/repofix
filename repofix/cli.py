import argparse
import json
from pathlib import Path
from dotenv import load_dotenv
from .agent import investigate
from .sandbox import verify
from . import store

def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description='RepoFix investigation and evaluation')
    sub = parser.add_subparsers(dest='command',required=True)
    server = sub.add_parser('serve');server.add_argument('--port',type=int,default=3000)
    run = sub.add_parser('run');run.add_argument('--repo',default='examples/shop');run.add_argument('--issue',required=True);run.add_argument('--mode',choices=['demo','mistral','openrouter'],default='demo');run.add_argument('--baseline',action='store_true');run.add_argument('--verify',action='store_true')
    ev = sub.add_parser('eval');ev.add_argument('--dataset',default='evals/smoke.jsonl');ev.add_argument('--mode',choices=['demo','mistral','openrouter'],default='demo');ev.add_argument('--baseline',action='store_true');ev.add_argument('--verify',action='store_true');ev.add_argument('--output',default='artifacts/evaluation.json')
    imported = sub.add_parser('verify-bundle');imported.add_argument('--bundle',required=True);imported.add_argument('--repo',required=True)
    args = parser.parse_args()
    if args.command=='verify-bundle':
        from .import_bundle import verify_bundle
        result=verify_bundle(args.bundle,args.repo)
        print(json.dumps(result,indent=2))
        raise SystemExit(0 if result['fixed'] else 1)
    if args.command=='serve':
        import uvicorn
        uvicorn.run('repofix.app:app',host='127.0.0.1',port=args.port)
    elif args.command=='run':
        result = investigate(Path(args.repo),args.issue,args.mode,args.baseline)
        if args.verify and result['status']=='complete':
            result['verification']=verify(result);store.save(result)
        print(json.dumps(result,indent=2))
        if result['status']!='complete':
            raise SystemExit(1)
    else:
        results=[]
        for line in Path(args.dataset).read_text().splitlines():
            if not line.strip():continue
            case=json.loads(line)
            result=investigate(Path(case['repo']),case['issue'],args.mode,args.baseline)
            predicted={c['path'] for c in result.get('finding',{}).get('citations',[])}
            expected=set(case['expected_files'])
            verification=None
            if args.verify and result['status']=='complete':
                try:
                    verification=verify(result)
                    result['verification']=verification
                    store.save(result)
                except Exception as exc:verification={'fixed':False,'error':str(exc)}
            results.append({'id':case['id'],'run_id':result['id'],'complete':result['status']=='complete',
                'file_recall':len(predicted & expected)/max(len(expected),1),
                'file_precision':len(predicted & expected)/max(len(predicted),1),
                'metrics':result['metrics'],'verification':verification,'error':result.get('error')})
        n=len(results)
        if not n:raise SystemExit('Dataset is empty')
        report={'mode':args.mode,'baseline':args.baseline,'dataset':args.dataset,'cases':n,
                'note':'Bundled smoke cases are synthetic and development-visible. They are NOT a held-out benchmark. Demo mode is scripted.',
                'completion_rate':sum(r['complete'] for r in results)/n,
                'mean_file_recall':sum(r['file_recall'] for r in results)/n,
                'mean_file_precision':sum(r['file_precision'] for r in results)/n,
                'verified_fix_rate':sum(bool((r['verification'] or {}).get('fixed')) for r in results)/n if args.verify else None,
                'mean_seconds':sum(r['metrics']['seconds'] for r in results)/n,
                'total_api_tokens':sum(r['metrics']['tokens'] for r in results), 'results':results}
        path=Path(args.output);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))

if __name__=='__main__':main()
