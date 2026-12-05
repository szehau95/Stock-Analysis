"""Export every table in the original PDF to JSON, for data.py to parse.

Usage: python3 extract_tables.py original.pdf tables_raw.json
Needs pdfplumber (pip install pdfplumber).
"""
import json
import sys

import pdfplumber

src, dst = sys.argv[1], sys.argv[2]
out = []
with pdfplumber.open(src) as pdf:
    for i, page in enumerate(pdf.pages):
        for t in page.find_tables():
            out.append({'page': i + 1, 'bbox': t.bbox, 'rows': t.extract()})
json.dump(out, open(dst, 'w'), ensure_ascii=False, indent=1)
print(len(out), 'tables')
for t in out:
    head = ' | '.join((c or '').replace('\n', ' ')[:18] for c in t['rows'][0])
    print(t['page'], len(t['rows']), 'rows x', len(t['rows'][0]), 'cols |', head)
