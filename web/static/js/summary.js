// 상담 요약 (F6): 만들기·다시 만들기는 /api/consult(summarize)로 요청하고, 저장되면 화면을 새로 그린다.
// 복사·텍스트 저장은 화면에 보이는 요약 글을 그대로 쓴다.
(function () {
  const root = document.querySelector("[data-summary]");
  if (!root) return;
  const status = root.querySelector("[data-summary-status]");
  const make = root.querySelector("[data-summary-make]");
  const textBox = root.querySelector("[data-summary-text]");
  // 구조화 리포트는 화면 글 대신 저장된 글(메일 본문과 같은 구조)을 복사·저장한다
  const plainTag = document.getElementById("summary-plain");
  const plain = () => (plainTag ? JSON.parse(plainTag.textContent) : textBox.innerText).trim();

  function csrf() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  function say(message) {
    status.textContent = message;
    status.hidden = !message;
  }

  const ERRORS = {
    daily_limit: "오늘 질문 수를 모두 썼어요. 내일 다시 만들어 주세요.",
    service_limit: "오늘 서비스 사용량이 다 찼어요. 내일 다시 시도해 주세요.",
    llm_unavailable: "지금은 요약을 만들 수 없어요. 잠시 후 다시 시도해 주세요.",
  };

  if (make) {
    make.addEventListener("click", async () => {
      make.disabled = true;
      root.setAttribute("aria-busy", "true");
      say("요약을 만들고 있어요…");
      try {
        const res = await fetch("/api/consult", {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json", "X-CSRFToken": csrf(), Accept: "application/json" },
          body: JSON.stringify({ session_id: root.dataset.sid, summarize: true }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(ERRORS[data.error] || data.message || "요약을 만들지 못했어요.");
        if (!data.summary) throw new Error("요약할 대화가 없어요.");
        window.location.reload();
      } catch (err) {
        say(err.message);
        make.disabled = false;
        root.removeAttribute("aria-busy");
      }
    });
  }

  const copy = document.querySelector("[data-summary-copy]");
  if (copy && textBox) {
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(plain());
        say("요약을 복사했어요.");
      } catch {
        say("복사하지 못했어요. 글을 길게 눌러 복사해 주세요.");
      }
    });
  }

  const download = document.querySelector("[data-summary-download]");
  if (download && textBox) {
    download.addEventListener("click", () => {
      const blob = new Blob([plain() + "\n"], { type: "text/plain;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = root.dataset.filename || "paljapick_summary.txt";
      document.body.appendChild(a);
      a.click();
      URL.revokeObjectURL(a.href);
      a.remove();
    });
  }

  const print = document.querySelector("[data-summary-print]");
  if (print) print.addEventListener("click", () => window.print());
})();
