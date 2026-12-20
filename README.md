# 네이버 블로그 운영 도구

[승훈's 놀이터](https://blog.naver.com/s2h3556)의 기사 작성기, 기사 선정 기준, 일별 통계 분석, 예약 작업 예시와 Codex 스킬 5개를 담았습니다. 2026년 12월 21일 기준입니다.

## 다른 기기에서 그대로 세팅하기

새 기기의 파일과 앱을 사용할 수 있는 Codex에 한 줄만 보내세요.

```text
https://github.com/s2h3556-cpu/naver-blog 기존 PC처럼 그대로 세팅해 줘.
```

**Codex 실행 지침** — 사용자가 이 저장소대로 세팅해 달라고 하면 아래 요청을 적용합니다. 저장소 전체를 내려받고 루트의 [AGENTS.md](AGENTS.md)에서 **새 기기 설정 요청** 절차를 실행하세요. Windows에서는 [`setup.cmd --device`](setup.cmd)로 로컬 설치와 전체 테스트를 진행한 다음 [예약과 기기 연결](예약/README.md)을 점검하세요.

> 기존 PC와 같은 블로그 운영 환경을 준비해 줘. 필요한 프로그램과 패키지, 스킬 5개를 설치하고 기사 작성 방식, 발행 규칙, 통계 분석, 재방문 전략과 저장된 설정을 적용해 줘.
>
> 바탕화면에 ‘블로그 설정 확인’ 바로가기를 만들어 줘. PC 자동 발행, 웹 초안, 아침 보고 예약과 서로이웃 자동화는 기존 작업과 중복되지 않게 복원해 줘. 실제 자동 발행과 이웃 신청은 내가 따로 요청할 때만 활성화해 줘. 전체 테스트를 실행하고 완료한 항목과 연결이 필요한 항목을 알려 줘.

주소만으로 공개된 설정과 도구를 설치할 수 있습니다. 기존 발행 기록까지 옮기려면 보관 중인 개인용 `naver-local-*.zip`을 함께 제공하세요. 네이버 로그인, 개인 통계와 계정별 예약 연결은 저장소에 포함되지 않습니다.

## 직접 설치할 때

1. [프로젝트 ZIP 다운로드](https://github.com/s2h3556-cpu/naver-blog/archive/refs/heads/main.zip) 후 압축을 풉니다. Git 사용자라면 `git clone https://github.com/s2h3556-cpu/naver-blog.git`으로 가져옵니다.
2. 별도로 보관한 `naver-local-*.zip`이 있으면 **처음 설치하기 전** 프로젝트 폴더에 풉니다. 기존 DB와 연결 파일은 덮어쓰지 마세요. 이 파일 없이도 글 작성과 분석을 시작할 수 있습니다.
3. Windows에서 Python 3.11 이상(Tcl/Tk 포함)을 설치하고 `setup.cmd`를 실행합니다. 바로가기 생성과 전체 테스트까지 하려면 PowerShell에서 `.\setup.cmd --device`를 실행합니다. 처음에는 패키지 설치에 인터넷이 필요합니다. 설치 후 `blog.cmd`에서 설정·작성기·분석을 엽니다.
4. Codex에서 이 폴더를 프로젝트로 열고 새 채팅을 시작합니다. [AGENTS.md](AGENTS.md)가 운영 기준입니다. 앱이 스킬을 아직 인식하지 못하면 아래 스킬 파일을 직접 읽도록 요청하세요.

> 새 PC의 발행은 처음에 꺼져 있습니다. 기존 기기와 작업 잠금이 공유되지 않습니다. 발행 담당 PC 한 대에서만 기존 발행 기록과 최신 네이버 글을 대조한 뒤 설정 창의 **네이버 발행 허용**을 켜세요. 설치 프로그램은 로그인이나 예약 등록을 하지 않습니다.

## 글 작성과 분석

| 할 일 | 여는 파일 | 용도 |
|---|---|---|
| 직접 작성 | [기사작성기.html](기사작성기.html) | 내려받은 파일을 브라우저에서 열어 편집하고 원고 JSON을 저장합니다. |
| 외신 작성 | [원문 불러오기.pyw](원문%20불러오기.pyw) | 공개 기사 URL에서 출처·사진 후보를 찾습니다. 사실과 사용 조건을 별도로 확인합니다. |
| 발행 전 점검 | [외신 발행 절차](외신%20발행%20절차.md) | 중복·출처·대진·서식·태그를 점검하고 한 채팅에서 한 편만 처리합니다. |
| 실적 확인 | [일별 분석 절차](일별%20분석%20절차.md) | 전날 순방문자·사용 시간·인기 글·유입어·광고 실적을 확인합니다. 누락값은 비워 둡니다. |
| 기사 선정 | [재방문 운영전략](재방문%20운영전략.md) | 경기와 공식 속보를 우선하고 시급성·관심이 비슷한 후보에만 전날 반응을 반영합니다. |
| 디자인 | [index.html](index.html) · [기사수정안](기사수정안.md) | PC·모바일 시안, 표본 비교와 제목·문단 수정 예시를 봅니다. |
| 예약·이전 | [예약과 기기 연결](예약/README.md) | PC 발행, 웹 초안, 아침 보고와 기기별 연결 항목을 확인합니다. |
| 서로이웃 | [사용법](서로이웃%20사용법.md) | 초안·중복·신청 상태와 로그인 후 실행 조건을 확인합니다. |

[실제 발행 사례](https://blog.naver.com/s2h3556/224524021982)와 [작성 예시](examples/son/기사.json)를 대조할 수 있습니다. 예시에 포함된 [도표 코드](examples/son/charts.py)는 같은 폴더의 경기별 자료와 Noto Sans KR 가변 글꼴을 씁니다. 다른 위치의 글꼴을 쓰려면 `NOTO_SANS_KR`에 파일 경로를 지정하세요. 예시는 재발행하지 않습니다.

### 현재 설정

[저장 당시 설정](templates/블로그%20운영%20설정.json)에서 새 PC용 설정을 만듭니다. 첫 설치에서는 발행을 꺼 두고 재설치 시 기존 값과 실적 파일을 유지합니다. 설치 후에는 **블로그 설정 확인**에서 저장한 값이 우선합니다.

- 검색 간격 15분, 발행 간격 30분, 동순위면 웹 원고 우선
- 관심 구단은 맨유·레알 마드리드·바르셀로나·아틀레티코 마드리드, 관심 선수는 손흥민·이강인·김민재·이재성
- 기획 10편 중 한국 선수 경기 분석 5편, 축구 해설 3편, 해외 인물 2편을 시험합니다. 속보는 별도로 판단합니다.
- 이미지 수는 글당 3장과 본문 450자당 한 장을 올림 계산한 값 중 큰 쪽입니다. 첫 사진은 250자 이내, 연속 본문은 550자 이내, 태그는 최대 30개입니다.
- 본문은 나눔고딕 19px·행간 180%, 소제목은 굵은 남색 24px입니다. 문단과 소제목 사이에 한 줄을 비웁니다.
- 4주 목표 기간은 2026년 12월 21일~2027년 1월 17일입니다. 하루 순방문자 500명, 4주차 평균 사용 시간 100초를 목표로 합니다. 비교 스킬의 장기 기준은 따로 관리합니다.

## 스킬

| 스킬 | 주요 기능 |
|---|---|
| [naver-news-writing](skills/naver-news-writing/SKILL.md) | 기사체·원문 검증·사진·경기 영상·작성기 |
| [naver-blog-stats](skills/naver-blog-stats/SKILL.md) | 지표 정의·통계 검산·기간 비교 |
| [naver-blog-benchmark](skills/naver-blog-benchmark/SKILL.md) | 동종 블로그의 첫 화면과 글 이동 비교 |
| [naver-blog-design](skills/naver-blog-design/SKILL.md) | 메뉴·타이틀·가독성 점검 |
| [naver-mutual-neighbors](skills/naver-mutual-neighbors/SKILL.md) | 이웃 관리·신청 문구·중복 확인 |

원본은 `skills/`에 있습니다. 설치 프로그램은 이 프로젝트의 `.agents/skills/`에 스킬을 복사합니다. 전역 스킬은 변경하지 않습니다. 기존 파일과 내용이 다르면 경로를 표시하고 보존합니다. 원본 출처와 라이선스는 각 스킬 폴더를 참고하세요.

## 터미널에서 점검

Windows PowerShell에서 설치 후 아래 명령으로 확인합니다. 전체 테스트는 Chrome과 Tk가 필요합니다. 브라우저 테스트는 별도 프로필에서 모의 화면을 사용합니다.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 newsroom.py settings
.\.venv\Scripts\python.exe -B -X utf8 newsroom.py plan
.\.venv\Scripts\python.exe -B -X utf8 daily_review.py status
.\.venv\Scripts\python.exe -B -X utf8 newsroom.py check examples/son/기사.json
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests
```

macOS·Linux에서는 Python 3.11 이상 환경에서 아래 명령으로 파일을 준비합니다. Windows 로그인 연동은 Windows 전용입니다.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B -X utf8 setup_blog.py
.venv/bin/python -B -X utf8 newsroom.py settings
```

## 비공개 자료

공개 저장소에는 입력 양식과 공개 글 예시를 담았습니다. 개인 통계, 검색 기록, 광고 수입, 작업 중인 원고, 이웃 원장, 로그인·인증 정보는 포함하지 않습니다. 로컬 설정과 작업 결과는 자동 동기화되지 않습니다. `templates/`의 양식에 실적을 입력하지 말고 설치 시 루트에 생성한 개인 파일을 사용하세요.
