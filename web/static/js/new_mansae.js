// static/js/new_mansae.js — unified ids + proper .active + robust handlers
document.addEventListener("DOMContentLoaded", function () {
  // 헬퍼: 둘 중 존재하는 ID를 집어옴
  const pick = (...ids) => {
    for (const id of ids) {
      const el = document.getElementById(id);
      if (el) return el;
    }
    return null;
  };

  // 요소들
  const btnGenderM   = pick("btn-gender-m");
  const btnGenderF   = pick("btn-gender-f");
  const markGenderM  = pick("mark-gender-m");
  const markGenderF  = pick("mark-gender-f");

  const btnSolar     = pick("btn-solar");
  const btnLunar     = pick("btn-lunar");
  const markSolar    = pick("mark-solar");
  const markLunar    = pick("mark-lunar");

  const inputGender   = pick("id_gender");
  const inputCalendar = pick("id_calendar_type");

  const y = pick("sajuBirthyear",  "signupBirthyear");
  const m = pick("sajuBirthmonth", "signupBirthmonth");
  const d = pick("sajuBirthday",   "signupBirthday");
  const birthDateHidden = pick("id_birth_date");

  const timeInput = pick("sajuBirthtime", "signupBirthtime");
  const unknownChk = pick("id_unknown_birth_time");

  const form = (y && y.form) || (timeInput && timeInput.form) || document.querySelector("form");

  // 유틸
  const on = (el, evt, fn) => el && el.addEventListener(evt, fn);
  const pad2 = (n) => String(n).padStart(2, "0");

  // 마크 표시 유틸
  const showOnly = (toShow, group) => {
    group.forEach(el => el && el.classList.remove("active"));
    toShow && toShow.classList.add("active");
  };

  // 성별
  function setGender(g) {
    if (!inputGender) return;
    inputGender.value = g === "F" ? "F" : "M";
    showOnly(inputGender.value === "M" ? markGenderM : markGenderF, [markGenderM, markGenderF]);
  }

  // 양/음력
  function setCalendar(c) {
    if (!inputCalendar) return;
    inputCalendar.value = (c === "LUNAR") ? "LUNAR" : "SOLAR";
    showOnly(inputCalendar.value === "SOLAR" ? markSolar : markLunar, [markSolar, markLunar]);
  }

  // 숨은 날짜 필드 갱신
  function updateBirthDateHidden() {
    if (!birthDateHidden) return;
    const yy = y && y.value ? y.value.trim() : "";
    const mm = m && m.value ? m.value.trim() : "";
    const dd = d && d.value ? d.value.trim() : "";
    if (yy && mm && dd) birthDateHidden.value = `${yy}-${pad2(mm)}-${pad2(dd)}`;
  }

  // 출생시각 모름 토글
  function toggleBirthTime() {
    if (!unknownChk || !timeInput) return;
    if (unknownChk.checked) {
      timeInput.value = "";
      timeInput.setAttribute("disabled", "disabled");
      timeInput.classList.add("is-disabled");
    } else {
      timeInput.removeAttribute("disabled");
      timeInput.classList.remove("is-disabled");
    }
  }

  // 초기 상태(템플릿 기본 hidden 값 반영 + 마크 숨김)
  [markGenderM, markGenderF, markSolar, markLunar].forEach(el => el && el.classList.remove("active"));
  setGender(inputGender ? inputGender.value : "M");
  setCalendar(inputCalendar ? inputCalendar.value : "SOLAR");
  toggleBirthTime();
  updateBirthDateHidden();

  // 이벤트
  on(btnGenderM, "click", () => setGender("M"));
  on(btnGenderF, "click", () => setGender("F"));
  on(btnSolar,   "click", () => setCalendar("SOLAR"));
  on(btnLunar,   "click", () => setCalendar("LUNAR"));

  on(unknownChk, "change", toggleBirthTime);
  on(y, "input", updateBirthDateHidden);
  on(m, "input", updateBirthDateHidden);
  on(d, "input", updateBirthDateHidden);

  // 제출 직전 안전 처리
  if (form) {
    form.addEventListener("submit", function () {
      updateBirthDateHidden();
      if (unknownChk && unknownChk.checked && timeInput) {
        timeInput.value = "";
      }
    });
  }
});