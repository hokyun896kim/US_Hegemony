// index.html(한국판) 을 jsdom 으로 실제로 띄워 모든 탭·모달·계산기를 눌러보는 스모크 테스트.
//   cd tests && npm install && npm test
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { JSDOM } from 'jsdom';

const here = path.dirname(fileURLToPath(import.meta.url));
const html = fs.readFileSync(path.join(here, '..', 'index.html'), 'utf8');
const fixture = fs.readFileSync(path.join(here, 'fixture_kr.json'), 'utf8');

const errors = [];
const dom = new JSDOM(html, {
  runScripts: 'dangerously',
  pretendToBeVisual: true,
  url: 'https://example.test/',
  beforeParse(win) {
    win.fetch = async () => ({ ok: true, status: 200, json: async () => JSON.parse(fixture) });
    win.alert = (m) => errors.push('alert: ' + m);
    win.navigator.clipboard = { writeText: async () => {} };
    win.addEventListener('error', (e) => errors.push('window.error: ' + e.message));
  },
});
const { window } = dom;
const doc = window.document;
window.addEventListener('unhandledrejection', (e) => errors.push('reject: ' + e.reason));

const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const click = (el) => el.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
const tab = (v) => click(doc.querySelector(`.tabs button[data-v="${v}"]`));

await wait(400);

// `let D` 는 스크립트 스코프라 window 에 안 붙는다 — 페이지 컨텍스트에서 평가.
const D = window.eval('D');
if (!D || !D.subs) {
  console.log('FAIL: 데이터 로드 실패 ' + errors.join(' | '));
  process.exit(1);
}

let ok = true;
const t = (cond, msg) => {
  console.log((cond ? '  ok   ' : '  FAIL ') + msg);
  ok = ok && !!cond;
};

// 1) 초기 렌더
t(doc.querySelectorAll('[data-sec]').length === D.sectors.length,
  `트리 대섹터 ${D.sectors.length}개 렌더`);
t(doc.getElementById('mkt').textContent.includes('코스피'), '시장 배지 렌더');
// 갱신일은 리포트 머리(.hd-meta)에 있고, 하단 각주는 '자료 출처'를 맡는다
t(doc.getElementById('hdDate').textContent.includes('기준일'), '리포트 머리에 기준일 표시');
t(doc.getElementById('updTag').textContent.includes('자료:'), '하단에 자료 출처 각주');
{
  const prev = doc.getElementById('mkt').previousElementSibling;
  t(!prev || !prev.textContent.includes('데모'), 'demo 플래그 없으면 데모 배너 안 뜸');
}

// 2) 대섹터 → 세부산업 → 종목 (한글 섹터명이 DOM id 로 안전하게 맞물리는지)
const secBar = doc.querySelector('[data-sec]');
click(secBar);
const drill = doc.getElementById('sec_' + secBar.dataset.sec);
t(drill && drill.classList.contains('show'), '대섹터 펼침(한글 섹터명 id 매칭)');
const subBar = drill.querySelector('[data-sub]');
click(subBar);
const subDrill = doc.getElementById('sd_' + subBar.dataset.sub);
t(subDrill && subDrill.classList.contains('show'), '세부산업 펼침');
t(subDrill.querySelectorAll('.tr').length > 0, '종목행 존재');

// 3) 모든 탭
for (const v of ['flat', 'signal', 'accel', 'watch', 'tree']) {
  tab(v);
  await wait(30);
  t(!doc.getElementById(v + 'View').classList.contains('hide'), `탭 전환: ${v}`);
}

// 4) 검색 (한글)
tab('flat');
const q = doc.getElementById('q');
q.value = '반도체';
q.dispatchEvent(new window.Event('input'));
t(doc.getElementById('subList').innerHTML.includes('반도체'), '검색 필터(한글)');
q.value = '';
q.dispatchEvent(new window.Event('input'));

// 5) TOP5 + 전 종목 트레이드 카드
t(doc.getElementById('top5Panel').innerHTML.includes('TOP5'), 'TOP5 패널 렌더');
t(!doc.getElementById('top5Panel').innerHTML.includes('supplyToggle'),
  '수급 데이터 없으면 수급 토글 자동 숨김');

const allTk = D.subs.flatMap((s) => s.members.map((m) => m.tk));
for (const tk of allTk) window.openTrade(tk);   // 결측 섞인 전 종목이 예외 없이 열려야 함
t(doc.getElementById('tradeModal').classList.contains('show'),
  `트레이드 카드 ${allTk.length}종목 전부 예외 없이 열림`);

// 5b) PER 표시: 후행 없고 선행만 있으면 F 표기로 대체되는지
{
  const withF = D.subs.flatMap(s => s.members).find(m => m.pe == null && m.fpe != null);
  window.openTrade(withF.tk);
  const badge = doc.getElementById('tcBody').innerHTML;
  t(badge.includes(withF.fpe.toFixed(1)) && badge.includes('>F<'),
    `후행 PER 결측 시 선행 PER + F 표기 (${withF.tk})`);
  const noPe = D.subs.flatMap(s => s.members).find(m => m.pe == null && m.fpe == null);
  window.openTrade(noPe.tk);
  t(doc.getElementById('tcBody').innerHTML.includes('PER / Fwd'), '둘 다 없으면 조용히 — 표시');
}

// 5c) 분기 근사 모드는 '데이터 한계'가 아니라 약한 주의로만 뜨는지
{
  const ap = D.subs.flatMap(s => s.members).find(m => m.q_approx);
  window.openTrade(ap.tk);
  const body = doc.getElementById('tcBody').textContent;
  t(body.includes('근사치'), `q_approx 종목에 근사 안내 노출 (${ap.tk})`);
  t(!body.includes('분기 데이터에 한계'), 'q_approx 를 데이터 한계로 격상하지 않음');
}

// 6) 포지션 계산기
doc.getElementById('tcEntry').value = '71000';
doc.getElementById('tcStop').value = '65000';
window.calcTrade(allTk[0]);
const out = doc.getElementById('tcOut').textContent;
t(/\d+주/.test(out) && out.includes('Kelly'), '포지션 계산기 산출');
// 손절가 > 진입가 같은 잘못된 입력은 안내만 하고 죽지 않아야 함
doc.getElementById('tcStop').value = '99000';
window.calcTrade(allTk[0]);
t(doc.getElementById('tcOut').textContent.includes('진입가'), '역전 입력은 안내 문구로 방어');

// 7) AI 프롬프트
const p = window.buildPrompt(allTk[0]);
t(p.includes('헤게모니 스프레드') && p.includes('dart.fss.or.kr') && p.length > 500,
  `AI 프롬프트 생성 (${p.length}자)`);
t(p.includes('수급을 수집하지 않는다'), '프롬프트가 수급 결측을 정직하게 지시');
// 검증·분석 절차는 지침(GPT_GUIDE) 한 곳에만 — 프롬프트에 중복되면 서로 어긋나기 시작한다
t(!p.includes('[분석 요청') && !p.includes('[검증 지침'), '프롬프트에 분석 지시 중복 없음(지침으로 일원화)');
t(p.includes("헤게모니 트리 지침") && p.includes('지침이 설치돼 있지 않다면'),
  '지침 참조 + 미설치 폴백 포함');
// 배점을 바꿨는데 사용자가 지침을 다시 복사하지 않으면, 그 GPT 는 옛 지침의
// '고점比가 깊을수록 여력' 으로 계속 반대 논리를 편다. 지침 재복사는 사용자
// 손에 달렸지만 종목 프롬프트는 매번 새로 복사되므로, 이 한 줄이 옛 지침을
// 이긴다. 절차가 아니라 데이터 옆에 붙는 사실이라 '지침 일원화' 와 충돌하지
// 않는다 — 여기 분석 절차를 더 넣지는 마라.
t(p.includes('52주 고점 대비') && /싸다|여력/.test(p) && p.includes('배점은 0'),
  '고점比 데이터에 거꾸로 읽지 말라는 경고가 붙는다');
t(p.includes('현재가÷52주최고가−1'),
  '고점比 공식을 밝힌다 (툴마다 관행이 달라 부호·크기가 뒤집힌다)');

// 8) 워치리스트 — 종목코드 6자리만 넣어도 해석되는지
tab('watch');
await wait(30);
const bare = allTk[0].split('.')[0];
doc.getElementById('wlInput').value = bare;
await window.addWatch();
await wait(60);
t(doc.getElementById('watchBody').textContent.includes(allTk[0]),
  `워치리스트: "${bare}" → ${allTk[0]} 로 해석`);
await window.delWatch(allTk[0]);

// 8-b) 한글 이름 — 한글로도 영문으로도 찾고, 제목은 이름이 먼저다
{
  const m = window.eval('TKINDEX')[allTk[0]];
  m.nm = '가나중공업'; m.en = 'Gana Heavy Co.';
  t(['가나중공업', 'gana heavy co.', bare].every(x => window.eval('resolveTicker')(x) === allTk[0]),
    '한글 이름 · 영문 이름 · 종목코드로 모두 찾는다');
  window.openTrade(allTk[0]);
  t(doc.getElementById('tcTitle').textContent === `가나중공업 · ${allTk[0]}`, '트레이드 카드 제목은 한글 이름이 먼저');
}

// 9) 가이드 "다음부터 안 띄우기"가 실제로 저장되는지
doc.getElementById('dontShow').checked = true;
window.closeGuide();
t(window.localStorage.getItem('guideSeen') === '1', '가이드 "안 띄우기" 저장');

t(errors.length === 0, '콘솔 에러 없음' + (errors.length ? ' → ' + errors.join(' | ') : ''));
console.log('\n' + (ok ? '전부 통과' : '실패 있음'));
process.exit(ok ? 0 : 1);
