// CSRF
function getCookie(name){
  const m = document.cookie.match('(^|;)\\s*' + name + '\\s*=\\s*([^;]+)');
  return m ? m.pop() : '';
}

(function(){
  const form = document.getElementById('mansaeForm');
  const y = document.getElementById('signupBirthyear');
  const mo = document.getElementById('signupBirthmonth');
  const d = document.getElementById('signupBirthday');
  const hiddenDate = document.getElementById('id_birth_date');
  const timeInput = document.getElementById('signupBirthtime');
  const unknown = document.getElementById('id_unknown_birth_time');

  const nameInput = document.getElementById('signupName');
  const emailInput = document.getElementById('signupEmail');
  const pwdInput = document.getElementById('signupPasswordUI');

  function pad2(n){ n = String(n||''); return n.length===1 ? ('0'+n) : n; }

  function toggleTime(){
    if(!timeInput) return;
    if(unknown && unknown.checked){ timeInput.value=''; timeInput.disabled = true; }
    else { timeInput.disabled = false; }
  }
  if(unknown){
    unknown.addEventListener('change', toggleTime);
    toggleTime();
  }

  form.addEventListener('submit', async function(e){
    e.preventDefault();

    // YYYY-MM-DD
    const yyyy = (y && y.value || '').trim();
    const mm   = pad2(mo && mo.value || '');
    const dd   = pad2(d && d.value || '');

    if(!(yyyy && mm && dd)){
      alert('생년월일을 모두 입력해 주세요.');
      return;
    }
    hiddenDate.value = `${yyyy}-${mm}-${dd}`;

    // 간단 검증
    const email = (emailInput?.value || '').trim();
    const password = (pwdInput?.value || '');
    if(!email){ alert('이메일을 입력해 주세요.'); return; }
    if(!password){ alert('비밀번호를 입력해 주세요.'); return; }

    const payload = {
      name: (nameInput?.value || '').trim(),
      email,
      password,                     // ← API로 함께 전송
      birth_date: hiddenDate.value,
      birth_time: (unknown && unknown.checked) ? '' : (timeInput?.value || '').trim(),
      gender: document.getElementById('id_gender')?.value || 'M',
      calendar_type: document.getElementById('id_calendar_type')?.value || 'SOLAR',
      source: 'new_mansae'
    };

    try{
      const res = await fetch('/api/mansae', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCookie('csrftoken')
        },
        body: JSON.stringify(payload)
      });
      if(!res.ok){
        const text = await res.text();
        throw new Error(text || '요청 실패');
      }
      const data = await res.json().catch(()=> ({}));
      console.log('API 응답:', data);
      alert('요청이 전송되었습니다.');
      // 필요시 이동: location.href = '/mansae/result';
    }catch(err){
      console.error(err);
      alert('전송 중 오류가 발생했습니다.');
    }
  });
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
  toggleBirthTime();
  chk.addEventListener('change', toggleBirthTime);

  const form = timeInput.form;
  if (form) {
    form.addEventListener('submit', function () {
      if (chk.checked) timeInput.value = '';
    });
  }
})();
// 저장 아이콘을 누르면 폼 제출
(function () {
  const form = document.getElementById('profileForm');
  if (!form) return;

  const arrowBtn = document.querySelector('.profile_arrow');
  const bubble = document.querySelector('.profile_bubble');

  const submit = () => form.requestSubmit ? form.requestSubmit() : form.submit();
  if (arrowBtn) arrowBtn.addEventListener('click', submit);
  if (bubble)   bubble.addEventListener('click', submit);

  // 출생시간 '모름' 체크 시 시간 입력 비활성화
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
  toggleBirthTime();
  chk.addEventListener('change', toggleBirthTime);

  // 제출 전에 다시 한 번 비우기 (안전)
  form.addEventListener('submit', () => {
    if (chk.checked) timeInput.value = '';
  });
})();