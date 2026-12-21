/*
 * OLMS front-end behaviour. No inline scripts anywhere: everything hangs off data-* attributes.
 */
(function () {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const finePointer = window.matchMedia("(pointer: fine)").matches;

  function csrf() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    if (m) return decodeURIComponent(m[1]);
    const input = $("input[name=csrfmiddlewaretoken]");
    return input ? input.value : "";
  }
  async function postForm(form) {
    const res = await fetch(form.action, {
      method: "POST",
      body: new FormData(form),
      headers: { "X-Requested-With": "XMLHttpRequest", "X-CSRFToken": csrf(), Accept: "application/json" },
      credentials: "same-origin",
    });
    if (!res.ok) throw new Error("Request failed: " + res.status);
    return res.json();
  }
  function toast(text, kind = "success") {
    const box = $("#toasts");
    if (!box) return;
    const el = document.createElement("div");
    el.className = "toast";
    el.setAttribute("role", "status");
    const colors = { success: "text-emerald-500", error: "text-rose-500", info: "text-sky-500" };
    el.innerHTML = '<span class="mt-0.5 shrink-0 ' + (colors[kind] || colors.info) + '">●</span><p class="flex-1"></p>';
    el.querySelector("p").textContent = text;
    box.appendChild(el);
    dismissLater(el, 3500);
  }
  function dismiss(el) { el.classList.add("is-leaving"); setTimeout(() => el.remove(), 320); }
  function dismissLater(el, ms) { setTimeout(() => dismiss(el), ms); }

  // ---------------------------------------------------------------- theme
  $$("[data-theme-toggle]").forEach((btn) => btn.addEventListener("click", () => {
    const dark = document.documentElement.classList.toggle("dark");
    try { localStorage.setItem("olms-theme", dark ? "dark" : "light"); } catch (e) {}
  }));

  // ---------------------------------------------------------------- toasts
  $$("[data-toast]").forEach((el, i) => {
    $("[data-toast-close]", el)?.addEventListener("click", () => dismiss(el));
    dismissLater(el, 5000 + i * 600);
  });

  // ------------------------------------------------------------- dropdowns
  $$("[data-dropdown]").forEach((dd) => {
    const trigger = $("[data-dropdown-trigger]", dd), menu = $("[data-dropdown-menu]", dd);
    const close = () => { menu.classList.add("hidden"); trigger.setAttribute("aria-expanded", "false"); };
    trigger.addEventListener("click", (e) => {
      e.stopPropagation();
      const open = menu.classList.toggle("hidden") === false;
      trigger.setAttribute("aria-expanded", String(open));
    });
    document.addEventListener("click", (e) => { if (!dd.contains(e.target)) close(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
  });

  // ---------------------------------------------------------- mobile drawer
  const drawer = $("[data-drawer]");
  if (drawer) {
    const openBtn = $("[data-drawer-open]");
    const open = () => { drawer.classList.remove("hidden"); openBtn?.setAttribute("aria-expanded", "true"); document.body.style.overflow = "hidden"; $("a, button, input", drawer.querySelector("aside"))?.focus(); };
    const close = () => { drawer.classList.add("hidden"); openBtn?.setAttribute("aria-expanded", "false"); document.body.style.overflow = ""; };
    openBtn?.addEventListener("click", open);
    $$("[data-drawer-close]", drawer).forEach((b) => b.addEventListener("click", close));
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !drawer.classList.contains("hidden")) close(); });
    window.addEventListener("resize", () => { if (window.innerWidth >= 1024) close(); });
  }

  // ------------------------------------------------------------ reveal
  const revealEls = $$("[data-reveal]");
  if ("IntersectionObserver" in window && !reduceMotion) {
    const io = new IntersectionObserver((entries) => entries.forEach((en) => {
      if (en.isIntersecting) { en.target.classList.add("is-visible"); io.unobserve(en.target); }
    }), { rootMargin: "0px 0px -8% 0px", threshold: 0.05 });
    revealEls.forEach((el, i) => { el.style.transitionDelay = Math.min(i % 6, 5) * 60 + "ms"; io.observe(el); });
  } else revealEls.forEach((el) => el.classList.add("is-visible"));

  // -------------------------------------------------------------- 3D tilt
  if (finePointer && !reduceMotion) {
    $$("[data-tilt]").forEach((card) => {
      card.addEventListener("pointermove", (e) => {
        const r = card.getBoundingClientRect();
        const x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
        card.style.transform = `perspective(900px) rotateX(${(-y * 7).toFixed(2)}deg) rotateY(${(x * 9).toFixed(2)}deg) translateY(-4px)`;
      });
      card.addEventListener("pointerleave", () => { card.style.transform = ""; });
    });
    const stack = $("[data-hero-stack]");
    if (stack) {
      window.addEventListener("pointermove", (e) => {
        const x = e.clientX / window.innerWidth - 0.5, y = e.clientY / window.innerHeight - 0.5;
        stack.style.transform = `rotateX(${12 - y * 10}deg) rotateY(${-18 + x * 16}deg)`;
      }, { passive: true });
    }
  }

  // ------------------------------------------------------------- counters
  if (!reduceMotion) {
    $$("[data-count]").forEach((el) => {
      const target = parseInt(el.dataset.count, 10) || 0;
      if (target < 2) return;
      const t0 = performance.now(), dur = 1200;
      const step = (now) => {
        const p = Math.min((now - t0) / dur, 1);
        el.textContent = Math.round(target * (1 - Math.pow(1 - p, 3))).toLocaleString();
        if (p < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    });
  }

  // ------------------------------------------------------- password toggle
  $$("[data-password-toggle]").forEach((btn) => btn.addEventListener("click", () => {
    const input = btn.parentElement.querySelector("input");
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
    btn.classList.toggle("text-brand-500", show);
  }));

  // ---------------------------------------------------------- confirm
  document.addEventListener("submit", (e) => {
    const msg = e.target.dataset && e.target.dataset.confirm;
    if (msg && !window.confirm(msg)) e.preventDefault();
  }, true);

  // ------------------------------------------- video thumbnail fallback
  // If a remote video thumbnail can't load, show the generated gradient cover instead.
  $$("img[data-video-thumb]").forEach((img) => {
    const fail = () => {
      const box = img.parentElement;
      box.classList.add("cover-gen");
      if (!box.style.getPropertyValue("--h")) box.style.setProperty("--h", "250");
      img.remove();
    };
    if (img.complete && img.naturalWidth === 0) fail();
    else img.addEventListener("error", fail);
  });

  // ---------------------------------------------------------- copy
  $$("[data-copy]").forEach((btn) => btn.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(btn.dataset.copy); toast("Copied to clipboard"); }
    catch (e) { toast("Copy failed — select and copy manually", "error"); }
  }));
  $$("[data-print]").forEach((btn) => btn.addEventListener("click", () => window.print()));

  // ---------------------------------------------------------- wishlist (AJAX)
  $$("[data-wishlist-form]").forEach((form) => form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await postForm(form);
      const btn = $("button", form);
      btn.classList.toggle("is-saved", data.saved);
      btn.setAttribute("aria-pressed", String(data.saved));
      const label = $("[data-wishlist-label]", form);
      if (label) label.textContent = data.saved ? "Saved" : "Save";
      toast(data.saved ? "Saved to your wishlist" : "Removed from wishlist", data.saved ? "success" : "info");
    } catch (err) { form.submit(); }
  }));

  // ----------------------------------------------------- lesson complete (AJAX)
  $$("[data-complete-form]").forEach((form) => form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = $("button", form);
    btn.disabled = true;
    try {
      const data = await postForm(form);
      form.classList.toggle("is-done", data.completed);
      $("[data-complete-label]", form).textContent = data.completed ? "Completed" : "Mark as complete";
      $$("[data-progress-bar]").forEach((b) => { b.style.width = data.percent + "%"; });
      $$("[data-progress-text]").forEach((t) => { t.textContent = data.percent + "%"; });
      const item = $(`[data-lesson-item="${form.dataset.lesson}"]`);
      if (item) item.classList.toggle("is-done", data.completed);
      if (data.certificate_url && data.percent === 100) {
        toast("🎉 Course complete! Your certificate is ready.");
        const c = $("[data-cert-link]");
        if (c) { c.href = data.certificate_url; c.classList.remove("hidden"); }
      } else toast(data.completed ? "Lesson completed" : "Marked as not complete", data.completed ? "success" : "info");
    } catch (err) { form.submit(); }
    btn.disabled = false;
  }));

  // ---------------------------------------------------------- star input
  $$("[data-star-input]").forEach((group) => {
    const labels = $$("label", group);
    const paint = (n) => labels.forEach((l) => l.classList.toggle("is-on", parseInt(l.dataset.value, 10) <= n));
    const checked = () => { const c = $("input:checked", group); return c ? parseInt(c.value, 10) : 0; };
    labels.forEach((l) => {
      l.addEventListener("mouseenter", () => paint(parseInt(l.dataset.value, 10)));
      l.addEventListener("click", () => setTimeout(() => paint(checked()), 0));
    });
    group.addEventListener("mouseleave", () => paint(checked()));
    paint(checked());
  });

  // ------------------------------------------------- material form switching
  const typeSelect = $("[data-material-type] select, select[name=material_type]");
  if (typeSelect) {
    const sync = () => {
      const v = typeSelect.value;
      $$("[data-for-type]").forEach((el) => { el.hidden = el.dataset.forType.split(" ").indexOf(v) === -1; });
    };
    typeSelect.addEventListener("change", sync);
    sync();
  }

  // ---------------------------------------------------------- image preview
  $$("input[type=file][accept^='image']").forEach((input) => input.addEventListener("change", () => {
    const img = $(input.dataset.preview || "[data-image-preview]");
    if (img && input.files[0]) { img.src = URL.createObjectURL(input.files[0]); img.classList.remove("hidden"); }
  }));

  // ---------------------------------------------------------- chat
  const chat = $("[data-chat]");
  if (chat) {
    const list = $("[data-chat-list]", chat);
    const form = $("[data-chat-form]");
    const textarea = form ? $("textarea", form) : null;
    let lastId = parseInt(chat.dataset.lastId || "0", 10);
    const scrollDown = (smooth) => list.scrollTo({ top: list.scrollHeight, behavior: smooth ? "smooth" : "auto" });
    const render = (m) => {
      if (m.id <= lastId) return;
      lastId = m.id;
      $("[data-chat-empty]", list)?.remove();
      const row = document.createElement("div");
      row.className = "flex gap-2 items-end " + (m.mine ? "justify-end" : "justify-start");
      row.innerHTML = (m.mine ? "" : '<span class="avatar h-8 w-8 text-[0.6rem]"></span>') +
        '<div class="flex flex-col ' + (m.mine ? "items-end" : "items-start") + '"><div class="bubble ' + (m.mine ? "bubble-me" : "bubble-them") + '"></div><span class="mt-1 text-[0.7rem] text-ink-mute"></span></div>';
      if (!m.mine) row.querySelector(".avatar").textContent = m.initials;
      row.querySelector(".bubble").innerHTML = m.html; // server-escaped
      row.querySelector("span.mt-1").textContent = m.time;
      list.appendChild(row);
    };
    scrollDown(false);

    if (textarea) {
      const grow = () => { textarea.style.height = "auto"; textarea.style.height = Math.min(textarea.scrollHeight, 180) + "px"; };
      textarea.addEventListener("input", grow);
      textarea.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
      });
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!textarea.value.trim()) return;
        const btn = $("button[type=submit]", form);
        btn.disabled = true;
        try {
          const data = await postForm(form);
          if (data.ok) { render(data.message); textarea.value = ""; grow(); scrollDown(true); }
        } catch (err) { toast("Message not sent. Check your connection.", "error"); }
        btn.disabled = false;
        textarea.focus();
      });
    }

    const pollUrl = chat.dataset.pollUrl;
    const poll = async () => {
      if (document.hidden) return;
      try {
        const res = await fetch(pollUrl + "?after=" + lastId, { headers: { Accept: "application/json" }, credentials: "same-origin" });
        if (!res.ok) return;
        const data = await res.json();
        if (data.messages.length) {
          const nearBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 120;
          data.messages.forEach(render);
          if (nearBottom) scrollDown(true);
        }
      } catch (e) { /* offline: try again next tick */ }
    };
    setInterval(poll, 4000);
  }
})();
