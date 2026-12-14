/*
 * 상담 화면 (features.md F3·F4·F9, design v6).
 *
 * 안전: 사용자 글·세션 제목은 textContent로만 넣는다. innerHTML로 넣는 것은 서버가 원시 HTML을 끄고
 * 렌더링한 답변·지식 문서 HTML(`html` 필드, core/markdown.py)뿐이다.
 *
 * 답변은 스트리밍(M4, POST /api/v2/chat/<sid>/stream, SSE)으로 받는다: 진행 단계(stage)를 보여 주다가, 검사를 통과한
 * 문장(token)이 오면 말풍선에 채운다. token에는 서버가 렌더링한 "지금까지의 답변 HTML"이 함께 온다.
 * 브라우저가 응답 본문 스트림을 읽지 못하면 예전 경로(POST …/messages)로 보낸다.
 *
 * F8 궁합: + 메뉴에서 함께 볼 사람을 고르면 POST /api/session/<sid>/partner로 불러오고, 대화에 두 명식 카드를 넣는다.
 * 제목 옆 "나 · 지민 ×"의 ×로 뺀다. 불러오기·빼기는 대화에 안내 메시지(role=system)로 남아 다시 열어도 보인다.
 */
(() => {
  "use strict";

  const root = document.querySelector("[data-chat]");
  if (!root) return;

  const SID = root.dataset.sid;
  const OPEN = root.dataset.open === "1";
  const log = root.querySelector("[data-log]");
  const form = root.querySelector("[data-composer]");
  const input = root.querySelector("[data-input]");
  const sendBtn = root.querySelector("[data-send]");
  const remainingEl = root.querySelector("[data-remaining]");
  const plusBtn = root.querySelector("[data-plus]");
  const plusMenu = root.querySelector("[data-plus-menu]");
  const withChip = root.querySelector("[data-with]");
  const partnerNote = plusMenu.querySelector("[data-partner-note]");
  const PAIR_STARTER = "우리 둘은 어떤 점이 잘 맞고, 어디서 부딪히기 쉬워?";
  const HANJA = { wood: "木", fire: "火", earth: "土", metal: "金", water: "水" };

  const REASONS = [
    ["wrong", "틀린 정보"],
    ["generic", "너무 뻔함"],
    ["uncomfortable", "불편한 표현"],
    ["other", "기타"],
  ];
  let busy = false;
  let uid = 0;

  // ── 공통 ─────────────────────────────────────────────
  function csrf() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  async function api(url, options = {}) {
    const res = await fetch(url, {
      credentials: "same-origin",
      ...options,
      headers: {
        Accept: "application/json",
        ...(options.body ? { "Content-Type": "application/json", "X-CSRFToken": csrf() } : {}),
        ...(options.headers || {}),
      },
    });
    if (res.status === 401 || res.status === 403 || res.redirected) {
      location.href = `/login?next=${encodeURIComponent(location.pathname)}`;
      throw new Error("login");
    }
    const data = (res.headers.get("content-type") || "").includes("application/json") ? await res.json() : {};
    return { ok: res.ok, status: res.status, data };
  }

  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === false || v == null) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? "" : v);
    }
    node.append(...children.filter((c) => c != null && c !== false));
    return node;
  }

  function svg(path, size = 16) {
    const ns = "http://www.w3.org/2000/svg";
    const s = document.createElementNS(ns, "svg");
    for (const [k, v] of Object.entries({ width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) s.setAttribute(k, v);
    const p = document.createElementNS(ns, "path");
    p.setAttribute("d", path);
    s.append(p);
    return s;
  }

  function scrollToEnd(node, { instant = false } = {}) {
    const reduce = instant || matchMedia("(prefers-reduced-motion: reduce)").matches;
    (node || log.lastElementChild)?.scrollIntoView({ block: "end", behavior: reduce ? "auto" : "smooth" });
  }

  // ── 메시지 그리기 ────────────────────────────────────
  function userMessage(text) {
    return el("li", { class: "msg msg--me", text });
  }

  function botShell(...body) {
    return el(
      "li",
      { class: "msg msg--bot" },
      el("span", { class: "msg__seal", "aria-hidden": "true", text: "八" }),
      el("div", { class: "msg__body" }, ...body),
    );
  }

  function basisCard(m, id) {
    const saju = m.saju_basis || [];
    const docs = m.evidence || [];
    const total = saju.length + docs.length;
    if (!total) return null;

    const panelId = `basis-${id}`;
    const labels = [...saju.map((c) => c.label), ...docs.map((d) => d.title)];
    const toggle = el(
      "button",
      { class: "basis__toggle", type: "button", "aria-expanded": "false", "aria-controls": panelId },
      el("b", { class: "basis__count", text: `근거 ${total}개` }),
      el("span", { class: "basis__summary", text: labels.join(" · ") }),
      el("span", { class: "basis__chevron" }, svg("M6 9l6 6 6-6")),
    );
    const panel = el("div", { id: panelId, hidden: true });
    if (saju.length) {
      if (docs.length) panel.append(el("p", { class: "basis__group", text: "사주 근거 · 내 명식에서" }));
      panel.append(
        el("ul", { class: "basis__list" }, ...saju.map((c) => el("li", { class: "basis__row" }, el("b", { text: c.label }), el("span", { text: c.desc })))),
      );
    }
    if (docs.length) {
      if (saju.length) panel.append(el("p", { class: "basis__group", text: "지식 근거 · 명리 지식 문서에서" }));
      panel.append(
        el(
          "ul",
          { class: "basis__list" },
          ...docs.map((d) =>
            el(
              "li",
              { class: "basis__row", "data-cite-row": d.n },
              el("b", {}, el("span", { class: "basis__n", text: d.n }), d.title),
              el(
                "span",
                {},
                [d.heading, d.summary].filter(Boolean).join(" — "),
                el("button", { class: "basis__more", type: "button", text: "전문 보기", onclick: () => openDoc(d.doc_id, d.heading) }),
              ),
            ),
          ),
        ),
      );
    }
    toggle.addEventListener("click", () => setOpen(toggle, panel, toggle.getAttribute("aria-expanded") !== "true"));
    return el("section", { class: "basis", "aria-label": "답변 근거" }, toggle, panel);
  }

  function setOpen(toggle, panel, open) {
    toggle.setAttribute("aria-expanded", String(open));
    panel.hidden = !open;
  }

  function suggestions(list) {
    if (!list || !list.length || !OPEN) return null;
    return el(
      "div",
      { class: "suggest", "data-suggest": true, role: "group", "aria-label": "이어서 물어볼 만한 질문" },
      ...list.map((q) => el("button", { class: "suggest__btn", type: "button", text: q, onclick: () => send(q) })),
    );
  }

  function feedback(m) {
    if (!m.id) return null;
    const box = el("div", { class: "feedback", role: "group", "aria-label": "이 답변 평가" });
    const status = el("span", { class: "feedback__status", role: "status" });
    const up = el("button", { class: "feedback__btn", type: "button", "aria-pressed": String(m.feedback === 1), text: "도움됐어요" });
    const down = el("button", { class: "feedback__btn", type: "button", "aria-pressed": String(m.feedback === -1), text: "아쉬워요" });
    let reasons = null;

    async function post(body) {
      const r = await api(`/api/message/${m.id}/feedback`, { method: "POST", body: JSON.stringify(body) }).catch(() => ({ ok: false }));
      status.textContent = r.ok ? "의견 고마워요" : "저장하지 못했어요. 다시 눌러 주세요.";
      return r.ok;
    }

    up.addEventListener("click", async () => {
      if (await post({ rating: "up" })) {
        up.setAttribute("aria-pressed", "true");
        down.setAttribute("aria-pressed", "false");
        reasons?.remove();
        reasons = null;
      }
    });
    down.addEventListener("click", async () => {
      if (!(await post({ rating: "down" }))) return;
      up.setAttribute("aria-pressed", "false");
      down.setAttribute("aria-pressed", "true");
      if (!reasons) {
        reasons = reasonPicker(m, post, "");
        box.append(reasons);
        reasons.querySelector("input")?.focus();
      }
    });
    box.append(up, down, status);
    if (m.feedback === -1) {
      reasons = reasonPicker(m, post, m.feedback_reason || "");
      box.append(reasons);
    }
    return box;
  }

  function reasonPicker(m, post, current) {
    const name = `reason-${m.id}`;
    const other = el("div", { class: "reasons__other", hidden: current !== "other" });
    const comment = el("input", { type: "text", maxlength: "500", placeholder: "어떤 점이 아쉬웠는지 알려 주세요", "aria-label": "기타 의견" });
    other.append(comment, el("button", { class: "btn btn--secondary", type: "button", text: "보내기", onclick: () => post({ rating: "down", reason: "other", comment: comment.value }) }));

    const chips = el(
      "div",
      { class: "chips" },
      ...REASONS.map(([value, label]) => {
        const radio = el("input", { class: "visually-hidden", type: "radio", name, value, checked: value === current });
        radio.addEventListener("change", () => {
          other.hidden = value !== "other";
          if (value === "other") comment.focus();
          else post({ rating: "down", reason: value });
        });
        return el("label", { class: "chip" }, radio, label);
      }),
    );
    return el("fieldset", { class: "reasons" }, el("legend", { text: "어떤 점이 아쉬웠나요?" }), chips, other);
  }

  function botMessage(m, { last = false } = {}) {
    const id = m.id || `tmp${++uid}`;
    const text = el("div", { class: "msg__text prose" });
    text.innerHTML = m.html || ""; // 서버가 원시 HTML을 끄고 렌더링한 값
    const card = basisCard(m, id);
    text.addEventListener("click", (e) => {
      const cite = e.target.closest(".cite");
      if (!cite || !card) return;
      const toggle = card.querySelector(".basis__toggle");
      setOpen(toggle, toggle.nextElementSibling, true);
      const row = card.querySelector(`[data-cite-row="${CSS.escape(cite.dataset.cite)}"]`);
      if (row) {
        row.scrollIntoView({ block: "nearest" });
        row.classList.add("is-flash");
        setTimeout(() => row.classList.remove("is-flash"), 1200);
      }
    });
    return botShell(text, card, last ? suggestions(m.suggestions) : null, feedback(m));
  }

  // F8: 함께 볼 사람을 불러오거나 뺀 안내. 불러올 때는 두 명식을 나란히 보여 준다
  function eventMessage(m, { live = false } = {}) {
    if (!m.pair) return el("li", { class: "msg msg--event" }, el("p", { class: "event-line", role: live ? "status" : null, text: m.content }));
    const side = (p) =>
      el(
        "div",
        { class: `pair__side el-${p.day_master_el}` },
        el("p", { class: "pair__who" }, el("b", { text: p.label }), p.detail ? el("span", { text: ` · ${p.detail}` }) : null),
        el("p", { class: "pair__dm", "aria-label": `${p.day_master_ko} 일간` }, `${p.day_master}${HANJA[p.day_master_el] || ""} 일간`),
        el(
          "ol",
          { class: "pair__pillars", "aria-label": `${p.label}의 네 기둥` },
          ...p.pillars.map((c) =>
            el(
              "li",
              { class: "pair__pillar", "aria-label": `${c.pos} ${c.ko}` },
              el("span", { class: "pair__pos", "aria-hidden": "true", text: c.pos }),
              c.stem
                ? el("span", { "aria-hidden": "true" }, el("span", { class: `pair__char el-${c.stem_el}`, text: c.stem }), el("br"), el("span", { class: `pair__char el-${c.branch_el}`, text: c.branch }))
                : el("span", { class: "pair__char pair__char--none", "aria-hidden": "true", text: "?" }),
            ),
          ),
        ),
      );
    const card = el(
      "section",
      { class: "pair", "aria-label": "두 사람의 명식" },
      el("p", { class: "pair__title", role: live ? "status" : null, text: m.content }),
      el("div", { class: "pair__grid" }, side(m.pair.me), side(m.pair.partner)),
      m.pair.lines?.length ? el("ul", { class: "pair__lines" }, ...m.pair.lines.map((t) => el("li", { text: t }))) : null,
    );
    return el("li", { class: "msg msg--event" }, card, live ? suggestions([PAIR_STARTER]) : null);
  }

  function typingMessage() {
    return botShell(
      el(
        "div",
        { class: "msg__text", "aria-busy": "true" },
        el("span", { class: "typing" }, el("span", { class: "typing__dots", "aria-hidden": "true" }, el("i"), el("i"), el("i")), "사주를 살펴보고 답을 쓰는 중이에요"),
      ),
    );
  }

  // 진행 단계 (features.md F3 "동작 순서"): 지금 단계는 점 애니메이션과 서버가 보낸 문구("사주를 살펴보는 중"),
  // 끝난 단계는 ✓와 짧은 이름으로 줄인다.
  const STEP_DONE = { send: "질문 보냄", route: "질문 이해", saju: "사주 확인", retrieve: "해석 찾기", counsel: "답변 쓰기", verify: "답변 확인" };

  function progressMessage() {
    const steps = el("ol", { class: "progress__steps" });
    const status = el("p", { class: "visually-hidden", role: "status" });
    const box = el("div", { class: "progress", "aria-label": "답변 준비 단계" }, steps, status);
    const li = botShell(box);
    li.classList.add("msg--pending");
    li.stage = (step, label) => {
      steps.querySelectorAll(".is-current").forEach((s) => {
        s.classList.replace("is-current", "is-done");
        s.replaceChildren(svg("M5 12l5 5L20 7", 14), el("span", { text: STEP_DONE[s.dataset.step] || s.textContent }));
      });
      steps.append(
        el(
          "li",
          { class: "progress__step is-current", "data-step": step },
          el("span", { class: "typing__dots", "aria-hidden": "true" }, el("i"), el("i"), el("i")),
          el("span", { text: label }),
        ),
      );
      status.textContent = `${label}…`;
    };
    li.stage("send", "질문을 보내는 중");
    return li;
  }

  function noticeMessage(text, { error = false } = {}) {
    const li = botShell(el("div", { class: "msg__text", text }));
    if (error) li.classList.add("msg--error");
    return li;
  }

  function clearSuggestions() {
    log.querySelectorAll("[data-suggest]").forEach((s) => s.remove());
  }

  // ── 보내기 ───────────────────────────────────────────
  function setBusy(on) {
    busy = on;
    sendBtn.disabled = on || !OPEN;
    input.toggleAttribute("aria-busy", on);
  }

  const CAN_STREAM = typeof ReadableStream === "function" && typeof TextDecoderStream === "function" && "body" in Response.prototype;

  async function send(text) {
    text = (text ?? input.value).trim();
    if (!text || busy || !OPEN) return;
    clearSuggestions();
    log.append(userMessage(text));
    input.value = "";
    autosize();
    const pending = CAN_STREAM ? progressMessage() : typingMessage();
    log.append(pending);
    scrollToEnd(pending);
    setBusy(true);
    try {
      const r = CAN_STREAM ? await streamReply(text, pending) : await classicReply(text, pending);
      if (r.ok) {
        const node = botMessage({ ...r.data, id: r.data.message_id }, { last: true });
        const follow = !r.streamed || nearBottom();
        r.node.replaceWith(node);
        if (remainingEl && typeof r.data.remaining_today === "number") remainingEl.textContent = `오늘 남은 질문 ${r.data.remaining_today}개`;
        if (follow) scrollToEnd(node);
      } else if (r.partial) {
        // 문장이 나가다 끊겼다. 서버는 답변을 저장하므로 새로고침하면 다시 볼 수 있다.
        r.node.querySelector("[aria-busy]")?.removeAttribute("aria-busy");
        r.node.querySelector(".msg__body").append(el("p", { class: "msg__note", role: "status", text: "연결이 끊겨 답변을 끝까지 받지 못했어요. 새로고침하면 저장된 답변을 볼 수 있어요." }));
      } else {
        r.node.replaceWith(noticeMessage(r.data.message || "메시지를 보내지 못했어요. 잠시 후 다시 시도해 주세요.", { error: true }));
        if (r.status === 429) {
          input.disabled = true;
          if (remainingEl && r.data.error === "daily_limit") remainingEl.textContent = "오늘 남은 질문 0개";
        } else {
          input.value = text; // 다시 보낼 수 있게 돌려 둔다
          autosize();
        }
      }
    } catch (e) {
      if (e.message !== "login") {
        pending.replaceWith(noticeMessage("연결이 끊겼어요. 잠시 후 다시 보내 주세요.", { error: true }));
        input.value = text;
        autosize();
      }
    } finally {
      setBusy(false);
      if (!input.disabled) input.focus();
    }
  }

  // 예전 경로: 답변 전체를 한 번에 받는다
  async function classicReply(text, pending) {
    const r = await api(`/api/session/${encodeURIComponent(SID)}/messages`, { method: "POST", body: JSON.stringify({ message: text }) });
    return { ...r, node: pending || log.lastElementChild };
  }

  // 스트리밍 경로 (SSE 형식을 fetch 본문 스트림으로 읽는다. EventSource는 POST·CSRF 헤더를 못 보낸다)
  async function streamReply(text, pending) {
    const res = await fetch(`/api/v2/chat/${encodeURIComponent(SID)}/stream`, {
      method: "POST",
      credentials: "same-origin",
      headers: { Accept: "text/event-stream", "Content-Type": "application/json", "X-CSRFToken": csrf() },
      body: JSON.stringify({ message: text }),
    });
    if (res.status === 401 || res.status === 403 || res.redirected) {
      location.href = `/login?next=${encodeURIComponent(location.pathname)}`;
      throw new Error("login");
    }
    if (!(res.headers.get("content-type") || "").includes("text/event-stream")) {
      const data = (res.headers.get("content-type") || "").includes("application/json") ? await res.json() : {};
      return { ok: false, status: res.status, data, node: pending };
    }

    let bubble = null; // 첫 문장이 오면 진행 단계를 이 말풍선으로 바꾼다
    let textEl = null;
    const final = { saju_basis: [], evidence: [], suggestions: [] };
    let done = null;
    let failed = null;

    const handle = (event, data) => {
      if (event === "stage" && !bubble) {
        pending.stage(data.step, data.label);
      } else if (event === "token") {
        const follow = nearBottom();
        if (!bubble) {
          textEl = el("div", { class: "msg__text prose", "aria-busy": "true" });
          bubble = botShell(textEl);
          pending.replaceWith(bubble);
        }
        textEl.innerHTML = data.html; // 서버가 원시 HTML을 끄고 렌더링한 값
        // 부드러운 스크롤은 다음 문장이 올 때 아직 움직이는 중이라 "아래에 있는지" 판단이 틀어진다
        if (follow) scrollToEnd(bubble, { instant: true });
      } else if (event === "evidence") {
        final.saju_basis = data.saju_basis || [];
        final.evidence = data.evidence || [];
      } else if (event === "suggestions") {
        final.suggestions = data || [];
      } else if (event === "fix") {
        console.debug("[팔자픽] 문장 교정", data); // 관리자·개발 환경에서만 온다
      } else if (event === "done") {
        done = data;
      } else if (event === "error") {
        failed = data;
      }
    };

    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buf = "";
    try {
      for (;;) {
        const { value, done: end } = await reader.read();
        if (end) break;
        buf += value.replace(/\r\n?/g, "\n");
        let cut;
        while ((cut = buf.indexOf("\n\n")) >= 0) {
          const block = buf.slice(0, cut);
          buf = buf.slice(cut + 2);
          let event = "message";
          const data = [];
          for (const line of block.split("\n")) {
            if (line.startsWith("event:")) event = line.slice(6).trim();
            else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
          }
          if (data.length) handle(event, JSON.parse(data.join("\n")));
        }
      }
    } catch (e) {
      // 읽는 중 연결이 끊김 → 아래에서 받은 만큼으로 처리
    }

    if (done) return { ok: true, status: 200, data: { ...done, ...final }, node: bubble || pending, streamed: true };
    if (bubble) return { ok: false, partial: true, node: bubble };
    return { ok: false, status: 0, data: { message: failed?.message || "연결이 끊겼어요. 잠시 후 다시 보내 주세요." }, node: pending };
  }

  function nearBottom() {
    const scroller = document.scrollingElement;
    return scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 160;
  }

  function autosize() {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 200)}px`;
    input.style.overflowY = input.scrollHeight > 200 ? "auto" : "hidden";
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    send();
  });
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", (e) => {
    // 한글 입력 중(조합 중) Enter는 글자 확정이므로 보내지 않는다
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.keyCode !== 229) {
      e.preventDefault();
      send();
    }
  });

  // ── 이전 대화 불러오기 ───────────────────────────────
  async function loadHistory() {
    let messages = [];
    try {
      const r = await api(`/api/session/${encodeURIComponent(SID)}/messages?limit=200`);
      messages = r.data.messages || [];
    } catch (e) {
      if (e.message === "login") return;
      log.append(noticeMessage("이전 대화를 불러오지 못했어요. 새로고침해 주세요.", { error: true }));
    }
    const lastBot = messages.map((m) => m.role).lastIndexOf("assistant");
    messages.forEach((m, i) =>
      log.append(m.role === "user" ? userMessage(m.content) : m.role === "system" ? eventMessage(m) : botMessage(m, { last: i === lastBot && i === messages.length - 1 })),
    );

    const first = JSON.parse(document.getElementById("chat-first-question").textContent || '""');
    if (first && !messages.length) return send(first); // 홈에서 적어 온 첫 질문 (서버가 한 번만 넘겨 준다)
    if (!messages.length && OPEN) {
      const starter = JSON.parse(document.getElementById("chat-starter").textContent || '""');
      log.append(botMessage({ html: "<p>무엇이든 편하게 물어보세요. 내 사주를 근거로 함께 살펴볼게요.</p>", suggestions: starter ? [starter] : [] }, { last: true }));
    }
    if (messages.length) scrollToEnd();
  }

  // ── + 메뉴 ───────────────────────────────────────────
  function setMenu(open) {
    plusBtn.setAttribute("aria-expanded", String(open));
    plusMenu.hidden = !open;
    if (open) plusMenu.querySelector("[role^=menuitem]")?.focus();
  }
  plusBtn.addEventListener("click", () => setMenu(plusMenu.hidden));
  plusMenu.addEventListener("click", (e) => {
    const item = e.target.closest("[data-partner]");
    if (!item || item.getAttribute("aria-disabled") === "true") return;
    if (item.getAttribute("aria-checked") === "true") return setMenu(false); // 이미 함께 보는 사람
    setPartner(Number(item.dataset.partner));
  });

  // ── F8 함께 볼 사람 불러오기·빼기 ─────────────────────
  let partnerBusy = false;

  function showPartner(p) {
    if (!withChip) return;
    withChip.hidden = !p;
    withChip.querySelector("[data-with-name]").textContent = p ? p.name : "";
    withChip.querySelector("[data-with-off]")?.setAttribute("aria-label", `${p ? p.name : "함께 보는 사람"}님을 이 상담에서 빼기`);
    plusMenu.querySelectorAll("[data-partner]").forEach((b) => b.setAttribute("aria-checked", String(!!p && Number(b.dataset.partner) === p.id)));
  }

  async function setPartner(id) {
    if (partnerBusy) return;
    if (busy) {
      if (partnerNote) partnerNote.textContent = "답변이 끝난 뒤에 바꿀 수 있어요.";
      return;
    }
    partnerBusy = true;
    const off = withChip?.querySelector("[data-with-off]");
    if (off) off.disabled = true;
    if (partnerNote && id != null) partnerNote.textContent = "불러오는 중…";
    try {
      const r = await api(`/api/session/${encodeURIComponent(SID)}/partner`, { method: "POST", body: JSON.stringify({ reading_id: id }) });
      if (!r.ok) {
        const msg = r.data.message || "지금은 바꿀 수 없어요. 잠시 후 다시 시도해 주세요.";
        if (id == null) log.append(noticeMessage(msg, { error: true }));
        else if (partnerNote) partnerNote.textContent = msg;
        return;
      }
      showPartner(r.data.partner);
      if (partnerNote) partnerNote.textContent = "";
      if (r.data.message) {
        clearSuggestions();
        const node = eventMessage(r.data.message, { live: true });
        log.append(node);
        scrollToEnd(node);
      }
      setMenu(false);
      input.focus();
    } catch (e) {
      if (e.message !== "login" && partnerNote) partnerNote.textContent = "연결이 끊겼어요. 다시 골라 주세요.";
    } finally {
      partnerBusy = false;
      if (off) off.disabled = false;
    }
  }

  withChip?.querySelector("[data-with-off]")?.addEventListener("click", () => setPartner(null));

  plusMenu.addEventListener("keydown", (e) => {
    const items = [...plusMenu.querySelectorAll("[role^=menuitem]")];
    const i = items.indexOf(document.activeElement);
    if (e.key === "Escape") {
      setMenu(false);
      plusBtn.focus();
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      items[(i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length]?.focus();
    }
  });
  document.addEventListener("click", (e) => {
    if (!plusMenu.hidden && !plusMenu.contains(e.target) && !plusBtn.contains(e.target)) setMenu(false);
  });

  // ── 상담 기록 서랍 ───────────────────────────────────
  const drawer = document.querySelector("[data-history]");
  const openBtn = root.querySelector("[data-history-open]");
  let loaded = false;

  async function fillHistory() {
    const list = drawer.querySelector("[data-history-list]");
    try {
      const r = await api("/api/sessions?limit=30");
      const rows = r.data.sessions || [];
      list.replaceChildren(
        ...(rows.length
          ? rows.map((s) =>
              el(
                "li",
                {},
                el(
                  "a",
                  { class: "history__link", href: `/chat/${encodeURIComponent(s.id)}/`, "aria-current": s.id === SID ? "page" : false },
                  el("span", { class: "history__label" }, `${s.category_label} 상담`, el("span", { class: "history__date", text: (s.started_at || "").slice(5, 10).replace("-", ".") })),
                  el("span", { class: "history__last", text: s.last_msg ? plain(s.last_msg.content) : "아직 대화가 없어요" }),
                ),
              ),
            )
          : [el("li", { class: "history__empty", text: "아직 상담 기록이 없어요." })]),
      );
      loaded = true;
    } catch (e) {
      list.replaceChildren(el("li", { class: "history__empty", text: "불러오지 못했어요." }));
    }
  }

  // 미리 보기 한 줄: 마크다운 기호와 인용 번호를 뺀 글
  function plain(text) {
    return text.replace(/\[\d{1,2}\]/g, "").replace(/[*_`#>]+/g, "").replace(/\s+/g, " ").trim();
  }

  openBtn.addEventListener("click", () => {
    if (!loaded) fillHistory();
    drawer.showModal();
    openBtn.setAttribute("aria-expanded", "true");
  });
  drawer.addEventListener("close", () => openBtn.setAttribute("aria-expanded", "false"));
  drawer.querySelector("[data-history-close]").addEventListener("click", () => drawer.close());
  drawer.addEventListener("click", (e) => {
    if (e.target === drawer) drawer.close(); // 배경 클릭
  });

  // ── 지식 문서 전문 ───────────────────────────────────
  const dialog = document.querySelector("[data-doc-dialog]");
  dialog.querySelector("[data-doc-close]").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (e) => {
    if (e.target === dialog) dialog.close(); // 바깥(배경) 클릭
  });

  async function openDoc(docId, heading) {
    const title = dialog.querySelector("[data-doc-title]");
    const body = dialog.querySelector("[data-doc-body]");
    title.textContent = "불러오는 중…";
    body.replaceChildren();
    dialog.showModal();
    try {
      const r = await api(`/api/knowledge/${encodeURIComponent(docId)}`);
      if (!r.ok) throw new Error();
      title.textContent = r.data.title;
      if (!r.data.reviewed) body.append(el("p", { class: "doc-dialog__draft", text: "검수 중인 초안 문서예요." }));
      let target = null;
      for (const s of r.data.sections) {
        const h = el("h3", { text: s.heading });
        const div = el("div");
        div.innerHTML = s.html; // 서버가 원시 HTML을 끄고 렌더링한 값
        body.append(h, div);
        if (s.heading === heading) target = h;
      }
      if (target) {
        target.classList.add("is-target");
        // 첫 구역이면 맨 위(초안 안내 포함)를 그대로 보여 준다
        if (target !== body.querySelector("h3")) target.scrollIntoView({ block: "start" });
      }
    } catch (e) {
      title.textContent = "문서를 열 수 없어요";
    }
  }

  loadHistory();
})();
