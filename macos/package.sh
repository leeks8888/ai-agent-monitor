#!/bin/bash
set -eu
stage="${1:?folder containing app}"
out="${2:?destination folder}"
name="AI Agent Monitor"
app="$stage/$name.app"
codesign --verify --deep --strict "$app"
mkdir -p "$out"
ditto --norsrc --noextattr "$app" "$out/$name.app"
ditto -c -k --norsrc --noextattr --keepParent "$app" "$out/AI-Agent-Monitor-macOS.zip"
image=$(mktemp -d)
ditto --norsrc --noextattr "$app" "$image/$name.app"
ln -s /Applications "$image/Applications"
cat >"$image/설치 안내.txt" <<'END'
AI Agent Monitor 1.1.1 | macOS 14 이상 · Apple Silicon / Intel

1. AI Agent Monitor.app을 Applications(응용 프로그램) 폴더에 드래그하세요.
2. 디스크 이미지를 추출하고 응용 프로그램에서 앱을 여세요.
3. 창을 닫거나 ⌘Q를 누르면 앱에 내장된 서버도 종료됩니다.

원격 연결은 상단 모드 버튼에서 설정합니다. 원격 Mac에서는 Collector 또는 Dashboard + Collector를 켜고 창을 최소화하세요. 대시보드 Mac에서는 이미 키 인증이 가능한 SSH 별칭 또는 사용자@호스트를 등록하세요. 채팅과 파일 경로는 공유하지 않습니다.

Python, Node.js, 별도 브라우저나 API 키 설치가 필요 없습니다.
이 Mac의 현재 사용자에게 저장된 세션을 읽습니다. 다른 Mac의 기록은 포함되지 않습니다.
Antigravity 프로젝트의 에이전트 설정을 읽기 위해 macOS에서 폴더 접근을 요청할 수 있습니다.
폴더 접근을 허용하지 않으면 일부 프로젝트별 정의가 나타나지 않을 수 있습니다.

개인 배포용 로컬 서명 빌드이며 Apple 공증을 받지 않았습니다.
END
hdiutil create -quiet -fs HFS+ -format UDZO -volname "$name" -srcfolder "$image" "$out/AI-Agent-Monitor.dmg"
hdiutil verify "$out/AI-Agent-Monitor.dmg" >/dev/null
