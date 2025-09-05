// web/static/js/consult.js
(function (w, d) {
  const meta = d.querySelector('meta[name="csrf-token"]');
  const csrftoken = meta ? meta.content : '';

  async function sendConsult(sid, category, text){
    const res = await fetch("/api/consult", {
      method: "POST",
      headers: {
        "Content-Type":"application/json",
        "X-CSRFToken": csrftoken
      },
      credentials: "same-origin", // 로그인 쿠키 포함
      body: JSON.stringify({ session_id: sid, category, question: text })
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }

  // 전역 네임스페이스에 노출
  w.Palja = w.Palja || {};
  w.Palja.sendConsult = sendConsult;
})(window, document);