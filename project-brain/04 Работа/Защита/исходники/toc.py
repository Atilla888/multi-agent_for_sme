import json, subprocess, sys, re
pdf = sys.argv[1]
n = int(re.search(r'Pages:\s+(\d+)', subprocess.run(['pdfinfo', pdf], capture_output=True, text=True).stdout).group(1))
pages = [subprocess.run(['pdftotext', '-f', str(i), '-l', str(i), '-layout', pdf, '-'], capture_output=True, text=True).stdout for i in range(1, n+1)]
norm = lambda s: re.sub(r'\s+', ' ', s).strip().lower()
pn = [norm(p) for p in pages]
# skip front matter up to the CONTENTS pages
start = next(i for i, p in enumerate(pn) if p.startswith('contents')) 
# find the first page after contents (contents may span 2 pages): find 'normative references' heading page
entries = json.load(open('toc_entries.json'))
res = {}; cur = start + 1
for e in entries:
    key = norm(e['find'])[:45]
    for i in range(cur, n):
        # heading must start a line
        lines = [norm(l) for l in pages[i].split('\n')]
        if any(l.startswith(key[:30]) for l in lines) and key in pn[i] or any(l.startswith(key) for l in lines):
            res[e['text']] = i + 1; cur = i; break
    else:
        print('NOT FOUND', e['text'])
json.dump(res, open('toc.json', 'w'), ensure_ascii=False, indent=1)
json.dump({'pages': n}, open('counts.json', 'w'))
print(n, len(res), 'of', len(entries))
