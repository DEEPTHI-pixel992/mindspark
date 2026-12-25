/* MindSpark — front-end interactions */
(function () {
  "use strict";

  /* ---------------- flash auto-dismiss ---------------- */
  document.querySelectorAll(".flash").forEach(function (el) {
    setTimeout(function () {
      el.style.transition = "opacity .4s";
      el.style.opacity = "0";
      setTimeout(function () { el.remove(); }, 400);
    }, 4200);
  });

  /* ---------------- markdown-lite (bold, code, lists) ---------------- */
  function esc(s) {
    return String(s || "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function markdownLite(text) {
    let t = esc(text);
    t = t.replace(/`([^`]+)`/g, "<code>$1</code>");
    t = t.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    t = t.replace(/(^|\s)\*([^*\n]+)\*(?=\s|$)/g, "$1<em>$2</em>");
    const lines = t.split("\n");
    let html = "";
    let inList = false;
    lines.forEach(function (line) {
      const m = line.match(/^\s*[-*]\s+(.*)$/);
      if (m) {
        if (!inList) { html += "<ul>"; inList = true; }
        html += "<li>" + m[1] + "</li>";
      } else {
        if (inList) { html += "</ul>"; inList = false; }
        html += line + "<br>";
      }
    });
    if (inList) html += "</ul>";
    return html;
  }

  /* ---------------- chat ---------------- */
  const composer = document.getElementById("composer");
  if (composer) {
    const chatId = composer.getAttribute("data-chat");
    const messages = document.getElementById("messages");
    const scroll = document.getElementById("chatScroll");
    const textInput = document.getElementById("textInput");
    const linkInput = document.getElementById("linkInput");
    const imageInput = document.getElementById("imageInput");
    const attachPreview = document.getElementById("attachPreview");
    const attachName = document.getElementById("attachName");
    const attachRemove = document.getElementById("attachRemove");
    const sendBtn = document.getElementById("sendBtn");

    function scrollDown() { scroll.scrollTop = scroll.scrollHeight; }
    scrollDown();

    // sample suggestion chips
    document.querySelectorAll(".sample-chip").forEach(function (chip) {
      chip.addEventListener("click", function () {
        textInput.value = chip.getAttribute("data-fill") || "";
        textInput.focus();
      });
    });

    // textarea autosize + Enter to send
    textInput.addEventListener("input", function () {
      textInput.style.height = "auto";
      textInput.style.height = Math.min(textInput.scrollHeight, 140) + "px";
    });
    textInput.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        composer.requestSubmit();
      }
    });

    // image attach preview
    imageInput.addEventListener("change", function () {
      if (imageInput.files.length) {
        attachName.textContent = "📎 " + imageInput.files[0].name;
        attachPreview.hidden = false;
      }
    });
    attachRemove.addEventListener("click", function () {
      imageInput.value = "";
      attachPreview.hidden = true;
    });

    function addMessage(role, html, imageUrl, linkUrl) {
      const wrap = document.createElement("div");
      wrap.className = "msg msg-" + role;
      const avatar = document.createElement("div");
      avatar.className = "msg-avatar";
      avatar.textContent = role === "user" ? "🧑" : "🎓";
      const bubble = document.createElement("div");
      bubble.className = "msg-bubble";
      let inner = "";
      if (imageUrl) inner += '<img class="msg-img" src="' + imageUrl + '" alt="attachment">';
      if (linkUrl) inner += '<a class="msg-link" target="_blank" href="' + linkUrl + '">' + esc(linkUrl) + "</a>";
      if (html) inner += '<div class="msg-text">' + html + "</div>";
      bubble.innerHTML = inner;
      wrap.appendChild(avatar);
      wrap.appendChild(bubble);
      messages.appendChild(wrap);
      scrollDown();
      return wrap;
    }

    function showTyping() {
      const wrap = document.createElement("div");
      wrap.className = "msg msg-assistant";
      wrap.id = "typingMsg";
      wrap.innerHTML =
        '<div class="msg-avatar">🎓</div>' +
        '<div class="msg-bubble"><span class="typing"><span></span><span></span><span></span></span></div>';
      messages.appendChild(wrap);
      scrollDown();
    }
    function hideTyping() {
      const el = document.getElementById("typingMsg");
      if (el) el.remove();
    }

    composer.addEventListener("submit", function (e) {
      e.preventDefault();
      const text = textInput.value.trim();
      const link = linkInput.value.trim();
      const hasImage = imageInput.files.length > 0;
      if (!text && !link && !hasImage) return;

      const empty = document.getElementById("chatEmpty");
      if (empty) empty.remove();

      // optimistic user bubble
      let imageUrl = null;
      if (hasImage) imageUrl = URL.createObjectURL(imageInput.files[0]);
      addMessage("user", text ? markdownLite(text) : "", imageUrl, link || null);

      const form = new FormData();
      form.append("text", text);
      form.append("link", link);
      if (hasImage) form.append("image", imageInput.files[0]);

      // reset UI
      textInput.value = "";
      textInput.style.height = "auto";
      linkInput.value = "";
      imageInput.value = "";
      attachPreview.hidden = true;
      sendBtn.disabled = true;
      showTyping();

      fetch("/chat/" + chatId + "/message", { method: "POST", body: form })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          hideTyping();
          if (data.ok) {
            addMessage("assistant", markdownLite(data.reply), null, null);
            const titleEl = document.getElementById("chatTitle");
            if (titleEl && data.title) titleEl.textContent = data.title;
          } else {
            addMessage("assistant", '<span style="color:var(--danger)">' +
              esc(data.error || "Something went wrong.") + "</span>", null, null);
          }
        })
        .catch(function () {
          hideTyping();
          addMessage("assistant", '<span style="color:var(--danger)">Network error. Please try again.</span>', null, null);
        })
        .finally(function () { sendBtn.disabled = false; textInput.focus(); });
    });

    // focus the composer as soon as the chat opens
    textInput.focus();
  }

  /* ---------------- active nav link ---------------- */
  (function highlightNav() {
    var path = window.location.pathname;
    var rules = [
      ["/dashboard", "/dashboard"],
      ["/chat", "/chat/new"],
      ["/quiz", "/quiz"],
      ["/history", "/history"],
    ];
    document.querySelectorAll(".nav-links a").forEach(function (a) {
      var href = a.getAttribute("href") || "";
      rules.forEach(function (pair) {
        if (href.endsWith(pair[1]) && path.indexOf(pair[0]) === 0) {
          a.classList.add("is-active");
        }
      });
    });
  })();

  /* ---------------- export button feedback ---------------- */
  document.querySelectorAll('a[href*="/export/"]').forEach(function (a) {
    a.addEventListener("click", function () {
      if (a.dataset.busy) return;
      a.dataset.busy = "1";
      var label = a.textContent;
      a.classList.add("is-loading");
      a.textContent = "Preparing…";
      setTimeout(function () {
        a.classList.remove("is-loading");
        a.textContent = label;
        delete a.dataset.busy;
      }, 1500);
    });
  });

  /* ---------------- light / dark theme toggle ---------------- */
  (function themeToggle() {
    var root = document.documentElement;
    var btn = document.getElementById("themeToggle");
    if (!btn) return;

    function sync() {
      btn.textContent = root.getAttribute("data-theme") === "light" ? "☀️" : "🌙";
    }
    sync();

    btn.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("mindspark-theme", next); } catch (e) {}
      sync();
    });
  })();
})();
