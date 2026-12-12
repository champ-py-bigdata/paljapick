// 사주 등록 (F1): "시간을 몰라요"를 켜면 시·분을 잠그고, 자시 무렵이면 안내를 띄운다.
// 스크립트가 없어도 서버가 같은 값을 다시 검사한다.
(function () {
  const form = document.querySelector("[data-register-form]");
  if (!form) return;

  const unknown = form.querySelector("[data-unknown-time]");
  const hour = form.querySelector("[data-hour]");
  const minute = form.querySelector("[data-minute]");
  const jasiNote = form.querySelector("[data-jasi-note]");

  // 시계 기준 23:30~00:29 (30분 보정 후 자시 경계 근처)
  function isJasiBoundary() {
    if (hour.value === "") return false;
    const h = Number(hour.value);
    const m = minute.value === "" ? 0 : Number(minute.value);
    return (h === 23 && m >= 30) || (h === 0 && m < 30);
  }

  function sync() {
    const off = unknown.checked;
    hour.disabled = off;
    minute.disabled = off;
    jasiNote.hidden = off || !isJasiBoundary();
  }

  unknown.addEventListener("change", sync);
  hour.addEventListener("change", () => {
    if (hour.value !== "" && minute.value === "") minute.value = "0";
    sync();
  });
  minute.addEventListener("change", sync);
  sync();
})();
