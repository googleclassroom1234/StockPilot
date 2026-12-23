(() => {
"use strict";
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

function navigate(page) {
  const target = $("#page-" + page);
  if (!target) return;
  $$(".page").forEach(section => section.classList.toggle("active", section === target));
  $$(".nav-link[data-page]").forEach(link => link.classList.toggle("active", link.dataset.page === page));
  const names = {ailab:"AI Lab",portfolio:"Paper portfolio"};
  if ($("#pageName")) $("#pageName").textContent = names[page] || page.charAt(0).toUpperCase() + page.slice(1);
  $("#sidebar")?.classList.remove("open");
  if (location.hash !== "#" + page) history.replaceState(null, "", "#" + page);
}
$("#nav")?.addEventListener("click", event => {
  const link = event.target.closest("[data-page]");
  if (link) { event.preventDefault(); navigate(link.dataset.page); }
});
document.addEventListener("click", event => {
  const link = event.target.closest("[data-goto]");
  if (link) { event.preventDefault(); navigate(link.dataset.goto); }
  const strategy = event.target.closest("[data-strategy]");
  if (strategy) {
    navigate("backtest");
    const select = $("#btStrategy");
    if (select) select.value = strategy.dataset.strategy;
  }
});
$("#menuBtn")?.addEventListener("click", () => $("#sidebar")?.classList.toggle("open"));
const page = location.hash.slice(1);
if (page) navigate(page);
})();