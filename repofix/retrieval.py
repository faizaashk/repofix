"""Bounded lexical retrieval: BM25 ranks overlapping, line-addressed code chunks."""
import math
import os
import re
from collections import Counter
from pathlib import Path

EXTENSIONS = {'.py', '.md', '.txt', '.js', '.ts', '.tsx', '.jsx', '.go', '.rs', '.java', '.json', '.toml', '.yaml', '.yml', '.css', '.html'}
IGNORED = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', 'dist', 'build', 'data', '.aws', '.ssh', '.codex', '.agents'}

def tokens(text):
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
    return re.findall(r'[a-z0-9]+', text.lower())

class Repository:
    def __init__(self, root: Path):
        self.root = root.resolve()
        if not self.root.is_dir():
            raise ValueError('Repository directory does not exist')
        self.files = {}
        visited = 0
        def candidates():
            for directory, dirs, names in os.walk(self.root, followlinks=False):
                dirs[:] = sorted(d for d in dirs if d not in IGNORED and not d.startswith('.') and not (Path(directory)/d).is_symlink())
                for name in sorted(names):
                    yield Path(directory)/name
        for path in candidates():
            visited += 1
            if visited > 20000:
                raise ValueError('Repository is too large; select a smaller source directory')
            rel = path.relative_to(self.root)
            if any(p in IGNORED or p.startswith('.') for p in rel.parts):
                continue
            if path.is_symlink() or not path.is_file() or path.suffix not in EXTENSIONS:
                continue
            if not path.resolve().is_relative_to(self.root) or path.stat().st_size > 120000:
                continue
            # Avoid common credential file names even when their extension is indexed.
            if any(s in path.name.lower() for s in ('secret', 'credential', 'private_key')):
                continue
            try:
                self.files[str(rel.as_posix())] = path.read_text(encoding='utf-8')
            except (UnicodeError, OSError):
                continue
            if len(self.files) >= 600:
                break
        self.chunks = []
        for name, content in self.files.items():
            lines = content.splitlines()
            for start in range(0, len(lines), 48):
                end = min(start + 64, len(lines))
                text = '\n'.join(lines[start:end])
                self.chunks.append({'path': name, 'start': start+1, 'end': end, 'text': text, '_tf': Counter(tokens(name+' '+text))})
        self.avg = sum(sum(c['_tf'].values()) for c in self.chunks) / max(len(self.chunks), 1)
        self.df = Counter(t for c in self.chunks for t in c['_tf'])

    def read(self, path, start=1):
        if path not in self.files:
            raise ValueError('Path is outside the indexed repository or excluded')
        lines = self.files[path].splitlines()
        if not 1 <= start <= len(lines):
            raise ValueError('Line is outside file')
        return {'path': path, 'start': start, 'end': min(start+79, len(lines)), 'text': '\n'.join(lines[start-1:start+79])}

    def search(self, query, k=5):
        ranked = []
        for chunk in self.chunks:
            score = 0
            tf = chunk['_tf']
            for t in set(tokens(query)):
                freq = tf[t]
                idf = math.log(1+(len(self.chunks)-self.df[t]+0.5)/(self.df[t]+0.5))
                score += idf * freq * 2.2 / (freq+1.2*(0.25+0.75*sum(tf.values())/max(self.avg,1)))
            if score > 0:
                ranked.append((score, chunk))
        return [{key: val for key,val in c.items() if key != '_tf'} for _,c in sorted(ranked,key=lambda x:x[0],reverse=True)[:k]]
