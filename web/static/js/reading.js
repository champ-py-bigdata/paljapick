// 명식표 (F2): 저장된 한 줄 풀이가 없으면 화면을 먼저 보여 주고 여기서 만들어 온다.
// 실패하면 자리를 다시 숨긴다. 명식표 자체는 풀이 없이도 다 보인다.
(function () {
  const box = document.querySelector("[data-oneliner-url]");
  if (!box) return;
  const text = box.querySelector("[data-oneliner-text]");
  const label = box.querySelector("[data-oneliner-label]");

  function csrf() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  box.hidden = false;
  box.setAttribute("aria-busy", "true");
  fetch(box.dataset.onelinerUrl, {
    method: "POST",
    credentials: "same-origin",
    headers: { "X-CSRFToken": csrf(), Accept: "application/json" },
  })
    .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
    .then((data) => {
      if (!data.text) throw new Error("empty");
      text.textContent = data.text;
      label.textContent = data.source === "rule" ? "한 줄 요약" : "AI 한 줄 풀이";
      box.removeAttribute("aria-busy");
    })
    .catch(() => {
      box.hidden = true;
    });
})();
