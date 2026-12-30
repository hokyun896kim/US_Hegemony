---
name: 헤게모니 트리
description: 공시 실적으로 주도 산업과 종목을 좁혀 가는 계기판 (한국판 index.html · 미국판 us.html)
colors:
  blue: "#3182F6"
  blue-fill: "#0F6DF5"
  blue-text: "#1B64DA"
  blue-weak: "#E8F3FF"
  blue-weak2: "#C9E2FF"
  red-fill: "#F04452"
  red-text: "#D22030"
  red-weak: "#FFEEEE"
  green-fill: "#03B26C"
  green-text: "#02804E"
  green-weak: "#EAF8F1"
  orange-fill: "#FE9800"
  orange-text: "#A16000"
  orange-weak: "#FFF3E0"
  yellow-weak: "#FFF9E7"
  yellow-text: "#7A5800"
  page: "#F2F4F6"
  card: "#FFFFFF"
  tile: "#F9FAFB"
  hair: "#E5E8EB"
  text-1: "#191F28"
  text-2: "#4E5968"
  text-3: "#66717E"
  page-dark: "#101013"
  card-dark: "#1C1C22"
  tile-dark: "#26262D"
  text-1-dark: "#F2F2F5"
typography:
  display:
    fontFamily: "Pretendard Variable, Pretendard, -apple-system, Apple SD Gothic Neo, Malgun Gothic, system-ui, sans-serif"
    fontSize: "26px"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "-0.02em"
  headline:
    fontFamily: "Pretendard Variable, Pretendard, -apple-system, Apple SD Gothic Neo, Malgun Gothic, system-ui, sans-serif"
    fontSize: "20px"
    fontWeight: 700
    lineHeight: 1.4
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Pretendard Variable, Pretendard, -apple-system, Apple SD Gothic Neo, Malgun Gothic, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 700
    lineHeight: 1.4
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Pretendard Variable, Pretendard, -apple-system, Apple SD Gothic Neo, Malgun Gothic, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: "-0.01em"
  label:
    fontFamily: "Pretendard Variable, Pretendard, -apple-system, Apple SD Gothic Neo, Malgun Gothic, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 600
    lineHeight: 1.4
    letterSpacing: "0em"
  number:
    fontFamily: "Pretendard Variable, Pretendard, -apple-system, Apple SD Gothic Neo, Malgun Gothic, system-ui, sans-serif"
    fontSize: "22px"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "-0.02em"
    fontFeature: "tnum"
rounded:
  badge: "6px"
  chip: "8px"
  input: "12px"
  button: "14px"
  tile: "16px"
  card: "24px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "20px"
  section: "24px"
components:
  card:
    backgroundColor: "{colors.card}"
    textColor: "{colors.text-1}"
    rounded: "{rounded.card}"
    padding: "22px 20px"
  tile:
    backgroundColor: "{colors.tile}"
    textColor: "{colors.text-2}"
    rounded: "{rounded.tile}"
    padding: "14px 16px"
  button-primary:
    backgroundColor: "{colors.blue-fill}"
    textColor: "#FFFFFF"
    rounded: "{rounded.button}"
    height: "52px"
    padding: "0 20px"
  button-primary-active:
    backgroundColor: "{colors.blue-text}"
  button-weak:
    backgroundColor: "{colors.blue-weak}"
    textColor: "{colors.blue-text}"
    rounded: "{rounded.button}"
    height: "48px"
  button-chip:
    backgroundColor: "{colors.page}"
    textColor: "{colors.text-2}"
    rounded: "{rounded.chip}"
    padding: "5px 10px"
  badge:
    backgroundColor: "{colors.page}"
    textColor: "{colors.text-2}"
    rounded: "{rounded.badge}"
    padding: "1px 6px"
  badge-strong:
    backgroundColor: "{colors.blue-weak}"
    textColor: "{colors.blue-text}"
  badge-caution:
    backgroundColor: "{colors.orange-weak}"
    textColor: "{colors.orange-text}"
  badge-negative:
    backgroundColor: "{colors.red-weak}"
    textColor: "{colors.red-text}"
  input:
    backgroundColor: "{colors.page}"
    textColor: "{colors.text-1}"
    rounded: "{rounded.input}"
    height: "48px"
    padding: "0 16px"
  tab:
    textColor: "{colors.text-3}"
    padding: "12px 8px 10px"
  tab-active:
    textColor: "{colors.text-1}"
---

# Design System: 헤게모니 트리

## Overview

**Creative North Star: "조용한 계기판"**

이 화면은 숫자를 읽고 판단하는 도구입니다. 장을 보기 전후에 아이폰 홈 화면 웹앱으로 열어, 어떤 산업과 종목을 더 들여다볼지 좁히는 데 씁니다. 그래서 화면이 말을 걸지 않습니다. 회색 바탕 위에 흰 카드를 놓고, 선 대신 면과 여백으로 구역을 가르며, 위계는 색이 아니라 글자의 굵기와 크기로 만듭니다. 토스(토스증권)의 문법을 그대로 따릅니다.

색은 뜻이 있을 때만 씁니다. 빨강과 파랑은 가격·증감의 방향(오름 빨강, 내림 파랑)에만 쓰고, 파랑 면은 "지금 눌러야 할 것"과 "지금 선택된 것"에만 씁니다. 근거의 한계("우위는 작아요", "검증되지 않았어요")는 장식 없이 본문 굵기로 적고, 접히는 안내 안으로 숨기지 않습니다.

한국판(`index.html`)과 미국판(`us.html`)은 같은 스타일을 글자 그대로 공유합니다. 한쪽을 고치면 다른 쪽도 같이 고칩니다. 토큰의 원본은 두 파일의 `:root` 이고, 이 문서의 값은 그 사본입니다.

**Key Characteristics:**
- 회색 바탕 + 흰 카드 + 옅은 회색 타일, 세 겹의 면으로 깊이를 만든다
- 글꼴은 Pretendard 하나, 숫자는 등폭(tabular-nums)
- 모바일 먼저: 390px 폭에서 가로 스크롤 없이 읽힌다(넓은 표만 표 안에서 민다)
- 라이트·다크 둘 다 지원하고, 글자색은 전부 WCAG AA(4.5:1) 이상
- 아이콘은 직접 그린 선 아이콘 한 벌, 제목에는 이모지를 쓰지 않는다

## Colors

토스 팔레트를 쓰되, 원색은 면·선·막대에만 쓰고 글자에는 같은 색상의 더 진한 단계를 씁니다.

### Primary
- **토스 블루** (`blue`): 막대, 입력칸 초점 테두리, 키보드 초점 고리. 글자에는 쓰지 않습니다(흰 바탕 대비 3.7:1).
- **채움 블루** (`blue-fill`): 큰 버튼의 면. 흰 글자와 4.64:1.
- **글자 블루** (`blue-text`): 파란 글자, 링크, 내림(하락) 숫자.
- **옅은 블루** (`blue-weak`, `blue-weak2`): 보조 버튼, 선택된 타일, "강함" 배지의 바탕. 두 번째 단계는 눌렀을 때와 글자 선택 영역.

### Secondary
- **상승 레드** (`red-fill`, `red-text`, `red-weak`): 오름(상승) 숫자, 논제가 깨진 종목, 위험 배지.
- **확인 그린** (`green-fill`, `green-text`, `green-weak`): 양호 배지, 복사 완료 같은 성공 상태.
- **주의 오렌지** (`orange-fill`, `orange-text`, `orange-weak`): 흑자전환·2차 자료·저유동 같은 "한 번 더 확인" 표시, 다가오는 실적.
- **알림 옐로** (`yellow-weak`, `yellow-text`): "알아두세요" 안내 상자.

### Neutral
- **바탕** (`page`): 페이지 배경, 그리고 타일 안의 칩·배지·입력칸 바탕.
- **카드** (`card`): 섹션 카드.
- **타일** (`tile`): 카드 안에서 한 묶음을 감싸는 면.
- **실선** (`hair`): 표의 행 구분처럼 꼭 필요한 곳의 1px 선.
- **글자 셋** (`text-1` 제목·본문·숫자, `text-2` 보조 설명, `text-3` 흐린 메타).
- **다크** (`page-dark` → `card-dark` → `tile-dark`): 순수 검정 대신 아주 어두운 회색에서 한 단계씩 밝아집니다. 글자는 `text-1-dark`.

### Named Rules
**방향색 규칙.** 빨강과 파랑 글자는 가격·증감의 방향 전용입니다(오름 빨강 / 내림 파랑, 한국 관행). 강조하려고 빨강·파랑을 쓰지 않습니다. 강조는 굵게만 합니다.

**원색은 면에만 규칙.** `blue`·`red-fill` 같은 원색은 작은 글씨에 못 씁니다. 글자는 항상 `*-text` 단계를 씁니다. `tests/dark.mjs`·`tests/lever.mjs` 가 대비 4.5:1 을 강제합니다.

**색만으로 말하지 않기 규칙.** 상태는 색과 함께 글자(▲▼, +/−, "피크아웃", "유지")로도 읽혀야 합니다.

## Typography

**Display Font:** Pretendard Variable (시스템 한글 글꼴로 대체)
**Body Font:** Pretendard Variable
**Label/Mono Font:** 코드 조각에만 ui-monospace

**Character:** 글꼴 하나로 통일하고 굵기 400·600·700 세 단계로 위계를 만듭니다. 한글은 `word-break: keep-all` 로 단어 중간에서 끊지 않습니다.

### Hierarchy
- **Display** (700, 26px / 폰 24px, 1.3): 페이지 제목 한 곳.
- **Headline** (700, 20px, 1.4): 섹션 카드 제목(선취매 레이더, 매수 후보 TOP5).
- **Title** (700, 17px): 카드 안 소제목, 접히는 안내의 머리.
- **Body** (400, 15px, 1.6): 설명 문장. 타일 안 안내는 14px.
- **Label** (600, 12px): 배지. 메타 정보는 13px.
- **Number** (700, 22px, tabular-nums): 시장 요약의 큰 숫자. 카드 안 숫자는 13~17px 굵게.

### Named Rules
**등폭 숫자 규칙.** 세로로 비교되는 숫자는 전부 `font-variant-numeric: tabular-nums` 입니다.

**11px 바닥 규칙.** 폰 화면에서 11px 보다 작은 글자를 쓰지 않습니다. 입력칸은 16px 이상(iOS 가 확대하지 않게).

## Layout

한 단(최대 760px) 세로 흐름입니다. 섹션마다 흰 카드 하나이고, 카드 사이는 12px 입니다. 카드 안쪽 여백은 22px 20px(폰 20px 16px), 타일 안쪽은 14px 16px 입니다.

640px 이하가 폰 배치입니다. 팝업은 아래에서 올라오는 시트가 되고, 2열 입력은 1열로 쌓이며, 레이더 숫자 칸은 2×2 격자가 됩니다. 넓은 표는 열을 지우지 않고 표 안에서 가로로 밉니다. 아이폰 홈 화면 웹앱이라 `env(safe-area-inset-*)` 만큼 여백을 둡니다.

보는 순서는 위에서 아래로 고정입니다: 지금 볼 만한 종목 → 이 화면 보는 법 → 시장 요약 → 지금 꼭 볼 종목 → 지난번 목록과 달라진 점 → 선취매 레이더 → 매수 후보 TOP5 → 지난 TOP5 성적 → 이 도구가 못 보는 것 → 탭(트리·순위·시그널·가속·관심 종목).

**핵심 먼저 규칙.** 긴 안내는 핵심 문장만 보이고 근거·세부 수치는 "자세히 보기"로 접습니다. 지우지 않고 접습니다. 비어 있거나 바뀐 게 없는 구역은 한 줄로 줄입니다. 다만 근거의 한계는 접힌 쪽이 아니라 보이는 쪽에 둡니다(`tests/lever.mjs` 가 확인).

## Elevation & Depth

평평합니다. 깊이는 그림자가 아니라 면의 밝기 단계(바탕 → 카드 → 타일 → 칩)로 만듭니다. 그림자는 화면 위에 떠 있는 것, 즉 팝업과 시트에만 있습니다.

### Shadow Vocabulary
- **팝업** (`0 16px 48px rgba(0,0,0,.18)`): 데스크톱 가운데 카드.
- **시트** (`0 -8px 32px rgba(0,0,0,.10)`, 다크 `.5`): 폰에서 아래에서 올라오는 시트.

### Named Rules
**그림자는 떠 있는 것만 규칙.** 카드·타일·버튼에는 그림자를 주지 않습니다.

## Shapes

둥근 모서리 여섯 단계가 포함 관계를 따릅니다: 카드 24px(폰 20px) → 타일 16px → 버튼 14px → 입력칸 12px → 칩 8px → 배지 6px. 바깥 면이 안쪽 면보다 항상 더 둥급니다. 테두리 선은 쓰지 않고(`border: 0`) 면으로 구분합니다. 한쪽에만 색 띠를 두른 상자는 쓰지 않습니다.

## Components

### Buttons
- **큰 버튼(채움):** `blue-fill` 면에 흰 글자, 14px 모서리, 높이 52px, 16px 굵게. 화면에서 가장 중요한 동작 하나.
- **보조 버튼(옅은 파랑):** `blue-weak` 면에 `blue-text` 글자. 큰 버튼 옆의 두 번째 동작.
- **칩 버튼(회색):** `page` 면에 `text-2` 글자, 8px 모서리, 13px. 줄 안의 작은 동작(확인, 복사, 트레이드 카드).
- **상태:** 누르면 0.92~0.99배로 살짝 줄어듭니다(큰 면일수록 덜)(`transform .1s`). 복사 완료는 글자("복사했어요")와 초록 면으로 알립니다.
- **라벨:** 버튼 글자는 동작을 그대로 적습니다("분석 질문 복사하기"). 이모지를 붙이지 않습니다.

### Icons
- 직접 그린 선 아이콘 한 벌(`IC_PATH`): 24 격자, 선 굵기 1.75, 끝은 둥글게, 색은 글자색. 테마(해·달·반원), 새로고침, 닫기, 복사, 확인, 바깥 링크, 다음.
- 아이콘만 있는 버튼은 `aria-label` 이나 화면 낭독용 글자(`.sr`)를 함께 둡니다.

### Chips & Badges
- **배지:** 12px 600, 6px 모서리, 옅은 바탕 + 진한 글자. 강함(파랑) · 양호(초록) · 주의(오렌지) · 위험(빨강) · 중립(회색) 다섯 가지.
- **지표 칩:** 흰 바탕 13px 칩에 이름은 보통, 값은 굵게("분기 **+311.4p**").

### Cards / Containers
- **섹션 카드:** 흰 면, 24px 모서리, 테두리·그림자 없음. 내용이 없으면 카드 자체를 숨깁니다.
- **타일:** 카드 안의 묶음. 옅은 회색 면, 16px 모서리. 타일 안에 카드를 다시 넣지 않습니다.
- **안내 상자:** 일반 안내는 타일색, "알아두세요"는 `yellow-weak`, 위험은 `red-weak`.
- **종목 카드:** 접힌 상태는 이름 한 줄 + 핵심 숫자 셋(이름 12px 위, 값 16px 굵게 아래, 칸 폭 고정) + "좋은 점" 한 줄 + 조심할 점 한 줄. 조심할 점은 **사기 전 확인(빨강) · 지켜볼 것(주황) · 참고(회색)** 로 나누고, 접힌 줄에는 가장 무거운 항목 하나와 **남은 개수**("외 3개")를 꼭 함께 적는다. 참고뿐이면 "큰 걸림돌 없음 · 참고 2개". 앞의 둘에는 할 일을 적는다. 무게는 짐작이 아니라 `docs/backtest-caution.md` 의 판정을 따른다. 이 줄을 누르면 나머지 숫자·근거·조심할 점 전부가 펼쳐지고, 카드의 다른 곳을 누르면 트레이드 카드가 열린다.
- **종목 이름:** 한국판은 한글 이름이 먼저(굵게), 종목코드는 뒤에 작게 적는다. 미국판은 티커가 먼저다. 자리가 모자라면 산업 배지가 먼저 줄어든다.
- **걸린 기간 안내(`.radar-note.wt`):** 비율·기간·비교 종목을 같은 크기로 나란히 적습니다. 비교를 빼거나 접으면 우위처럼 읽히므로 접지 않습니다. 지난 시간은 이 안내에 한 번 적고 종목별 값(`.rc-w`)은 카드를 펼친 쪽에 둡니다. 예상 날짜는 적지 않습니다.
- **지금 볼 만한 종목(`.pk`):** 제목 바로 아래, 화면을 열면 종목이 먼저 보입니다. 나눠 살 조합과 같은 종목을 걸림돌이 적은 순으로 묶고, 한 종목은 이름 · 이유 한 줄 · 확인할 것 한 줄까지만 씁니다. "사라는 신호가 아니라 먼저 볼 후보예요"는 접지 않습니다.
- **안 깨웠거나 막 감지한 곳(`.fc`):** 레이더 맨 위에 산업 → 안 깨운 종목 → 막 감지한 종목(①) 순서로 다섯 개씩 보여 주고 나머지는 접습니다. "관찰용"과 "더 번다고 확인되지는 않았어요"는 접지 않습니다.
- **나눠 살 조합 안내(`.radar-note.mix`):** 종목 수별 과거 결과 표에는 지수 줄을 늘 함께 둡니다. 조합은 '예시' 라고 부르고, "이 조합이 더 번다고 확인된 건 아니에요"는 접지 않습니다. 종목마다 "살 만한 이유"와 "확인할 것"을 짝으로 적습니다.
- **레이더 숫자 칸:** 이름(12px 흐림) 위, 숫자(17px 굵게) 아래. 지금 봐야 할 칸 하나만 `blue-weak` 로 칠합니다.

### Inputs / Fields
- **모양:** `page` 면, 12px 모서리, 높이 48px, 투명한 2px 테두리.
- **초점:** 테두리가 `blue` 로, 바탕이 `card` 로 바뀝니다. 커서색도 `blue`.
- **안내 글자:** `text-3` (대비 4.4:1 이상).

### Navigation
- **탭:** 밑줄 탭. 기본 `text-3` 600, 선택은 `text-1` 700 + 2px 밑줄. 넘치면 옆으로 밉니다.
- **도움말 i:** 18px 회색 원. 누르는 범위는 44px 로 넓혀 둡니다.

### Bottom Sheet
- 폰에서 종목·도움말·사용설명서는 아래에서 올라오는 시트입니다(0.28s, `cubic-bezier(.2,.8,.2,1)`).
- 시트는 상태바·다이내믹 아일랜드 아래에서 멈추고, 길면 시트 안에서 스크롤합니다. 머리줄과 닫기 버튼은 늘 보입니다(`tests/mobile.mjs` 가 확인).

## Do's and Don'ts

### Do:
- **Do** 색 대신 굵기와 크기로 위계를 만든다(400 · 600 · 700).
- **Do** 새 색이 필요하면 `:root` 토큰을 쓰고, 라이트·다크 값을 함께 정한다.
- **Do** 터치 대상은 44px 이상으로 잡는다. 보이는 크기가 작으면 `::after` 로 누르는 범위만 넓힌다.
- **Do** 숫자에는 단위와 기준을 붙인다("+8.9%p", "코스피 대비", "12월 28일 기준").
- **Do** `index.html` 과 `us.html` 을 함께 고치고 `npm test` 로 확인한다.
- **Do** `prefers-reduced-motion` 을 존중한다(전체 애니메이션·전환을 끈다).

### Don't:
- **Don't** 빨강·파랑 글자를 강조용으로 쓰지 않는다. 가격·증감 방향 전용이다.
- **Don't** 제목·탭·버튼에 이모지를 붙이지 않는다. 상태 신호등(🔴🟡🟢🔵)처럼 뜻이 있는 기호만, 늘 글자와 함께 쓴다.
- **Don't** 그라데이션, 색 번짐(glow), 유리 효과, 한쪽 색 띠 상자를 쓰지 않는다.
- **Don't** 카드·타일에 그림자나 테두리 선을 넣지 않는다.
- **Don't** 근거의 한계("우위는 작아요", "검증되지 않았어요")를 접힌 안내 안에 숨기지 않는다.
- **Don't** 폰에서 페이지가 가로로 밀리게 두지 않는다.
