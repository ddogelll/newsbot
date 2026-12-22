# 국내·해외 증시 속보 봇 (@newspaper82)

5분마다 국내·해외 뉴스와 엔비디아 공시를 읽고, 새 속보만 골라 원문과 대조한 뒤 채널에 올립니다.

## 설치

1. GitHub에서 **Public** 저장소를 만들고 이 폴더의 파일을 모두 올립니다. `.github` 폴더도 꼭 포함합니다.
2. 텔레그램 봇을 채널 **관리자**로 추가하고 '메시지 게시' 권한을 줍니다.
3. 저장소 Settings > Secrets and variables > Actions > **Secrets**에 네 개를 넣습니다.
   - `TELEGRAM_BOT_TOKEN`: BotFather가 준 토큰
   - `TELEGRAM_CHAT_ID`: `@newspaper82` (비워 두면 config.yml의 채널로 발송)
   - `AI_API_KEY`: Google AI Studio에서 만든 키 (결제 연결 안 함)
   - `SEC_CONTACT`: 본인 이메일 (SEC가 접속자 연락처를 요구함)
4. Actions 탭 > news-watch > Run workflow에서 차례로 실행합니다.
   - `check`: 피드와 키 접속 점검
   - `dry`: 채널에 올리지 않고 로그에서 글 미리보기
   - `live`: 첫 실행은 현재 기사를 기준으로 저장만 하고, 두 번째부터 발송
5. 글이 마음에 들면 같은 메뉴의 **Variables**에 `LIVE` = `true`를 추가합니다. 이때부터 자동으로 돕니다.

멈추려면 `LIVE`를 지웁니다.

## 바꾸기 (GitHub 웹에서 바로 수정 가능)

- `config/config.yml`: 피드, 키워드, 제외어, 중요도 기준, 한 번에 올릴 건수
- `config/prompt.txt`: 무엇을 올리고 뺄지의 기준
- `state/seen.json`: 확인한 기사와 최근 발송 이력 (봇이 자동으로 고침)

`AI_API_KEY`가 없으면 사이드카·기준금리 결정 같은 좁은 규칙에 맞는 기사만 제목과 링크로 보냅니다.

## 글이 올라가는 조건

- 원문을 읽었거나, 서로 다른 매체 2곳 이상이 같은 내용을 보도했을 것
- 글의 모든 숫자가 자료에 있을 것
- 근거로 든 구절이 자료에 그대로 있을 것

하나라도 어긋나면 한 번 고쳐 쓰고, 그래도 안 되면 올리지 않습니다. 숫자가 맞아도 해석이 틀릴 수는 있습니다.

## 테스트

`pip install pytest && python -m pytest`
