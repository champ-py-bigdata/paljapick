// 홈: 주제를 고르기 전에는 질문창을 잠그고, 질문창 높이를 내용에 맞춘다.
// 스크립트가 없어도 서버(start_consult)가 주제·질문을 다시 검사한다.
(function () {
  const form = document.querySelector("[data-ask-form]");
  if (!form) return;

  const input = form.querySelector("textarea[name='question']");
  const send = form.querySelector("button[type='submit']");
  const radios = form.querySelectorAll("input[name='category']");
  const openPlaceholder = input.placeholder;

  function resize() {
    input.style.height = "auto";
    input.style.height = input.scrollHeight + "px";
  }

  function sync() {
    const picked = Array.from(radios).some((r) => r.checked);
    input.disabled = !picked;
    send.disabled = !picked;
    input.placeholder = picked ? openPlaceholder : input.dataset.placeholderLocked;
  }

  radios.forEach((r) =>
    r.addEventListener("change", () => {
      sync();
      input.focus();
    })
  );

  input.addEventListener("input", resize);
  // Enter로 보내고, Shift+Enter는 줄바꿈 (한글 조합 중에는 보내지 않는다)
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      if (input.value.trim()) form.requestSubmit();
    }
  });

  sync();
  resize();
})();
