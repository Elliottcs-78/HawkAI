(() => {
  "use strict";

  const params = new URLSearchParams(location.search);
  const PID = (params.get("pid") || "").slice(0, 64);

  const $ = (id) => document.getElementById(id);
  const VIEWS = { home: "viewHome", results: "viewResults", study: "viewStudy", share: "viewShare", talk: "viewTalk" };

  const SESSION = (() => {
    const make = () => (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2));
    try {
      let id = sessionStorage.getItem("hawkai-session");
      if (!id) { id = make(); sessionStorage.setItem("hawkai-session", id); }
      return id;
    } catch { return make(); }
  })();

  const state = {
    view: "home",
    results: null,      // last list the student saw: { kind, from, noticed, wrote, stories }
    current: -1,
    pages: {},          // story id -> story page
    talks: {},          // story id -> { history, suggestions }
    seen: new Set(),
    controller: null,
  };

  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else if (k === "html") node.innerHTML = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children.flat()) if (c != null && c !== false) node.append(c);
    return node;
  }

  const icon = (d) => el("span", { html: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>` }).firstChild;
  const ARROW = "M5 12h14M13 6l6 6-6 6";
  const ICONS = {
    similar: "M4 7h11M4 12h16M4 17h8",
    different: "M7 4v16M17 4v16M3 9h8M13 15h8",
    share: "M12 20h9M16.5 3.5a2.1 2.1 0 1 1 3 3L7 19l-4 1 1-4z",
    ask: "M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z",
  };

  const SOURCE_TAGS = {
    "N+G": '<span class="src src-ng">Story + general knowledge</span>',
    "N": '<span class="src src-n">From the story</span>',
    "G": '<span class="src src-g">General knowledge</span>',
  };

  function visible(text) {
    const cut = text.indexOf("<<");
    return cut === -1 ? text : text.slice(0, cut);
  }

  function renderMarkdown(text) {
    const html = DOMPurify.sanitize(marked.parse(visible(text), { breaks: false, gfm: true }));
    return html.replace(/\[(N\+G|N|G)\]/g, (_, tag) => SOURCE_TAGS[tag]);
  }

  function topicList(topics) {
    return topics.length < 3 ? topics.join(" and ") : `${topics.slice(0, -1).join(", ")} and ${topics.at(-1)}`;
  }

  const noteText = (topics) => (topics && topics.length ? `Content note: this narrative discusses ${topicList(topics)}.` : "");

  function status(text) {
    return el("div", { class: "status", role: "status" }, el("span", { class: "spinner", "aria-hidden": "true" }), el("span", { text }));
  }

  function errorBlock(message, retry) {
    return el("div", { class: "error", role: "alert" }, el("span", { text: message }),
      retry ? el("button", { type: "button", class: "link-btn", text: "Try again", onclick: (e) => { e.currentTarget.closest(".error").remove(); retry(); } }) : null);
  }

  // ---- busy state ------------------------------------------------------------------------
  const isBusy = () => document.body.classList.contains("busy");

  function setBusy(on) {
    document.body.classList.toggle("busy", on);
    $("sendBtn").textContent = on ? "Stop" : "Ask";
    $("sendBtn").classList.toggle("stop", on);
    document.querySelectorAll(".chip, .essay, .action, .suggest button, #shareBtn, .other-link").forEach((b) => (b.disabled = on));
    updateButtons();
  }

  function updateButtons() {
    $("sendBtn").disabled = !isBusy() && !$("input").value.trim();
  }

  function begin() {
    state.controller?.abort();
    const ctrl = new AbortController();
    state.controller = ctrl;
    setBusy(true);
    return ctrl;
  }

  function end(ctrl) {
    if (state.controller !== ctrl) return;
    state.controller = null;
    setBusy(false);
  }

  const stop = () => state.controller?.abort();

  // ---- views and history -----------------------------------------------------------------
  const BACK_LABEL = { results: "Home", study: "All stories", share: "Back", talk: "Back to the story" };

  function show(view, push = true) {
    state.view = view;
    document.body.dataset.view = view;
    for (const [name, id] of Object.entries(VIEWS)) $(id).hidden = name !== view;
    $("dock").hidden = view !== "talk";
    $("barBackLabel").textContent = view === "results" && state.fromStory ? "Back to the story" : BACK_LABEL[view] || "Back";
    if (view === "talk") $("input").placeholder = "Ask about this story or the sociological imagination";
    if (push) history.pushState({ view, current: state.current }, "");
    window.scrollTo({ top: 0 });
  }

  window.addEventListener("popstate", (e) => {
    const s = e.state || { view: "home" };
    stop();
    const list = state.results?.stories || [];
    if ((s.view === "study" || s.view === "talk") && list[s.current]) {
      state.current = s.current;
      if (s.view === "talk" && state.pages[list[s.current].id]) return openTalk(false);
      return openStory(s.current, false);
    }
    if (s.view === "results" && !state.results) return show("home", false);
    show(s.view, false);
  });

  function goBack() {
    stop();
    if (state.view === "talk") return openStory(state.current);
    if (state.view === "study" && state.results) return show("results");
    if (state.view === "results" && state.fromStory) return history.back();
    if (state.view === "share" && history.state && history.length > 1) return history.back();
    goHome();
  }

  function goHome() {
    stop();
    show("home");
    $("homeInput").focus({ preventScroll: true });
  }

  // ---- talking to the server -------------------------------------------------------------
  async function postJSON(url, body, signal) {
    const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...body, session_id: SESSION, pid: PID }), signal });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `The server answered with status ${res.status}.`);
    return data;
  }

  async function stream(url, body, { onDelta, signal }) {
    const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...body, session_id: SESSION, pid: PID }), signal });
    if (!res.ok || !res.body) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.error || `The server answered with status ${res.status}.`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "", done = null;
    for (;;) {
      const { value, done: finished } = await reader.read();
      if (finished) break;
      buffer += decoder.decode(value, { stream: true });
      let nl;
      while ((nl = buffer.indexOf("\n")) !== -1) {
        const line = buffer.slice(0, nl).trim();
        buffer = buffer.slice(nl + 1);
        if (!line) continue;
        const evt = JSON.parse(line);
        if (evt.type === "delta") onDelta(evt.text);
        else if (evt.type === "done") done = evt;
        else if (evt.type === "error") throw new Error(evt.message);
      }
    }
    if (!done) throw new Error("The answer was cut off. Try again.");
    return done;
  }

  // ---- loading a list of stories ----------------------------------------------------------
  async function loadList(url, body, waitText, meta = {}) {
    stop();
    state.fromStory = !!meta.fromStory;
    $("rLabel").textContent = "";
    $("rTitle").textContent = meta.loadingTitle || "Finding stories";
    const wait = status(waitText);
    $("rBody").replaceChildren(wait);
    show("results");
    const slow = setTimeout(() => { wait.lastChild.textContent = "Choosing the stories that fit best"; }, 2800);
    const ctrl = begin();
    try {
      const data = await postJSON(url, { ...body, seen: [...state.seen] }, ctrl.signal);
      state.results = { kind: data.intent || data.kind, from: data.from || "", noticed: data.noticed || "", wrote: meta.wrote || "", stories: data.stories || [] };
      state.current = -1;
      state.results.stories.forEach((s) => state.seen.add(s.id));
      renderResults();
    } catch (err) {
      if (err.name === "AbortError") $("rBody").replaceChildren(el("p", { class: "note", text: "Stopped." }));
      else $("rBody").replaceChildren(errorBlock(err.message, () => loadList(url, body, waitText, meta)));
    } finally {
      clearTimeout(slow);
      end(ctrl);
    }
  }

  function start(message) {
    message = message.trim();
    if (!message) return;
    $("homeInput").value = "";
    $("topInput").value = "";
    $("topInput").blur();
    loadList("/api/start", { message }, "Reading your message", { wrote: message });
  }

  const HEADINGS = {
    definition: ["Sociological imagination", "What is the sociological imagination?"],
    explore: ["Start here", "Stories to start with"],
    own_story: ["Your experience", "Stories connected to your experience"],
    similar: ["Similar stories", ""],
    different: ["Different stories", "The same idea, through a different structure"],
  };

  function renderResults() {
    const r = state.results;
    const [label, title] = HEADINGS[r.kind] || HEADINGS.explore;
    $("rLabel").textContent = label;
    $("rTitle").textContent = r.kind === "similar" ? `Stories like “${r.from}”` : title;

    const intro = [];
    if (r.kind === "definition") {
      intro.push(el("div", { class: "def-lead" },
        el("p", { text: document.querySelector(".study-aside .def-text").textContent }),
        el("p", { class: "def-lead-hint", text: "The best way to understand it is to see it in a real experience. Here are three by UNCW students." })));
    }
    if (r.kind === "own_story") {
      if (r.wrote) intro.push(el("div", { class: "you-wrote" }, el("p", { class: "label", text: "You wrote" }), el("p", { class: "you-wrote-text", text: r.wrote })));
      if (r.noticed) intro.push(el("p", { class: "noticed", text: r.noticed }));
    }

    const n = r.stories.length;
    const side = el("aside", { class: "results-side" },
      el("div", { class: "definition" },
        r.kind === "definition" ? null : el("p", { class: "label", text: "Sociological imagination" }),
        r.kind === "definition" ? null : el("p", { class: "def-text", text: document.querySelector(".study-aside .def-text").textContent }),
        el("p", { class: "def-hint", text: "Choose a story to read the student's experience in their own words, then see how a larger social structure shaped it." })));

    const list = n ? el("ul", { class: "essay-list" }, r.stories.map((s, i) => el("li", {}, storyCard(s, i)))) :
      el("p", { class: "note", text: "No new stories are left for this. Try something else." });

    $("rBody").replaceChildren(el("div", { class: "results-grid" }, side,
      el("div", { class: "results-main" }, ...intro,
        el("h2", { class: "results-count" }, `${n} ${n === 1 ? "story" : "stories"} by UNCW students`), list,
        n ? el("p", { class: "more-row" }, el("button", { type: "button", class: "link-btn", text: "Ask something else", onclick: () => { goHome(); } })) : null)));
  }

  function tags(structures) {
    return el("span", { class: "tags" }, structures.map((s) => el("span", { class: "tag", text: s })));
  }

  const CLOSENESS = { close: "Close match", pattern: "Same pattern, different situation" };

  function storyCard(s, i) {
    return el("button", { type: "button", class: "essay", onclick: () => openStory(i, true, state.results.kind) },
      el("span", { class: "essay-body" },
        el("span", { class: "essay-title", text: s.title }),
        el("span", { class: "essay-preview", text: s.preview }),
        tags(s.structures),
        s.reason ? el("span", { class: "reason" },
          el("span", { class: "reason-head" }, el("span", { text: "How it connects" }),
            s.closeness ? el("span", { class: `closeness ${s.closeness}`, text: CLOSENESS[s.closeness] }) : null),
          el("span", { class: "reason-text", text: s.reason })) : null,
        s.content_note && s.content_note.length ? el("span", { class: "essay-note", text: noteText(s.content_note) }) : null),
      icon(ARROW));
  }

  // ---- the story page --------------------------------------------------------------------
  async function openStory(i, push = true, via = "") {
    const list = state.results?.stories || [];
    const card = list[i];
    if (!card) return;
    stop();
    state.current = i;
    navFor(i);
    $("studyTitle").textContent = card.title;
    $("studyTags").replaceChildren(tags(card.structures));
    $("sideNote").textContent = noteText(card.content_note);
    $("sideNote").hidden = !card.content_note || !card.content_note.length;
    show("study", push);
    const cached = state.pages[card.id];
    if (cached) return renderStory(cached);
    $("studyMain").replaceChildren(status("Opening the story"));
    const ctrl = begin();
    try {
      const page = await postJSON("/api/story", { story_id: card.id, via }, ctrl.signal);
      state.pages[card.id] = page;
      if (state.results?.stories[state.current]?.id === card.id) renderStory(page);
    } catch (err) {
      if (err.name !== "AbortError") $("studyMain").replaceChildren(errorBlock(err.message, () => openStory(i, false, via)));
    } finally {
      end(ctrl);
    }
  }

  function navFor(i) {
    const list = state.results.stories;
    $("studyPos").textContent = `${i + 1} of ${list.length}`;
    pagerButton($("prevBtn"), list[i - 1], "Previous story");
    pagerButton($("nextBtn"), list[i + 1], "Next story");
    $("narrList").replaceChildren(...list.map((x, j) => el("li", {},
      el("button", { type: "button", class: j === i ? "current" : "", "aria-current": j === i ? "true" : null, onclick: () => j !== state.current && openStory(j) },
        el("span", { class: "narr-num", text: String(j + 1) }),
        el("span", { class: "narr-text" }, el("span", { class: "narr-title", text: x.title }))))));
  }

  function pagerButton(btn, o, label) {
    btn.hidden = !o;
    if (!o) return;
    const back = btn.id === "prevBtn";
    const arrow = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${back ? "M19 12H5M11 6l-6 6 6 6" : ARROW}"/></svg>`;
    btn.replaceChildren(el("span", { class: "pager-dir", html: back ? arrow + label : label + arrow }), el("span", { class: "pager-title", text: o.title }));
  }

  const normalise = (s) => s.replace(/[‘’]/g, "'").replace(/[“”]/g, '"');

  function phrasePattern(phrase) {
    let src = "";
    for (const ch of phrase) {
      if ("'’‘".includes(ch)) src += "['’‘]";
      else if ('"“”'.includes(ch)) src += '["“”]';
      else if (/\s/.test(ch)) src += "\\s+";
      else src += ch.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    }
    return new RegExp(src, "i");
  }

  function highlighted(text, phrases) {
    const p = el("p");
    let rest = text;
    const pats = phrases.map(phrasePattern);
    for (;;) {
      let best = null;
      for (const re of pats) {
        const m = re.exec(rest);
        if (m && (!best || m.index < best.index)) best = m;
      }
      if (!best) break;
      p.append(rest.slice(0, best.index), el("mark", { text: best[0] }));
      rest = rest.slice(best.index + best[0].length);
    }
    p.append(rest);
    return p;
  }

  function renderStory(page) {
    const paras = page.text.split(/\n{2,}/).map((t) => t.replace(/\s*\n\s*/g, " ").trim()).filter(Boolean);
    const hasMarks = page.key_phrases && page.key_phrases.length;

    const experience = el("section", { class: "exp", "aria-labelledby": "expHead" },
      el("h2", { class: "sec-head", id: "expHead", text: "In the student's own words" }),
      el("div", { class: "exp-text" }, paras.map((t) => highlighted(t, page.key_phrases || []))),
      hasMarks ? el("p", { class: "quote-key" }, el("i", { "aria-hidden": "true" }), "Highlighted: where the social structure shows up in the student's life.") : null,
      el("div", { class: "exp-links" },
        el("button", { type: "button", class: "link-btn", onclick: () => openReader(page) }, "Read the full narrative", icon(ARROW)),
        ...(page.others || []).map((o) => el("button", { type: "button", class: "link-btn other-link", onclick: () => openOther(o.id) }, `Their other experience: ${o.title}`, icon(ARROW)))));

    const levels = [
      ["Micro", "The personal experience", page.micro, ""],
      ["Macro", "The social structure", page.macro, ""],
      ["Connection", "The sociological imagination", page.connection, "lv-link"],
    ];
    const analysis = el("section", { class: "analysis", "aria-labelledby": "anaHead" },
      el("h2", { class: "sec-head", id: "anaHead", text: "Through the sociological imagination" }),
      el("ol", { class: "levels stacked" }, levels.map(([tag, head, body, cls]) =>
        el("li", {}, el("span", { class: `lv-tag ${cls}`, text: tag }), el("strong", { text: head }), el("span", { text: body })))),
      page.reflection_quote ? el("figure", { class: "insight" },
        el("figcaption", { text: "The student saw it this way too" }),
        el("blockquote", { text: page.reflection_quote })) : null);

    const talk = state.talks[page.id];
    const actions = [
      ["similar", "Read a similar story", "Same structure, a similar experience", () => moreStories("similar")],
      ["different", "Read a different story", "The same idea through a different structure", () => moreStories("different")],
      ["share", "Share your own experience", "See which stories connect to it", openShare],
      ["ask", talk && talk.history.length ? "Return to the conversation" : "Ask a question", "Talk it through with HawkAI", () => openTalk()],
    ];
    const next = el("section", { class: "next", "aria-labelledby": "nextHead" },
      el("h2", { class: "sec-head", id: "nextHead", text: "What would you like to do next?" }),
      el("div", { class: "actions" }, actions.map(([key, head, sub, fn]) =>
        el("button", { type: "button", class: `action action-${key}`, onclick: fn },
          icon(ICONS[key]), el("span", {}, el("strong", { text: head }), el("span", { text: sub }))))),
      page.questions && page.questions.length ? el("div", { class: "suggest" }, suggestionList(page.questions, askStory)) : null);

    $("studyMain").replaceChildren(experience, analysis, next);
    if (isBusy()) setBusy(true);
  }

  async function openOther(id) {
    const list = state.results.stories;
    let at = list.findIndex((s) => s.id === id);
    if (at === -1) {
      const page = state.pages[id] || await postJSON("/api/story", { story_id: id, via: "other" }).catch(() => null);
      if (!page) return;
      state.pages[id] = page;
      list.splice(state.current + 1, 0, { id, title: page.title, preview: page.preview, structures: page.structures, content_note: page.content_note });
      state.seen.add(id);
      at = state.current + 1;
    }
    openStory(at, true, "other");
  }

  function moreStories(kind) {
    const card = state.results?.stories[state.current];
    if (!card) return;
    loadList("/api/more", { story_id: card.id, kind }, kind === "similar" ? "Finding similar stories" : "Finding stories with a different structure", { fromStory: true });
  }

  // ---- sharing an experience -------------------------------------------------------------
  function openShare() {
    stop();
    show("share");
    $("shareInput").focus({ preventScroll: true });
  }

  $("shareForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = $("shareInput").value.trim();
    if (text.split(/\s+/).length < 5) {
      $("shareInput").focus();
      $("shareInput").setAttribute("aria-invalid", "true");
      return;
    }
    $("shareInput").removeAttribute("aria-invalid");
    loadList("/api/connect", { story: text }, "Looking for stories that connect to yours", { wrote: text, loadingTitle: "Finding connections" });
    $("shareInput").value = "";
  });

  // ---- conversation about a story --------------------------------------------------------
  function suggestionList(list, onPick) {
    return el("div", {}, el("p", { text: "Questions you could ask" }),
      el("ul", {}, list.map((q) => el("li", {}, el("button", { type: "button", text: q, onclick: () => onPick(q) })))));
  }

  function scroller() {
    return {
      atEnd: () => window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 160,
      toEnd: () => window.scrollTo({ top: document.documentElement.scrollHeight }),
    };
  }

  function liveRenderer(md) {
    const sc = scroller();
    let text = "", frame = 0;
    md.classList.add("caret");
    const paint = (t) => {
      const stick = sc.atEnd();
      md.innerHTML = renderMarkdown(t);
      if (stick) sc.toEnd();
    };
    return {
      push(piece) {
        text += piece;
        if (frame) return;
        frame = requestAnimationFrame(() => { frame = 0; paint(text); });
      },
      finish(finalText) {
        cancelAnimationFrame(frame);
        frame = 0;
        md.classList.remove("caret");
        paint(finalText);
      },
      get text() { return text; },
    };
  }

  const legendFor = (md) => (/src-/.test(md.innerHTML) ? el("p", { class: "legend", text: "Labels show whether each point comes from the student's story or from general sociology." }) : null);

  function currentPage() {
    const card = state.results?.stories[state.current];
    return card && state.pages[card.id];
  }

  function talkFor(id) {
    return (state.talks[id] ||= { history: [], suggestions: [] });
  }

  function openTalk(push = true) {
    const page = currentPage();
    if (!page) return;
    const talk = talkFor(page.id);
    $("talkLabel").textContent = "Conversation about";
    $("talkTitle").textContent = page.title;
    const thread = $("talkThread");
    thread.replaceChildren();
    for (let i = 0; i + 1 < talk.history.length; i += 2) {
      const md = el("div", { class: "md", html: renderMarkdown(talk.history[i + 1].text) });
      thread.append(el("div", { class: "msg-user", text: talk.history[i].text }), el("article", {}, md, legendFor(md)));
    }
    const sugg = talk.suggestions.length ? talk.suggestions : (talk.history.length ? [] : page.questions || []);
    if (sugg.length) (thread.lastElementChild || thread).append(el("div", { class: "suggest" }, suggestionList(sugg, askStory)));
    thread.append(el("p", { class: "talk-back" }, el("button", { type: "button", class: "link-btn", onclick: () => openStory(state.current) }, icon("M19 12H5M11 6l-6 6 6 6"), "Back to the story and more options")));
    show("talk", push);
    const last = thread.querySelector("article:last-of-type");
    if (last) last.scrollIntoView({ block: "end" });
    $("input").focus({ preventScroll: true });
  }

  async function askStory(message) {
    message = message.trim();
    const page = currentPage();
    if (!message || !page || isBusy()) return;
    if (state.view !== "talk") openTalk();
    const talk = talkFor(page.id);
    const thread = $("talkThread");
    thread.querySelectorAll(".suggest").forEach((x) => x.remove());
    const back = thread.querySelector(".talk-back");
    const user = el("div", { class: "msg-user", text: message });
    const md = el("div", { class: "md" });
    const wait = status("Writing an answer");
    const box = el("article", {}, wait, md);
    thread.insertBefore(user, back);
    thread.insertBefore(box, back);
    user.scrollIntoView({ block: "start", behavior: "smooth" });

    const ctrl = begin();
    const live = liveRenderer(md);
    try {
      const done = await stream("/api/chat", { message, history: talk.history, story_id: page.id }, {
        signal: ctrl.signal,
        onDelta: (t) => { wait.remove(); live.push(t); },
      });
      wait.remove();
      live.finish(done.text);
      talk.history.push({ role: "user", text: message }, { role: "model", text: done.text });
      talk.suggestions = done.suggestions || [];
      box.append(...[legendFor(md), talk.suggestions.length ? el("div", { class: "suggest" }, suggestionList(talk.suggestions, askStory)) : null].filter(Boolean));
    } catch (err) {
      wait.remove();
      md.classList.remove("caret");
      if (err.name === "AbortError") {
        live.finish(live.text);
        if (visible(live.text).trim()) talk.history.push({ role: "user", text: message }, { role: "model", text: visible(live.text) });
      } else {
        box.append(errorBlock(err.message, () => { box.remove(); user.remove(); askStory(message); }));
      }
    } finally {
      end(ctrl);
      $("input").focus({ preventScroll: true });
    }
  }

  // ---- full narrative reader ---------------------------------------------------------------
  const reader = $("reader");

  function paragraphs(text) {
    const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
    const lens = lines.map((l) => l.length).sort((x, y) => x - y);
    const median = lens[Math.floor(lens.length / 2)] || 0;
    if (median > 150) return lines;
    const out = [];
    let cur = "";
    for (const line of lines) {
      cur = !cur ? line : /[A-Za-z]-$/.test(cur) ? cur + line : `${cur} ${line}`;
      if (/[.!?]["”’)]?$/.test(line) && line.length < median * 0.8) { out.push(cur); cur = ""; }
    }
    if (cur) out.push(cur);
    return out;
  }

  async function openReader(page) {
    $("readerTitle").textContent = page.title;
    const body = $("readerBody");
    const note = $("readerNote");
    note.hidden = true;
    body.replaceChildren(status("Opening the narrative"));
    reader.showModal();
    try {
      const res = await fetch(`/api/narrative/${encodeURIComponent(page.narrative_id)}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "This narrative could not be opened.");
      note.textContent = noteText(data.content_note);
      note.hidden = !note.textContent;
      const start = normalise(page.text.split(/\s+/).slice(0, 12).join(" ")).replace(/\s+/g, " ");
      let first = null;
      body.replaceChildren(...paragraphs(data.text).map((p) => {
        const hit = !first && normalise(p).replace(/\s+/g, " ").includes(start);
        const node = el("p", { class: hit ? "here" : null, text: p });
        if (hit) first = node;
        return node;
      }));
      body.scrollTop = 0;
      if (first) requestAnimationFrame(() => first.scrollIntoView({ block: "center" }));
    } catch (err) {
      body.replaceChildren(errorBlock(err.message));
    }
  }

  // ---- wiring ------------------------------------------------------------------------------
  function autosize(t) {
    t.style.height = "";
    if (t.value && t.scrollHeight) t.style.height = Math.min(t.scrollHeight, 160) + "px";
  }

  $("homeSearch").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = $("homeInput").value.trim();
    if (!q) return $("homeInput").focus();
    start(q);
  });
  $("topSearch").addEventListener("submit", (e) => { e.preventDefault(); start($("topInput").value); });
  document.querySelectorAll(".chip[data-message]").forEach((b) => b.addEventListener("click", () => start(b.dataset.message)));
  $("chipShare").addEventListener("click", openShare);
  $("homeLink").addEventListener("click", (e) => { e.preventDefault(); goHome(); });
  $("barBack").addEventListener("click", goBack);
  $("nextBtn").addEventListener("click", () => openStory(state.current + 1));
  $("prevBtn").addEventListener("click", () => openStory(state.current - 1));
  $("readerClose").addEventListener("click", () => reader.close());
  reader.addEventListener("click", (e) => { if (e.target === reader) reader.close(); });

  const composer = $("composer"), input = $("input");
  composer.addEventListener("submit", (e) => {
    e.preventDefault();
    if (isBusy()) return stop();
    if (state.view === "talk") askStory(input.value);
    input.value = "";
    autosize(input);
    updateButtons();
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); composer.requestSubmit(); }
  });
  input.addEventListener("input", () => { autosize(input); updateButtons(); });

  history.replaceState({ view: "home" }, "");
  show("home", false);
  updateButtons();
  $("homeInput").focus();
})();
