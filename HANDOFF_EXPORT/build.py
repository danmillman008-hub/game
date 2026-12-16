#!/usr/bin/env python3
"""Create three representations of the project handoff and package them."""
from pathlib import Path
import hashlib, html, subprocess, tempfile, zipfile
import markdown
from pypdf import PdfReader

root=Path(__file__).resolve().parents[1]
source=(root/'PROJECT_HANDOFF_FA.md').read_text(encoding='utf8')
body=markdown.markdown(source,extensions=['tables','fenced_code','sane_lists'])
page='''<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8"><style>
@page {size:A4; margin:16mm 15mm 18mm;}
body {font-family:"DejaVu Sans",sans-serif;direction:rtl;text-align:right;font-size:10pt;line-height:1.85;color:#182036;overflow-wrap:anywhere}
h1,h2,h3 {color:#302060;page-break-after:avoid;line-height:1.5} h1{font-size:19pt} h2{font-size:15pt;border-bottom:1px solid #ddd} h3{font-size:12pt}
p,li {orphans:3;widows:3} table{border-collapse:collapse;width:100%;font-size:8.3pt;table-layout:fixed} th,td{border:1px solid #bbb;padding:5px;vertical-align:top;overflow-wrap:anywhere} tr{break-inside:avoid}
code {font-family:"DejaVu Sans Mono",monospace;direction:ltr;unicode-bidi:isolate;font-size:.85em;overflow-wrap:anywhere} pre{direction:ltr;text-align:left;white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f4f7;padding:10px;break-inside:auto} blockquote {border-right:3px solid #aaa;margin-right:0;padding-right:12px;color:#333} a{color:#282172}
</style></head><body>'''+body+'</body></html>'
with tempfile.TemporaryDirectory() as d:
 p=Path(d); (p/'handoff.html').write_text(page,encoding='utf8')
 pdf=p/'PROJECT_HANDOFF_FA.pdf'
 subprocess.run(['google-chrome','--headless','--no-sandbox','--disable-gpu','--disable-dev-shm-usage','--no-pdf-header-footer',f'--print-to-pdf={pdf}',(p/'handoff.html').as_uri()],check=True,timeout=180)
 reader=PdfReader(pdf); text=''.join(page.extract_text() or '' for page in reader.pages)
 assert len(reader.pages)>2 and len(text)>10000, 'PDF unexpectedly short'
 assert 'Python' in text and 'Mimo' in text, 'PDF text verification failed'
 # The TXT preserves the Markdown characters and source exactly, so links,
 # tables and code remain usable even without a Markdown-aware reader.
 files={'PROJECT_HANDOFF_FA.md':source.encode('utf8'),'PROJECT_HANDOFF_FA.txt':source.encode('utf8'),'PROJECT_HANDOFF_FA.pdf':pdf.read_bytes()}
 out=root/'HANDOFF_EXPORT'/'Mimo_Project_Handoff_3_Formats.zip'
 with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
  for name,data in files.items():z.writestr(name,data)
 with zipfile.ZipFile(out) as z:
  assert z.testzip() is None and z.read('PROJECT_HANDOFF_FA.txt')==z.read('PROJECT_HANDOFF_FA.md')
 print('pages=',len(reader.pages),'pdf_bytes=',pdf.stat().st_size,'zip_bytes=',out.stat().st_size,'sha256=',hashlib.sha256(out.read_bytes()).hexdigest())
