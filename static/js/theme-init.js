/* Runs in <head> before first paint so the saved theme applies with no flash. */
(function () {
  var d = document.documentElement, t = null;
  d.classList.remove("no-js");
  try { t = localStorage.getItem("olms-theme"); } catch (e) {}
  if (t !== "light" && t !== "dark") {
    t = window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }
  if (t === "dark") d.classList.add("dark"); else d.classList.remove("dark");
})();
