/* QuickBasket customer chat: connects logic.js to the screen and to our backend.
 *
 * Rules kept here (specs/phase2/07-customer-web-chat): every text goes in with textContent,
 * never as page code (W8); the login and the conversation are only in this tab (W7);
 * the page talks only to our own backend (W8).
 */
(function () {
  "use strict";

  var QB = window.QB;
  var SAVE_KEY = "qb-customer-chat";
  var URDU = /[\u0600-\u06FF]/;
  var ASKS = [
    "Where is my order?",
    "How much is the delivery fee?",
    "An item arrived damaged",
    "Delivery kab hogi?",
  ];

  // What this tab knows. login is null when nobody is logged in.
  var login = null; // {token, customerId, name}
  var chatId = "";
  var entries = []; // {who: "me" | "shop", text, sources, tickets}
  var busy = false;
  var visit = 0; // goes up at every login and log out, so late answers are thrown away
  var waitTimer = null;

  function $(id) {
    return document.getElementById(id);
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text) write(node, text);
    return node;
  }

  /** Put a text in a part of the page, with the right direction and letters for Urdu. */
  function write(node, text) {
    node.textContent = text; // W8-c
    node.dir = "auto";
    if (URDU.test(text)) node.lang = "ur";
  }

  // The backend -----------------------------------------------------------------

  function call(path, body, method) {
    var headers = { Accept: "application/json" };
    if (body) headers["Content-Type"] = "application/json";
    if (login) headers.Authorization = "Bearer " + login.token;
    return fetch(path, {
      method: method || (body ? "POST" : "GET"),
      headers: headers,
      body: body ? JSON.stringify(body) : undefined,
      cache: "no-store",
    })
      .then(function (response) {
        return response
          .json()
          .catch(function () {
            return null;
          })
          .then(function (data) {
            // An answer that is not JSON is an error, also with status 200.
            return { status: response.ok && !data ? 500 : response.status, data: data };
          });
      })
      .catch(function () {
        return { status: 0, data: null };
      });
  }

  function problem(where, answer) {
    return QB.errorText(where, answer.status, answer.data && answer.data.detail);
  }

  // This tab's storage ------------------------------------------------------------

  function save() {
    try {
      window.sessionStorage.setItem(
        SAVE_KEY,
        JSON.stringify({
          token: login.token,
          customerId: login.customerId,
          name: login.name,
          chatId: chatId,
          entries: entries,
        })
      );
    } catch (error) {
      return; // storage is full or off: the chat still works until a reload
    }
  }

  function load() {
    try {
      return QB.readSaved(window.sessionStorage.getItem(SAVE_KEY));
    } catch (error) {
      return null;
    }
  }

  function forget() {
    try {
      window.sessionStorage.removeItem(SAVE_KEY);
    } catch (error) {
      return;
    }
  }

  // Conversation ------------------------------------------------------------------

  function scrollDown() {
    $("messages").scrollTop = $("messages").scrollHeight;
  }

  function welcome() {
    var box = el("div", "welcome");
    box.appendChild(document.querySelector(".shutter .goods").cloneNode(true)); // our own drawing
    var greeting = el("h2");
    greeting.appendChild(el("span", "", "Assalam-o-alaikum,"));
    greeting.appendChild(document.createTextNode(" " + login.name.split(" ")[0]));
    box.appendChild(greeting);
    box.appendChild(
      el("p", "", "I can look up your orders, answer questions about delivery and refunds, and bring in our team.")
    );
    var asks = el("div", "asks");
    ASKS.forEach(function (text) {
      var button = el("button", "ask", text);
      button.type = "button";
      button.addEventListener("click", function () {
        send(text);
      });
      asks.appendChild(button);
    });
    box.appendChild(asks);
    return box;
  }

  function sourceRow(label, sources, className) {
    var row = el("p", "sources " + className);
    row.appendChild(el("span", "sources__label", label));
    sources.forEach(function (source) {
      row.appendChild(el("span", "tag", source));
    });
    return row;
  }

  function slip(ticket, lines) {
    var shadow = el("div", "slip-shadow");
    var paper = el("div", "slip slip--" + ticket.status);
    paper.appendChild(el("span", "slip__number", ticket.ticket_id));
    paper.appendChild(el("span", "slip__stamp", QB.statusText(ticket.status)));
    lines.forEach(function (line) {
      paper.appendChild(line);
    });
    shadow.appendChild(paper);
    return shadow;
  }

  function show(entry, isNew) {
    var mine = entry.who === "me";
    var said = el("div", "said" + (mine ? " said--me" : "") + (isNew ? " is-new" : ""));
    said.appendChild(el("span", "sr-only", mine ? "You:" : "QuickBasket:"));
    var bubble = el("div", "bubble");
    if (mine) {
      write(bubble, entry.text);
    } else {
      write(bubble, entry.text); // sets the direction and the language
      bubble.textContent = "";
      QB.replyParts(entry.text).forEach(function (part) {
        var tag = { plain: "span", bold: "strong", italic: "em" }[part.style];
        var piece = document.createElement(tag);
        piece.textContent = part.text;
        bubble.appendChild(piece);
      });
    }
    said.appendChild(bubble);
    if (!mine) {
      var groups = QB.sourceGroups(entry.text, entry.sources || []); // W3
      if (groups.named.length) said.appendChild(sourceRow("Source", groups.named, ""));
      if (groups.checked.length) {
        said.appendChild(sourceRow("Help pages checked", groups.checked, "sources--checked"));
      }
      (entry.tickets || []).forEach(function (ticket) {
        said.appendChild(
          slip(ticket, [el("span", "slip__text", "Our team replies within 24 hours.")]) // W4
        );
      });
    }
    $("messages").appendChild(said);
  }

  function showProblem(text) {
    var note = el("p", "said said--problem is-new", text);
    $("messages").appendChild(note);
    scrollDown();
  }

  function drawChat() {
    $("messages").textContent = "";
    if (!entries.length) $("messages").appendChild(welcome());
    entries.forEach(function (entry) {
      show(entry, false);
    });
    scrollDown();
  }

  // Sending -----------------------------------------------------------------------

  function updateBox() {
    var box = $("message-input");
    var count = QB.countState(box.value.length);
    $("send-button").disabled = !QB.canSend(box.value, busy);
    $("char-count").textContent = box.value.length > 700 ? count.text : "";
    $("char-count").className = "count" + (count.warn ? " count--warn" : "");
    box.style.height = "auto";
    box.style.height = box.scrollHeight + "px";
  }

  function setBusy(now) {
    var started = Date.now();
    busy = now;
    $("person-button").disabled = now;
    $("new-chat").disabled = now;
    document.querySelectorAll(".ask").forEach(function (button) {
      button.disabled = now;
    });
    window.clearInterval(waitTimer);
    $("typing").hidden = !now;
    $("typing-text").textContent = now ? QB.waitingText(0) : "";
    if (now) {
      waitTimer = window.setInterval(function () {
        var text = QB.waitingText((Date.now() - started) / 1000);
        // Only a changed text is written, so a screen reader says it once.
        if ($("typing-text").textContent !== text) $("typing-text").textContent = text;
      }, 1000);
    }
    updateBox();
  }

  function send(text) {
    if (!QB.canSend(text, busy)) return;
    var thisVisit = visit;
    if (!entries.length) $("messages").textContent = ""; // the welcome goes
    entries.push({ who: "me", text: text });
    save();
    show(entries[entries.length - 1], true);
    setBusy(true);
    scrollDown();
    call("/api/chat", { chat_id: chatId, message: text }).then(function (answer) {
      if (thisVisit !== visit) return; // logged out in the meantime
      setBusy(false);
      if (answer.status === 200) {
        var split = QB.splitTickets(answer.data.reply, answer.data.ticket);
        entries.push({
          who: "shop",
          text: split.text,
          sources: answer.data.sources,
          tickets: split.tickets,
        });
        save();
        show(entries[entries.length - 1], true);
        scrollDown();
        if (split.tickets.length && !$("tickets").hidden) loadTickets();
        return;
      }
      if (answer.status === 401) {
        closeShop(problem("chat", answer)); // W7-b
        return;
      }
      entries.pop(); // it was not answered: back into the box (W2-d)
      save();
      drawChat();
      showProblem(problem("chat", answer));
      if (!$("message-input").value && text !== QB.PERSON_MESSAGE) $("message-input").value = text;
      updateBox();
    });
  }

  function newChat() {
    chatId = QB.newChatId(window.crypto.getRandomValues(new Uint8Array(16)));
    entries = [];
    save();
    drawChat();
    showTickets(false);
    $("message-input").focus();
  }

  // My tickets --------------------------------------------------------------------

  function drawTickets(tickets) {
    $("ticket-list").textContent = "";
    $("tickets-note").textContent = tickets.length ? "" : "You have no tickets yet."; // W5-b
    QB.sortTickets(tickets).forEach(function (ticket) {
      var view = QB.ticketView(ticket);
      var lines = [el("span", "slip__text", view.summary)];
      if (view.order) lines.push(el("span", "slip__text", "Order " + view.order));
      if (view.reply) {
        var reply = el("div", "slip__reply" + (view.answered ? "" : " slip__reply--none"));
        if (view.answered) reply.appendChild(el("strong", "", "Our team wrote"));
        reply.appendChild(el("div", "", view.reply));
        lines.push(reply);
      }
      var item = el("li");
      item.appendChild(slip(ticket, lines));
      $("ticket-list").appendChild(item);
    });
  }

  function loadTickets() {
    var thisVisit = visit;
    $("tickets-note").textContent = "Looking for your tickets…";
    $("refresh-tickets").disabled = true;
    call("/api/tickets").then(function (answer) {
      if (thisVisit !== visit) return;
      $("refresh-tickets").disabled = false;
      if (answer.status === 200) drawTickets(answer.data.tickets);
      else if (answer.status === 401) closeShop(problem("tickets", answer));
      else $("tickets-note").textContent = problem("tickets", answer);
    });
  }

  function showTickets(open) {
    $("tickets").hidden = !open;
    $("shop").classList.toggle("is-tickets", open);
    $("tickets-button").setAttribute("aria-expanded", String(open));
    if (open) {
      loadTickets();
      $("tickets-title").focus();
    } else {
      scrollDown();
    }
  }

  // Login and log out ---------------------------------------------------------------

  /** Show the shop. With `roll`, the shutter goes up first. */
  function openShop(roll) {
    var shutter = $("shutter");
    visit += 1;
    $("customer-name").textContent = login.name;
    $("shop").hidden = false;
    $("shop").inert = false;
    setBusy(false);
    drawChat();
    if (!roll || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      shutter.hidden = true;
    } else {
      shutter.classList.add("is-open");
      window.setTimeout(function () {
        if (login) shutter.hidden = true;
      }, 1000);
    }
    $("message-input").focus();
  }

  /** Forget the customer and close the shutter (W7-a). */
  function closeShop(message) {
    visit += 1;
    login = null;
    chatId = "";
    entries = [];
    forget();
    setBusy(false);
    showTickets(false);
    $("messages").textContent = "";
    $("ticket-list").textContent = "";
    $("tickets-note").textContent = "";
    $("customer-name").textContent = "";
    $("message-input").value = "";
    $("customer-id").value = "";
    $("last4").value = "";
    $("login-error").textContent = message || "";
    $("shop").inert = true;
    var shutter = $("shutter");
    shutter.hidden = false;
    void shutter.offsetHeight; // so that the shutter is seen coming down
    shutter.classList.remove("is-open");
    $("customer-id").focus();
  }

  function refuse(text, box) {
    $("login-error").textContent = text;
    $("login-form").classList.remove("is-wrong");
    void $("login-form").offsetHeight; // starts the swing again
    $("login-form").classList.add("is-wrong");
    $(box).focus();
  }

  function logIn(event) {
    event.preventDefault();
    var customerId = $("customer-id").value;
    var last4 = $("last4").value.trim();
    var wrong = QB.loginProblem(customerId, last4);
    if (wrong) {
      refuse(wrong, customerId.trim() ? "last4" : "customer-id");
      return;
    }
    $("login-button").disabled = true;
    $("login-error").textContent = "";
    call("/api/login", { customer_id: customerId, last4: last4 }).then(function (answer) {
      $("login-button").disabled = false;
      if (answer.status !== 200) {
        $("last4").value = "";
        refuse(problem("login", answer), "last4");
        return;
      }
      login = {
        token: answer.data.token,
        customerId: answer.data.customer_id,
        name: answer.data.name,
      };
      $("last4").value = "";
      newChat();
      openShop(true);
    });
  }

  function start() {
    $("login-form").addEventListener("submit", logIn);
    $("logout").addEventListener("click", function () {
      call("/api/logout", null, "POST"); // the token stops working in the backend
      closeShop("");
    });
    $("chat-form").addEventListener("submit", function (event) {
      event.preventDefault();
      var text = $("message-input").value;
      if (!QB.canSend(text, busy)) return;
      $("message-input").value = "";
      send(text);
    });
    $("message-input").addEventListener("input", updateBox);
    $("message-input").addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        $("chat-form").requestSubmit();
      }
    });
    $("person-button").addEventListener("click", function () {
      send(QB.PERSON_MESSAGE); // W6
    });
    $("new-chat").addEventListener("click", newChat);
    $("tickets-button").addEventListener("click", function () {
      showTickets($("tickets").hidden);
    });
    $("close-tickets").addEventListener("click", function () {
      showTickets(false);
      $("tickets-button").focus();
    });
    $("refresh-tickets").addEventListener("click", loadTickets);

    var saved = load(); // W7-d
    if (!saved) {
      $("shutter").hidden = false;
      $("customer-id").focus();
      return;
    }
    login = { token: saved.token, customerId: saved.customerId, name: saved.name };
    chatId = saved.chatId;
    entries = saved.entries;
    openShop(false);
    if (entries.length && entries[entries.length - 1].who === "me") {
      showProblem("The page was reloaded before the answer came. Please ask again.");
    }
  }

  start();
})();
