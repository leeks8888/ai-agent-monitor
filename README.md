# Codex 로컬 모니터

Finder에서 Start.command를 열고 http://127.0.0.1:8765 에 접속합니다. Python 3.11 이상을 권장합니다. 터미널에서 직접 실행하려면 이 폴더에서 `python3 monitor.py`를 실행합니다. 직접 실행한 서버는 해당 터미널에서 Control+C로 종료합니다.

- 기본 트리에는 최근 메인 세션 한 개와 실행 중이거나 하위 기록이 있는 메인 세션이 표시됩니다. 전체 세션에서 과거 기록을 찾을 수 있습니다.
- 카드 선택 후 ‘이 트리만 보기’로 범위를 좁힙니다. 검토 표시를 해제하면 자동 검토를 제외합니다. Subagent 메뉴에서 일반 하위 세션을 찾을 수 있습니다.
- LIVE는 로컬 서버와의 연결 상태입니다. 약 1초마다 서버가 세션을 확인하고 브라우저도 약 1초마다 갱신합니다. Codex의 로그 기록 지연이 추가될 수 있습니다.
- 실행 중은 작업 시작 이후 종료 이벤트가 없고 최근 3분 내 기록이 있는 경우입니다. 완료는 해당 턴의 종료를 뜻하며 작업 성공을 보증하지 않습니다. 미확인은 상태 이벤트가 부족한 경우입니다. 세션 토큰은 기록에 있는 마지막 누적값입니다.
- CODEX_HOME 또는 ~/.codex 아래 sessions의 JSONL과 state_5.sqlite의 제목 및 부모 정보를 읽습니다. 동일 ID는 마지막 기록이 가장 최근인 파일을 사용합니다. 보관 폴더는 제외합니다. Codex 내부 파일 형식에 따라 일부 정보가 빠질 수 있습니다.
- 로컬 전용이며 별도 인증이 없습니다. 같은 Mac에서 세션 제목, 경로, 도구 이름 등 메타데이터를 볼 수 있으므로 포트를 외부로 공유하지 마세요. 기본 목록과 활동 API에는 대화 본문과 명령 출력이 없습니다. 채팅 뷰어의 별도 조회 기능은 아래 설명을 참고하세요. 제목에는 요청 일부가 들어갈 수 있습니다.
- 아이콘은 로컬 Lucide 번들을 사용합니다. 라이선스는 LICENSE에 있습니다.

활동 기록에서 날짜별로 24시간 차트를 확인할 수 있습니다. 막대를 누르면 해당 시간의 기록만 보입니다. 집계 대상은 작업 시작·완료·중단·실패, 도구 호출 및 응답, 모델 응답 메시지, 패치 적용 이벤트입니다. 같은 세션의 분할 로그는 시각과 이벤트명 기준으로 중복을 제거하며, 상속 시작 위치가 명시된 자식 로그는 부모의 이전 이력을 건너뜁니다.

## Claude 통합

상단 제품 필터에서 Codex, Claude, Hermes, Antigravity를 선택합니다. [Claude](http://127.0.0.1:8765/#claude)는 Code CLI, Desktop Code, Cowork를 합산합니다. 실행 환경 필터로 범위를 좁히거나 활동 기록에서 실행 환경별 분류를 선택할 수 있습니다. 사용 통계에는 환경별 세션, 활동, 도구 호출, 기록된 토큰이 표시됩니다. 숫자는 현재 로컬에 남은 세션 수이며 ▶ 표시는 최근 실행 추정치입니다. 일반 Claude 채팅과 클라우드 전용 기록은 수집하지 않습니다.

- Claude Code는 ~/.claude/projects 아래 세션 및 subagents/agent-*.jsonl을 읽습니다. CLAUDE_CONFIG_DIR 설정을 지원합니다.
- Desktop Code는 ~/Library/Application Support/Claude/claude-code-sessions 아래 local_*.json의 cliSessionId 또는 로그의 claude-desktop 표기로 식별합니다. 같은 ID의 CLI 로그는 한 번만 표시합니다. 메타데이터만 남은 경우 활동 내역이 없을 수 있습니다.
- Cowork는 같은 앱 폴더의 local-agent-mode-sessions 아래 local_*.json 및 대응하는 audit.jsonl을 사용합니다. 내부 복제 로그는 합산하지 않습니다.
- Claude Code의 end_turn 등 턴 종료 신호와 Cowork의 result를 기준으로 완료를 표시합니다. 도구 호출·사용자 요청은 실행 중으로 추정하며 3분간 새 이벤트가 없으면 갱신 지연입니다. 실제 프로세스 수, 유휴 시간, 실행 시간과 다를 수 있습니다.
- 활동 기록에서 제품별 또는 역할별로 분리하고, 사용 통계에서는 날짜 셀을 눌러 해당 날짜로 이동할 수 있습니다. 일·주·월 막대는 현재 기간을 포함한 최근 12개 기간입니다. 주 시작은 월요일입니다.
- 활동량은 이벤트 개수입니다. 도구 순위는 호출 횟수, 프로젝트 순위는 폴더명별 이벤트 수입니다. 캐시 읽기 토큰은 토큰 합계에 포함됩니다. Claude는 메시지 ID별 입력, 출력, 캐시 읽기, 캐시 생성 필드의 최댓값을 각각 한 번만 더합니다. Codex는 세션 마지막 누적 토큰과 마지막 모델을 사용합니다. 제품별 기록 차이가 있어 요금 산정에는 적합하지 않습니다.
- 기본 목록과 활동 API에는 세션 제목, 프로젝트 이름, 모델, 도구 이름, 활동 시각 등 메타데이터만 보냅니다. 원문 메시지와 도구 입력·출력은 보내지 않습니다. 일부 세션 제목은 요청 일부를 포함할 수 있습니다.

- 통합 Cowork에서는 ~/Library/Logs/Claude/main.log의 폴더 연결과 로컬 셸 호출 시각만 집계합니다. 도구 기록 상태는 클라우드 턴의 성공이나 종료를 의미하지 않습니다. 로그 순환 시 이전 연결 기록은 사라질 수 있습니다. Claude Code의 API 인증 오류는 실패로 표시됩니다.

## LIVE AGENTS

모든 메뉴에서 실행 중 카드와 최근 이벤트 수를 확인할 수 있습니다. 매초 이동하는 30개 막대는 각각 2초 동안의 이벤트 수를 나타냅니다. 막대 높이는 세션별 최대치 기준입니다. 상단 카드 선택 시 해당 트리와 상세 정보로 이동합니다.

- 탭 숫자는 전체 제품의 실행 추정치입니다. 상단에 두 숫자가 보이면 제품·트리·자동 검토 설정을 적용한 개수 / 전체 실행 개수입니다. 검색은 아래 본문에만 적용됩니다.
- 실행 중 우선은 트리와 세션 목록에서 사용합니다. 실행 중만 필터는 트리의 상위 경로를 남깁니다. 완료된 세션은 전체 세션에서 다시 확인할 수 있습니다.
- 애니메이션은 시스템의 동작 줄이기 설정을 따릅니다. 상태는 로컬 로그 기준이며 3분 이상 기록이 없는 작업과 통합 Cowork의 도구 기록은 실행 수에서 제외합니다.

## Hermes Agent

http://127.0.0.1:8765/#hermes 에서 프로필과 실행 환경을 선택합니다. 활동 기록의 ‘실행 환경별’ 분류는 일별 30일, 시간별 24시간, 분별 60분과 날짜 조회에 적용됩니다. 사용 통계는 선택한 범위의 전체 기간을 집계합니다.

- Hermes 1.0.8에서 확인한 HERMES_HOME(기본 ~/.hermes)의 state.db 및 profiles/*/state.db를 읽기 전용으로 조회합니다. 별도 설치, 플러그인, Hermes 설정 변경은 필요하지 않습니다. 활동 통계에는 대화와 명령 인수가 포함되지 않습니다. 세션 제목과 프로젝트 폴더명은 표시됩니다.
- CLI, CLI · One-shot, Desktop, Web UI, TUI, Cron, Mattermost, Local 등 실제 발견된 환경만 표시합니다. source가 subagent인 세션은 parent_session_id로 연결하고 최상위 부모의 환경에 포함합니다. 숨김 세션은 제외합니다.
- 세션 종료 사유와 메시지 유형으로 상태를 추정합니다. 세션 완료는 작업 결과의 정확성을 보장하지 않습니다. 도구 위임 오류는 활동에 따로 표시하며 기록이 3분간 없으면 갱신 지연으로 분류합니다.
- 이벤트는 시각이 기록된 사용자 요청, 모델 응답, 도구 호출 및 결과, 세션 종료입니다. 도구 호출은 세션별 호출 ID로 중복 제거합니다. 토큰은 입력·출력과 캐시 읽기·쓰기를 더하고 추론 토큰은 별도 표시합니다. 모델은 세션 기준입니다. 예상 비용은 DB에 금액이 기록된 세션만 합산하며 청구 금액과 다를 수 있습니다.

## Google Antigravity

[Antigravity 보기](http://127.0.0.1:8765/#antigravity)에서 Desktop, IDE, CLI를 선택합니다. 활동 기록의 실행 환경별 분류와 사용 통계에 같은 범위가 적용됩니다.

- ~/.gemini 아래 antigravity, antigravity-ide, antigravity-cli의 conversation_summaries.db 및 brain/*/.system_generated/logs/transcript.jsonl을 읽습니다. 동일 대화 ID는 한 번만 표시하며 실제 상세 로그가 저장된 환경을 우선합니다. 브라우저 프로필, 인증 파일, 백업, 바이너리 대화 파일은 사용하지 않습니다.
- 대화 요약에서 부모 ID가 확인되면 Subagent 트리에 연결합니다. 요약만 있는 세션은 세션 목록에는 표시하지만 시간대별 이벤트와 토큰을 추정하지 않습니다. 상세 로그의 단계별 이벤트를 세며 한 단계의 도구 호출 여러 개는 각 호출을 따로 셉니다.
- 실행 중과 종료 상태는 앱의 실행 상태 및 최근 기록으로 추정합니다. IDLE은 실행 종료를 뜻하며 결과가 올바르다는 의미는 아닙니다. 개별 단계의 오류 이후에도 자동 재시도 중이면 실행 중으로 보일 수 있습니다. 새 기록 없이 3분이 지나면 갱신 지연으로 표시됩니다.
- 토큰 통계는 상세 로그에 기재된 입력, 출력, 캐시 읽기 값의 합계입니다. 기록이 있는 세션과 모델만 집계합니다. 사용 요금이나 할당량으로 해석하지 마세요. 통계 API는 대화 본문, 추론 텍스트와 도구 인수를 반환하지 않습니다.

### Codex 실행 환경

[Codex 화면](http://127.0.0.1:8765/#codex)에서 Desktop, CLI, IDE를 선택합니다. 활동 기록의 분류를 ‘실행 환경별’로 바꾸면 환경별 활동을 비교할 수 있습니다. 사용 통계의 실행 환경별 사용량 표는 세션 수, 실행 중인 수, 메인, Subagent, 자동 검토, 도구 호출, 토큰과 모델별 토큰을 보여 줍니다.

세션 생성 시점의 로컬 메타데이터를 사용합니다. Desktop도 vscode로 기록될 수 있어 Desktop 앱 식별자를 먼저 확인합니다. CLI는 exec 또는 cli, IDE는 VS Code 등의 출처를 확인합니다. 하위 세션과 자동 검토는 확인 가능한 최상위 세션의 환경을 따릅니다. 판별할 수 없으면 미확인으로 표시합니다. 같은 세션을 다른 앱에서 이어 간 경우 개별 활동을 앱별로 분리하지 않습니다.

## 채팅 내용 보기

세션이나 Subagent를 선택하고 우측 상세 정보에서 **채팅 내용 보기**를 누릅니다. 세션 ID 복사 버튼은 그대로 사용할 수 있습니다. 상단에서 부모 또는 하위 세션으로 이동하고 메시지를 검색할 수 있습니다. 검색은 마스킹된 메시지와 도구 이름을 대상으로 하며 전체 복사는 검색과 무관하게 현재 세션 전체를 복사합니다. Esc로 닫습니다.

- 열려 있는 동안 약 2초마다 변경을 확인합니다. 기록 시각이 없으면 시각 미기록으로 표시합니다. 도구는 이름과 시각만 표시합니다. Claude의 SubagentHandback에서 부모에게 반환된 답변은 메시지로 표시합니다.
- Codex는 부모에게서 상속한 이력의 경계가 있으면 그 이전 기록을 건너뜁니다. Claude Code와 Desktop Code는 로컬 JSONL, Cowork는 로컬 audit 기록, Hermes는 읽기 전용 SQLite, Antigravity는 상세 transcript를 사용합니다. 원격 연결 또는 요약만 있는 경우 본문과 하위 대화를 복원할 수 없습니다.
- 채팅 본문은 목록에 포함되지 않습니다. 같은 출처의 뷰어가 요청한 세션만 POST /chat에서 조회합니다. 세션 ID는 서버가 수집한 목록에서 확인하며 파일 경로를 입력받지 않습니다. 응답은 no-store이고 대화 사본을 저장하지 않습니다. 마크다운은 로컬 markdown-it으로 표시하며 외부 이미지, 링크와 원문 HTML을 비활성화합니다.
- API 키, 비밀번호, 인증 헤더와 개인 키 등 알려진 패턴을 서버에서 가립니다. 자동 마스킹은 누락이나 오탐이 있을 수 있습니다. 복사한 텍스트는 시스템 클립보드에 남습니다. 같은 Mac의 다른 로컬 프로그램까지 차단하는 인증 기능은 없으므로 포트를 공유하지 마세요.
- 단위 테스트는 저장소에서 `python3 -m unittest test_chat`으로 실행합니다.

## 사용자 정의 Subagent

Subagent 화면은 Codex의 `$CODEX_HOME/agents/*.toml`과 Claude의 `$CLAUDE_CONFIG_DIR/agents/*.md`를 자동으로 다시 읽습니다. 기본 위치는 각각 `~/.codex/agents`, `~/.claude/agents`입니다. Claude 설정은 Markdown 앞부분의 name과 description을 사용합니다. 프로젝트별 설정은 포함하지 않습니다.

새로고침 버튼으로 등록 목록을 즉시 갱신할 수 있습니다. 카드를 선택하면 제품과 역할이 일치하는 실행 기록만 표시됩니다. Claude는 실행 기록 옆의 `agent-*.meta.json`에 기록된 agentType을 사용합니다. 역할 정보가 없는 기록은 특정 카드에 연결하지 않습니다.

### Hermes와 Antigravity 에이전트 정의

- Hermes는 `$HERMES_HOME`(기본 `~/.hermes`)과 `profiles/*`에서 profile.yaml, config.yaml 또는 state.db가 있는 프로필을 찾습니다. 프로필 카드는 해당 프로필의 **메인과 Subagent**를 함께 보여 줍니다. 선택을 해제하면 일반 Subagent 목록으로 돌아갑니다.
- Antigravity는 `~/.gemini/config/agents`, `~/.gemini/config/plugins/*/agents`, 로컬 프로젝트 설정에 등록된 폴더의 `.agents/agents`에서 `이름.md`와 `이름/agent.md`를 읽습니다. 플러그인 패키지 중 실제 에이전트 정의가 있는 항목만 표시합니다. 등록 표시는 정의 파일을 찾았다는 의미이며 실행 권한이나 활성화 여부를 보증하지 않습니다.
- Antigravity 실행 기록은 로컬 세션의 agent_name과 워크스페이스로 연결합니다. 프로젝트 정의를 우선하며 같은 우선순위에서 출처가 불명확하면 특정 카드에 연결하지 않습니다. 세션에서만 만든 일시적 역할은 일반 실행 이력에만 표시됩니다.

## macOS 독립 실행 앱

macOS 14 이상에서 [DMG](releases/macos/AI-Agent-Monitor.dmg)를 열고 AI Agent Monitor를 응용 프로그램 폴더로 드래그합니다. [ZIP](releases/macos/AI-Agent-Monitor-macOS.zip)을 풀어도 같은 앱을 사용할 수 있습니다. Apple Silicon과 Intel을 지원하며 Python이 내장되어 있습니다. 로컬 서명만 적용한 빌드로 Apple 공증을 받지 않아 다른 Mac에서 실행이 차단될 수 있습니다.

앱은 현재 Mac의 사용자 세션을 읽습니다. 창을 닫으면 내장 서버도 종료됩니다. 배포 파일은 저장소 루트에서 다음 명령으로 검증합니다.

```bash
(cd releases/macos && shasum -a 256 -c SHA256SUMS)
```

### 개발자용 빌드

Xcode Command Line Tools와 python.org의 Universal 2 Python 3.14를 설치한 Mac에서 저장소 루트를 기준으로 실행합니다.

```bash
build="$(mktemp -d)"
/Library/Frameworks/Python.framework/Versions/3.14/bin/python3 -m venv "$build/env"
source "$build/env/bin/activate"
python -m pip install pyinstaller==6.20.0
bash macos/freeze.sh "$build"
mkdir "$build/stage"
bash macos/assemble.sh "$build" "$build/stage"
bash macos/package.sh "$build/stage" "$build/release"
"$build/release/AI Agent Monitor.app/Contents/MacOS/Monitor" --smoke-test
open "$build/release"
```
