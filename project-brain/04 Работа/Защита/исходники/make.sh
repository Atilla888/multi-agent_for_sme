set -e
cd /home/user/work
export NODE_PATH=/opt/node22/lib/node_modules
for pass in 1 2 3; do
  node build.js out/note.docx toc.json counts.json >/dev/null
  (cd out && soffice --headless --convert-to pdf note.docx >/dev/null 2>&1)
  python3 toc.py out/note.pdf
done
