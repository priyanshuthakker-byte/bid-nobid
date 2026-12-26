#!/bin/sh
# builds bundle.js from app.js + v2..vN (order as listed)
cd "$(dirname "$0")"
FILES="app.js $(ls v*.js | sed 's/v//;s/\.js//' | sort -n | sed 's/^/v/;s/$/.js/')"
: > _bundle.js
for f in $FILES; do printf '\n/* ---- %s ---- */\n' "$f" >> _bundle.js; cat "$f" >> _bundle.js; printf '\n;\n' >> _bundle.js; done
/tmp/ocr/node_modules/.bin/esbuild _bundle.js --minify-whitespace --minify-syntax --charset=utf8 --log-level=warning --outfile=bundle.js && rm _bundle.js
echo "$FILES"
