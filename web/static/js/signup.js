// signup.js — 회원가입 페이지에만 동작하도록 가드
if (!document.querySelector('form[action*="/accounts/signup"]')) {
  // 회원가입 폼이 없으면 아무 것도 하지 않음
  // (프로필/다른 페이지에서 오작동 방지)
} else {
  // ↓↓↓ 기존 signup.js 로직 전부 여기 안으로 감싸기 ↓↓↓
// static/js/signup.js
(function () {
  const $ = (id) => document.getElementById(id);
  console.log("[signup.js] strict loaded");

  // 필수 요소
  const btnM = $('btn-gender-m');
  const btnF = $('btn-gender-f');
  const btnSolar = $('btn-solar');
  const btnLunar = $('btn-lunar');

  const markM = $('mark-gender-m');
  const markF = $('mark-gender-f');
  const markSolar = $('mark-solar');
  const markLunar = $('mark-lunar');

  const genderHidden = $('id_gender');
  const calHidden = $('id_calendar_type');

  // 아이디 중복/누락 검사
  function existsOnce(id) {
    const n = document.querySelectorAll(`#${CSS.escape(id)}`).length;
    return n === 1;
  }
  const ids = ['btn-gender-m','btn-gender-f','btn-solar','btn-lunar',
               'mark-gender-m','mark-gender-f','mark-solar','mark-lunar',
               'id_gender','id_calendar_type'];
  const missingOrDup = ids.filter(id => !existsOnce(id));
  if (missingOrDup.length) {
    console.error("[signup.js] missing or duplicated ids:", missingOrDup);
    return;
  }

  // 클릭 막힘 방지 세팅
  [btnM, btnF, btnSolar, btnLunar].forEach(el => {
    el.setAttribute('draggable', 'false');
    el.addEventListener('dragstart', e => e.preventDefault());
    el.style.pointerEvents = 'auto';
    el.style.zIndex = '9000';
  });
  [markM, markF, markSolar, markLunar].forEach(el => {
    el.style.pointerEvents = 'none';
    el.style.zIndex = '9999';
  });

  // 표시/숨김 헬퍼
  const show = (el) => { el.style.display = 'block'; el.style.visibility = 'visible'; el.style.opacity = '1'; };
  const hide = (el) => { el.style.display = 'none';  el.style.visibility = 'hidden';  el.style.opacity = '0'; };

  // 토글
  function setGender(g) {
    genderHidden.value = g;
    if (g === 'M') { show(markM); hide(markF); }
    else           { hide(markM); show(markF); }
    console.log("[gender]", g, "hidden:", genderHidden.value);
  }
  function setCalendar(t) {
    calHidden.value = t;
    if (t === 'SOLAR') { show(markSolar); hide(markLunar); }
    else               { hide(markSolar); show(markLunar); }
    console.log("[calendar]", t, "hidden:", calHidden.value);
  }

  // 바인딩
  btnM.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); setGender('M'); });
  btnF.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); setGender('F'); });
  btnSolar.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); setCalendar('SOLAR'); });
  btnLunar.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); setCalendar('LUNAR'); });

  // 초기 상태
  setGender(genderHidden.value || 'M');
  setCalendar(calHidden.value || 'SOLAR');

  // ===== 추가 진단: 버튼 중심이 실제로 클릭 가능한지 확인 =====
  function logHitTest(id) {
    const el = $(id); if (!el) return;
    const rect = el.getBoundingClientRect();
    const cx = Math.round(rect.left + rect.width/2);
    const cy = Math.round(rect.top + rect.height/2);
    const topEl = document.elementFromPoint(cx, cy);
    console.log(`[hittest] ${id} center @ (${cx},${cy}) ->`, topEl && topEl.id || topEl && topEl.className || topEl);
  }
  ['btn-gender-m','btn-gender-f','btn-solar','btn-lunar'].forEach(logHitTest);
})();

(function () {
  var chk = document.getElementById('id_unknown_birth_time');
  var timeInput = document.getElementById('signupBirthtime');

  if (!chk || !timeInput) return;

  function toggleBirthTime() {
    if (chk.checked) {
      timeInput.value = '';
      timeInput.setAttribute('disabled', 'disabled');
      timeInput.classList.add('is-disabled');
    } else {
      timeInput.removeAttribute('disabled');
      timeInput.classList.remove('is-disabled');
    }
  }

  // 최초 1회 상태 반영 + 변경 시 반영
  toggleBirthTime();
  chk.addEventListener('change', toggleBirthTime);

  // (선택) 제출 직전에 한 번 더 안전하게 반영
  var form = timeInput.form;
  if (form) {
    form.addEventListener('submit', function () {
      if (chk.checked) timeInput.value = '';
    });
  }
})();

// ===== 출생시각 모름: 체크 시 시간 입력 비활성화 =====
(function () {
  const chk = document.getElementById('id_unknown_birth_time');
  const timeInput = document.getElementById('signupBirthtime');
  if (!chk || !timeInput) return;

  function toggleBirthTime() {
    if (chk.checked) {
      timeInput.value = '';
      timeInput.setAttribute('disabled', 'disabled');
      timeInput.classList.add('is-disabled');
    } else {
      timeInput.removeAttribute('disabled');
      timeInput.classList.remove('is-disabled');
    }
  }
  // 최초 반영 + 이벤트
  toggleBirthTime();
  chk.addEventListener('change', toggleBirthTime);

  // 안전장치: 제출 전 한 번 더 비우기
  const form = timeInput.form;
  if (form) {
    form.addEventListener('submit', function () {
      if (chk.checked) timeInput.value = '';
    });
  }
})();
}
