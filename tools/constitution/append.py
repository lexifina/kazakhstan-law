"""Plumbing commit helper: add files (dict path->bytes) on top of origin/main without a checkout."""
import subprocess, os, tempfile, re, hashlib, datetime

def git(repo, *a, env=None, inp=None):
    e = dict(os.environ); e.update(env or {})
    r = subprocess.run(['git', '-c', 'core.quotepath=off', '-C', repo, *a], input=inp, capture_output=True, env=e)
    if r.returncode: raise SystemExit('git %s failed: %s' % (a[:2], r.stderr.decode('utf8', 'replace')[:300]))
    return r.stdout

def commit_files(repo, files, msg, author, email, date_iso, slug, parent='origin/main'):
    idx = tempfile.mktemp(suffix='.idx')
    env = {'GIT_INDEX_FILE': idx}
    git(repo, 'read-tree', parent, env=env)
    for p, b in sorted(files.items()):
        sha = git(repo, 'hash-object', '-w', '--stdin', inp=b).decode().strip()
        git(repo, 'update-index', '--add', '--cacheinfo', '100644,%s,%s' % (sha, p), env=env)
    tree = git(repo, 'write-tree', env=env).decode().strip()
    os.remove(idx)
    pc = int(git(repo, 'log', '-1', '--format=%ct', parent).decode())
    now = max(int(datetime.datetime.now().timestamp()), pc)
    cenv = {'GIT_AUTHOR_NAME': author, 'GIT_AUTHOR_EMAIL': email, 'GIT_AUTHOR_DATE': date_iso,
            'GIT_COMMITTER_NAME': 'Lexifina', 'GIT_COMMITTER_EMAIL': '%s-law@lexifina.com' % slug,
            'GIT_COMMITTER_DATE': '%d +0000' % now}
    return git(repo, 'commit-tree', tree, '-p', git(repo, 'rev-parse', parent).decode().strip(), env=cenv, inp=msg.encode()).decode().strip()
"""Kazakh-language text of the Constitution of the Republic of Kazakhstan (as in force from 2026-07-01), added next to
the Russian text already held in конституция/2026/.

    python -X utf8 tools/constitution/append.py <clone of the repo, main == origin/main> [--push]

Fetches the Kazakh text from the Adilet legal information system (Ministry of Justice), splits it into the preamble and
96 articles with the same file names as the Russian text, writes them to конституция/2026/kk/, checks every article
against the source (N/N) and against the Russian article set, and makes one commit on top of origin/main by plumbing.
"""
import sys, re, html, hashlib, urllib.request, ssl, json

URL = 'https://old.adilet.zan.kz/kaz/docs/K2600000000'
BASE = 'конституция/2026'

def fetch(url):
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    return urllib.request.urlopen(req, timeout=90, context=ctx).read()

def clean(t):
    t = re.sub(r'<br\s*/?>', '\n', t)
    t = re.sub(r'<[^>]+>', '', t)
    return html.unescape(t).replace('\xa0', ' ').strip()

def parse(src):
    body = re.search(r'<article.*?</article>', src, re.S).group(0)
    toks = re.findall(r'<h3[^>]*>(.*?)</h3>|<p[^>]*>(.*?)</p>', body, re.S)
    pre, arts, sect, cur, mode, pend = [], [], '', None, 'pre', []
    for h, p in toks:
        if h:
            h = clean(h)
            m = re.fullmatch(r'(\d+)-бап', h)
            if m:
                if pend: sect = ' '.join(pend)
                cur = [int(m.group(1)), sect, []]
                arts.append(cur); pend = []; mode = 'art'
            else:
                pend.append(h); mode = 'head'; cur = None
        else:
            t = re.sub(r'[ \t]+', ' ', clean(p))
            if not t or t.startswith(('ЗҚАИ-ның ескертпесі', 'Осы Конституцияның күшіне ену', 'Ескертпе.')):
                continue
            if mode == 'pre': pre.append(t)
            elif cur: cur[2].append(t)
    return pre, arts

def norm(s): return re.sub(r'\s+', ' ', s).strip()

def build(src):
    pre, arts = parse(src)
    files = {}
    files[BASE + '/kk/преамбула.md'] = ('\n'.join(pre) + '\n').encode('utf8')
    for n, sect, lines in arts:
        files[BASE + '/kk/статья-%03d.md' % n] = ('%d-бап\n%s\n\nБөлім: %s\n' % (n, '\n'.join(lines), sect)).encode('utf8')
    return pre, arts, files

def main():
    repo = sys.argv[1]
    raw = fetch(URL)
    src = raw.decode('utf8')
    pre, arts, files = build(src)
    ok = 0
    for n, sect, lines in arts:
        t = files[BASE + '/kk/статья-%03d.md' % n].decode('utf8')
        body = t.split('\n\nБөлім:')[0].split('\n', 1)[1]
        ok += norm(body) == norm(' '.join(lines)) and bool(norm(body))
    print('articles %d/%d match source' % (ok, len(arts)))
    held = set(re.findall(r'статья-(\d+)\.md', git(repo, 'ls-tree', '-r', '--name-only', 'origin/main', BASE + '/').decode('utf8')))
    mine = set('%03d' % a[0] for a in arts)
    print('article set vs Russian text: only-ru', sorted(held - mine), 'only-kk', sorted(mine - held))
    assert ok == len(arts) == 96 and held == mine
    sha = hashlib.sha256(raw).hexdigest()
    files[BASE + '/kk/README.md'] = ('''# Қазақстан Республикасының Конституциясы (қазақ тілі)

Қазақ тіліндегі ресми мәтін. Конституция 2026 жылғы 15 наурызда республикалық референдумда қабылданды, 2026 жылғы 1 шілдеден бастап күшінде (94-бап).

Official Kazakh text of the Constitution as in force from 2026-07-01, the same consolidation as the Russian text in the parent folder (same file names; editorial notes left out).

Source: Adilet legal information system, Ministry of Justice of the Republic of Kazakhstan, %s
Source SHA-256: %s
Files: преамбула.md and статья-001.md to статья-096.md; the article set is identical to the Russian text.
''' % (URL, sha)).encode('utf8')
    files['tools/constitution/append.py'] = open(__file__, 'rb').read()
    msg = ('Конституция Республики Казахстан: қазақ тілі мәтіні (Kazakh text)\n\nOfficial Kazakh text of the Constitution, same consolidation as the Russian text held in %s; 96 articles and preamble, editorial notes left out.\n\n'
           'Kind: constitution\nIn-force: 2026-07-01\nSource: %s\nSource-sha256: %s\nAct-path: %s/kk\n') % (BASE, URL, sha, BASE)
    c = commit_files(repo, files, msg, 'Конституция БН', 'k2600000000@adilet.invalid', '2026-07-01T12:00:00+0500', 'kazakhstan')
    print(c)
    if '--push' in sys.argv:
        print(git(repo, 'push', 'origin', '%s:refs/heads/main' % c).decode())

if __name__ == '__main__':
    main()
