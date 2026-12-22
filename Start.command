#!/bin/bash
cd "$(dirname "$0")" || exit 1
url=http://127.0.0.1:8765
ready() { curl --noproxy '*' -fsS --max-time 2 "$url/data" 2>/dev/null | python3 -c 'import sys,json; assert "nodes" in json.load(sys.stdin)' 2>/dev/null; }
show_monitor() { open -a "Google Chrome" "$url" || open -a Safari "$url"; }
if ready; then show_monitor; exit $?; fi
(for i in {1..30}; do if ready; then show_monitor; exit; fi; sleep .5; done; echo "서버 연결 실패") &
exec python3 monitor.py
