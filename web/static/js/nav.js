// 좁은 화면의 상단 메뉴(<details>)를 Esc로 닫고 포커스를 "메뉴" 버튼으로 돌려준다.
// 스크립트가 없어도 메뉴는 열고 닫을 수 있다 (summary를 다시 누르면 닫힘).
(function () {
  const menu = document.querySelector(".nav-toggle");
  if (!menu) return;

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !menu.open) return;
    menu.open = false;
    menu.querySelector("summary").focus();
  });
})();
