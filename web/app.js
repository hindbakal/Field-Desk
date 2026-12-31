// Field Desk web client: plain JavaScript, no build step. Works on a phone browser.
(() => {
  "use strict";
  const $view = document.getElementById("view");
  const state = {
    lang: localStorage.getItem("fd.lang") || ((navigator.language || "en").startsWith("fr") ? "fr" : "en"),
    token: localStorage.getItem("fd.token"),
    user: JSON.parse(localStorage.getItem("fd.user") || "null"),
  };
  const t = (key) => (I18N[state.lang] && I18N[state.lang][key]) || I18N.en[key] || key;

  // ---------- helpers ----------
  const el = (tag, attrs = {}, ...children) => {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") node.className = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else if (v !== false && v != null) node.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children.flat()) if (c != null) node.append(c instanceof Node ? c : document.createTextNode(String(c)));
    return node;
  };
  const toast = (msg) => {
    const box = document.getElementById("toast");
    box.textContent = msg; box.hidden = false;
    clearTimeout(toast.timer); toast.timer = setTimeout(() => (box.hidden = true), 3500);
  };
  const fmtDate = (iso) => new Date(iso).toLocaleString(state.lang === "fr" ? "fr-CA" : "en-CA", { dateStyle: "medium", timeStyle: "short" });
  const statusPill = (s) => el("span", { class: `pill ${s}` }, t(`status_${s}`));

  async function api(path, { method = "GET", body, form } = {}) {
    const headers = {};
    if (state.token) headers.Authorization = `Bearer ${state.token}`;
    if (body) headers["Content-Type"] = "application/json";
    const res = await fetch(path, { method, headers, body: form || (body && JSON.stringify(body)) });
    if (res.status === 401 && path !== "/api/auth/login") { signOut(); throw new Error(t("signIn")); }
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join(" ") : data.detail;
      throw new Error(detail || res.statusText);
    }
    return res.status === 204 ? null : res.json();
  }

  // Media needs the bearer token, so it is fetched and shown as a local object URL.
  async function mediaUrl(url) {
    const res = await fetch(url, { headers: { Authorization: `Bearer ${state.token}` } });
    return URL.createObjectURL(await res.blob());
  }

  // Upload with progress (fetch has no upload progress, XMLHttpRequest does).
  function uploadFile(storyId, file, caption, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `/api/stories/${storyId}/media`);
      xhr.setRequestHeader("Authorization", `Bearer ${state.token}`);
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
      xhr.onload = () => {
        const data = JSON.parse(xhr.responseText || "{}");
        xhr.status < 300 ? resolve(data) : reject(new Error(data.detail || xhr.statusText));
      };
      xhr.onerror = () => reject(new Error(t("offline")));
      const form = new FormData();
      form.append("file", file); form.append("caption", caption);
      xhr.send(form);
    });
  }

  // ---------- offline outbox for drafts ----------
  const outbox = {
    all: () => JSON.parse(localStorage.getItem("fd.outbox") || "[]"),
    save: (items) => localStorage.setItem("fd.outbox", JSON.stringify(items)),
    add(draft) { const items = outbox.all().filter((d) => d.localId !== draft.localId); items.push(draft); outbox.save(items); },
    async flush() {
      if (!navigator.onLine || !state.token) return;
      const left = [];
      for (const d of outbox.all()) {
        try {
          if (d.id) await api(`/api/stories/${d.id}`, { method: "PATCH", body: d.data });
          else await api("/api/stories", { method: "POST", body: d.data });
        } catch { left.push(d); }
      }
      outbox.save(left);
      if (!left.length) updateNet();
    },
  };

  function updateNet() {
    const net = document.getElementById("net");
    const pending = outbox.all().length;
    net.hidden = navigator.onLine && !pending;
    net.className = "pill offline";
    net.textContent = navigator.onLine ? `${pending} ${t("pending")}` : t("offline");
  }
  window.addEventListener("online", () => { updateNet(); outbox.flush().then(route); });
  window.addEventListener("offline", updateNet);

  // ---------- views ----------
  function signOut() {
    state.token = null; state.user = null;
    localStorage.removeItem("fd.token"); localStorage.removeItem("fd.user");
    location.hash = ""; route();
  }

  function loginView() {
    const email = el("input", { type: "email", autocomplete: "username", required: true });
    const password = el("input", { type: "password", autocomplete: "current-password", required: true });
    const submit = async (e) => {
      e.preventDefault();
      try {
        const data = await api("/api/auth/login", { method: "POST", body: { email: email.value, password: password.value } });
        state.token = data.token; state.user = data.user;
        localStorage.setItem("fd.token", data.token); localStorage.setItem("fd.user", JSON.stringify(data.user));
        location.hash = "#/"; route();
      } catch (err) { toast(err.message); }
    };
    const demo = (addr) => el("button", { type: "button", class: "secondary", onclick: () => { email.value = addr; password.value = "demo1234"; } }, addr);
    return el("form", { class: "card", onsubmit: submit },
      el("h1", {}, t("signIn")),
      el("label", {}, t("email")), email,
      el("label", {}, t("password")), password,
      el("p", {}, el("button", { type: "submit" }, t("signIn"))),
      el("div", { class: "demo" }, t("demoAccounts"), el("br"),
        demo("reporter@example.com"), demo("editor@example.com")));
  }

  function storyCard(s) {
    return el("a", { class: "card story-link", href: `#/story/${s.id}` },
      el("div", { class: "row" }, statusPill(s.status), el("span", { class: "meta" }, fmtDate(s.updated_at))),
      el("h2", {}, s.title),
      el("div", { class: "meta" }, [s.place, `${s.word_count} ${t("words")}`, `${s.media.length} 📎`, state.user.role === "editor" ? s.author.name : null].filter(Boolean).join(" · ")));
  }

  async function homeView() {
    const isEditor = state.user.role === "editor";
    const wrap = el("div", {}, el("h1", {}, isEditor ? t("reviewQueue") : t("myStories")));
    const stories = await api(isEditor ? "/api/review-queue" : "/api/stories");
    if (!stories.length) wrap.append(el("p", { class: "meta" }, isEditor ? t("queueEmpty") : t("noStories")));
    stories.forEach((s) => wrap.append(storyCard(s)));
    if (isEditor) {
      const published = await api("/api/stories?status=published");
      if (published.length) { wrap.append(el("h2", {}, t("status_published"))); published.slice(0, 10).forEach((s) => wrap.append(storyCard(s))); }
    } else {
      wrap.append(el("button", { class: "fab", onclick: newStory }, `+ ${t("newStory")}`));
    }
    return wrap;
  }

  async function newStory() {
    try {
      const s = await api("/api/stories", { method: "POST", body: { title: t("newStory"), language: state.lang } });
      location.hash = `#/story/${s.id}`;
    } catch (err) { toast(err.message); }
  }

  async function storyView(id) {
    const s = await api(`/api/stories/${id}`);
    const isEditor = state.user.role === "editor";
    const editable = isEditor ? ["submitted", "approved"].includes(s.status) : ["draft", "changes_requested"].includes(s.status);
    const wrap = el("div", {}, el("p", {}, el("a", { href: "#/" }, `← ${t("back")}`)),
      el("div", { class: "row" }, statusPill(s.status), el("span", { class: "meta" }, `${s.author.name} · ${fmtDate(s.updated_at)}`)));

    if (s.editor_note && s.status === "changes_requested") wrap.append(el("div", { class: "note" }, el("strong", {}, t("editorNote")), el("br"), s.editor_note));

    const title = el("input", { value: s.title, maxlength: 200, disabled: !editable });
    const body = el("textarea", { disabled: !editable }); body.value = s.body;
    const place = el("input", { value: s.place, disabled: !editable });
    const coords = { latitude: s.latitude, longitude: s.longitude };
    const coordsText = el("span", { class: "meta" }, s.latitude != null ? `${s.latitude.toFixed(4)}, ${s.longitude.toFixed(4)}` : "");
    const locate = el("button", { type: "button", class: "secondary", hidden: isEditor, disabled: !editable || !navigator.geolocation, onclick: () => {
      coordsText.textContent = t("locating");
      navigator.geolocation.getCurrentPosition((p) => {
        coords.latitude = +p.coords.latitude.toFixed(6); coords.longitude = +p.coords.longitude.toFixed(6);
        coordsText.textContent = `${coords.latitude}, ${coords.longitude}`;
      }, () => (coordsText.textContent = t("locationFailed")), { enableHighAccuracy: true, timeout: 15000 });
    } }, `📍 ${t("useLocation")}`);

    const save = async () => {
      const data = { title: title.value, body: body.value, place: place.value, ...coords };
      if (!navigator.onLine) { outbox.add({ localId: `s${s.id}`, id: s.id, data }); updateNet(); toast(t("savedOffline")); return false; }
      try { await api(`/api/stories/${s.id}`, { method: "PATCH", body: data }); toast(t("saved")); return true; }
      catch (err) { toast(err.message); return false; }
    };

    wrap.append(el("div", { class: "card" },
      el("label", {}, t("headline")), title,
      el("label", {}, t("story")), body,
      el("label", {}, t("place")), place,
      el("div", { class: "row", style: "margin-top:.6rem" }, locate, coordsText)));

    // media
    const grid = el("div", { class: "media-grid" });
    for (const m of s.media) {
      const fig = el("figure", {});
      mediaUrl(m.url).then((src) => fig.prepend(m.kind === "video" ? el("video", { src, controls: true, preload: "metadata" }) : el("img", { src, alt: m.caption || m.original_name })));
      fig.append(el("figcaption", {}, m.caption || m.original_name));
      if (editable && !isEditor) fig.append(el("button", { class: "danger", onclick: async () => { await api(`/api/media/${m.id}`, { method: "DELETE" }); route(); } }, t("remove")));
      grid.append(fig);
    }
    const mediaCard = el("div", { class: "card" }, el("h2", {}, t("media")), grid);
    if (editable && !isEditor) {
      const caption = el("input", { placeholder: t("caption"), maxlength: 300 });
      const bar = el("progress", { max: 1, value: 0, hidden: true });
      const picker = el("input", { type: "file", accept: "image/*,video/*", multiple: true, onchange: async () => {
        await save();
        for (const file of picker.files) {
          bar.hidden = false; bar.value = 0; toast(`${t("uploading")} ${file.name}`);
          try { await uploadFile(s.id, file, caption.value, (p) => (bar.value = p)); }
          catch (err) { toast(err.message); }
        }
        toast(t("uploaded")); route();
      } });
      mediaCard.append(el("label", {}, t("addMedia")), picker, caption, bar);
    }
    wrap.append(mediaCard);

    if (!isEditor && editable && s.missing.length) wrap.append(el("div", { class: "missing" }, el("strong", {}, t("beforeSubmit")), el("ul", {}, s.missing.map((m) => el("li", {}, t(`missing_${m}`))))));

    // history
    wrap.append(el("div", { class: "card" }, el("h2", {}, t("history")), el("ul", { class: "timeline" },
      s.events.map((e) => el("li", {}, el("strong", {}, e.actor_name), " ", t(`action_${e.action}`), el("div", { class: "meta" }, fmtDate(e.created_at)), e.note ? el("div", {}, `“${e.note}”`) : null)))));

    // actions
    const act = async (action, note = "") => {
      if (editable && !(await save())) return;
      try { await api(`/api/stories/${s.id}/actions`, { method: "POST", body: { action, note } }); toast(t(action === "submit" ? "submitted" : `status_${action === "approve" ? "approved" : action === "publish" ? "published" : "changes_requested"}`)); route(); }
      catch (err) { toast(err.message); }
    };
    const bar = el("div", { class: "actions" });
    if (!isEditor && editable) {
      bar.append(el("button", { class: "secondary", onclick: save }, t("save")), el("button", { onclick: () => act("submit") }, t("submit")));
      if (s.status === "draft") bar.append(el("button", { class: "danger", onclick: async () => { if (confirm(t("confirmDelete"))) { await api(`/api/stories/${s.id}`, { method: "DELETE" }); location.hash = "#/"; } } }, t("deleteDraft")));
    }
    if (isEditor) {
      if (editable) bar.append(el("button", { class: "secondary", onclick: save }, t("saveEdits")));
      if (s.status === "submitted") bar.append(el("button", { onclick: () => act("approve") }, t("approve")));
      if (s.status === "approved") bar.append(el("button", { onclick: () => act("publish") }, t("publish")));
      if (["submitted", "approved"].includes(s.status)) bar.append(el("button", { class: "danger", onclick: () => { const n = prompt(t("notePrompt")); if (n) act("request_changes", n); } }, t("requestChanges")));
    }
    if (bar.children.length) wrap.append(bar);
    return wrap;
  }

  // ---------- router ----------
  async function route() {
    document.documentElement.lang = state.lang;
    document.getElementById("lang").textContent = state.lang === "en" ? "FR" : "EN";
    document.getElementById("logout").hidden = !state.token;
    document.querySelectorAll("[data-i18n]").forEach((n) => (n.textContent = t(n.dataset.i18n)));
    updateNet();
    let view;
    try {
      if (!state.token) view = loginView();
      else {
        const match = location.hash.match(/^#\/story\/(\d+)/);
        view = match ? await storyView(+match[1]) : await homeView();
      }
    } catch (err) { view = el("div", { class: "card" }, err.message); }
    $view.replaceChildren(view);
  }

  document.getElementById("lang").addEventListener("click", () => {
    state.lang = state.lang === "en" ? "fr" : "en"; localStorage.setItem("fd.lang", state.lang); route();
  });
  document.getElementById("logout").addEventListener("click", signOut);
  window.addEventListener("hashchange", route);
  outbox.flush().finally(route);
})();
