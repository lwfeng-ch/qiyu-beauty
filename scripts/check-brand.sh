#!/usr/bin/env bash
# 旧品牌全仓扫描门禁：除本讨论纪要外，文本与文件名均不得出现旧品牌字面。
set -euo pipefail
cd "$(dirname "$0")/.."
ALLOW='./devhub/ideas/IDEA-20261229-01-美业合并与品牌重塑/idea-info.md'
PAT=$(node -e "const d=s=>Buffer.from(s,'base64').toString('utf8');process.stdout.write([d('5pyJ6KeJ'),d('eW91anVl'),d('WUpCZWF1dHk='),d('6Iqx5bqP'),d('aHVheHU=')].join('|'))")
hits=$(grep -rIniE "$PAT" . --exclude-dir=node_modules --exclude-dir=.git --exclude-dir=__pycache__ --exclude-dir=dist --exclude-dir=runtime 2>/dev/null | grep -v "^$ALLOW:" || true)
if [ -n "$hits" ]; then echo '旧品牌命中（文本）：'; echo "$hits"; exit 1; fi
namehits=$(find . -not -path './.git/*' -not -path './node_modules/*' -print | grep -iE "$PAT" | grep -v "^$ALLOW$" || true)
if [ -n "$namehits" ]; then echo '旧品牌命中（文件名）：'; echo "$namehits"; exit 1; fi
echo '旧品牌扫描通过：0 命中（豁免仅 ./devhub/ideas/IDEA-20261229-01-美业合并与品牌重塑/idea-info.md）'
