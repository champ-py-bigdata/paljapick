// static/js/new_mansae.js
document.addEventListener("DOMContentLoaded", function () {
  // 요소 가져오기
  const btnGenderM = document.getElementById("btn-gender-m");
  const btnGenderF = document.getElementById("btn-gender-f");
  const markGenderM = document.getElementById("mark-gender-m");
  const markGenderF = document.getElementById("mark-gender-f");

  const btnSolar = document.getElementById("btn-solar");
  const btnLunar = document.getElementById("btn-lunar");
  const markSolar = document.getElementById("mark-solar");
  const markLunar = document.getElementById("mark-lunar");

  const inputGender = document.getElementById("id_gender");
  const inputCalendar = document.getElementById("id_calendar_type");

  const y = document.getElementById("signupBirthyear");
  const m = document.getElementById("signupBirthmonth");
  const d = document.getElementById("signupBirthday");
  const birthDateHidden = document.getElementById("id_birth_date");

  const timeInput = document.getElementById("signupBirthtime");
  const unknownChk = document.getElementById("id_unknown_birth_time");

  const form = (y && y.form) || (timeInput && timeInput.form) || document.querySelector("form");

  // 유틸
  const on = (el, evt, fn) => el && el.addEventListener(evt, fn);
  const pad2 = (n) => String(n).padStart(2, "0");

  function setGender(g) {
    if (!inputGender) return;
    inputGender.value = g === "F" ? "F" : "M";
    if (markGenderM) markGenderM.classList.toggle("is-active", inputGender.value === "M");
    if (markGenderF) markGenderF.classList.toggle("is-active", inputGender.value === "F");
  }

  function setCalendar(c) {
    if (!inputCalendar) return;
    inputCalendar.value = c === "LUNAR" ? "LUNAR" : "SOLAR";
    if (markSolar) markSolar.classList.toggle("is-active", inputCalendar.value === "SOLAR");
    if (markLunar) markLunar.classList.toggle("is-active", inputCalendar.value === "LUNAR");
  }

  function updateBirthDateHidden() {
    if (!birthDateHidden) return;
    const yy = y && y.value ? y.value.trim() : "";
    const mm = m && m.value ? m.value.trim() : "";
    const dd = d && d.value ? d.value.trim() : "";
    if (yy && mm && dd) {
      birthDateHidden.value = `${yy}-${pad2(mm)}-${pad2(dd)}`;
    }
  }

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

  // 초기 반영 (템플릿의 hidden 기본값 기준)
  setGender(inputGender ? inputGender.value : "M");
  setCalendar(inputCalendar ? inputCalendar.value : "SOLAR");
  toggleBirthTime();
  updateBirthDateHidden();

  // 이벤트 바인딩
  on(btnGenderM, "click", () => setGender("M"));
  on(btnGenderF, "click", () => setGender("F"));
  on(btnSolar, "click", () => setCalendar("SOLAR"));
  on(btnLunar, "click", () => setCalendar("LUNAR"));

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
