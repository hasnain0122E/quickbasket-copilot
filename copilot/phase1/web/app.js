/* QuickBasket staff page: connects logic.js to the screen and to the service.
 *
 * Rules kept here (specs/phase1/06-frontend): all text goes in with textContent and never as
 * page code (F9); the staff token stays in memory and in this tab's session storage and is
 * sent only in a header (F18); every failure becomes a short sentence (F25).
 */
(function () {
  "use strict";

  var QB = window.QB;
  var STAFF_TIMER_MS = 10000; // F23
  var HEALTH_TIMER_MS = 30000; // F26
  var CONFIRM_RESET_MS = 6000; // F15: a confirm that is not pressed again is forgotten
  var TAB_NAMES = ["approvals", "tickets", "refunds", "logs"];

  var state = {
    threadId: null, // F7
    waiting: [], // F12: refunds waiting in the open chat
    busy: false,
    token: "", // F18
    tab: "approvals",
    lists: { pending: [], tickets: [], refunds: [], summary: null },
    approveSteps: {}, // F15
  };
  var signatures = {};
  var refreshing = false;
  var refreshAgain = false;
  var toastTimer = null;

  function $(id) {
    return document.getElementById(id);
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text; // F9
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  // The service ------------------------------------------------------------------

  function api(path, options) {
    options = options || {};
    var headers = { Accept: "application/json" };
    if (options.body) headers["Content-Type"] = "application/json";
    if (options.staff) Object.assign(headers, QB.staffHeaders(state.token)); // F18
    return fetch(path, {
      method: options.method || "GET",
      headers: headers,
      body: options.body ? JSON.stringify(options.body) : undefined,
      cache: "no-store",
    })
      .then(function (response) {
        return response
          .json()
          .catch(function () {
            return null;
          })
          .then(function (data) {
            return { status: response.status, data: data };
          });
      })
      .catch(function () {
        return { status: 0, data: null }; // F25: no connection
      });
  }

  function detailOf(res) {
    return res.data && res.data.detail !== undefined ? res.data.detail : null;
  }

  // Small notices ----------------------------------------------------------------

  function showToast(text) {
    var toast = $("toast");
    toast.textContent = text;
    toast.hidden = false;
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(function () {
      toast.hidden = true;
    }, 5000);
  }

  function scrollChat() {
    var box = $("messages");
    box.scrollTop = box.scrollHeight;
  }

  // Chat -------------------------------------------------------------------------

  function toolsRow(tools) {
    var row = el("div", "tools");
    row.appendChild(el("span", "tools__label", "Tools used"));
    tools.forEach(function (name) {
      row.appendChild(el("span", "chip", name)); // F8
    });
    return row;
  }

  function addMessage(role, text, tools) {
    $("empty-chat").hidden = true;
    var wrap = el("div", "msg msg--" + role);
    wrap.appendChild(el("span", "msg__who", role === "user" ? "Customer" : "Copilot"));
    wrap.appendChild(el("div", "bubble", text)); // F9: plain text, line breaks kept by CSS
    if (tools && tools.length) wrap.appendChild(toolsRow(tools));
    $("messages").appendChild(wrap);
    scrollChat();
  }

  function addNote(text, isError, tools) {
    $("empty-chat").hidden = true;
    var wrap = el("div", "msg msg--note");
    wrap.appendChild(el("p", "note" + (isError ? " note--error" : ""), text));
    if (tools && tools.length) wrap.appendChild(toolsRow(tools));
    $("messages").appendChild(wrap);
    scrollChat();
  }

  function updateComposer() {
    var input = $("message-input");
    var text = input.value;
    var waiting = state.waiting.length > 0;
    input.disabled = waiting; // F13
    $("send-button").disabled = !QB.canSend(text, state.busy, state.waiting);
    $("new-chat").disabled = state.busy;
    $("typing").hidden = !state.busy; // F5
    $("send-hint").textContent = QB.sendBlockedReason(text, state.busy, state.waiting);
    var count = QB.countState(text.length); // F6
    var counter = $("char-count");
    counter.textContent = count.text;
    counter.classList.toggle("count--warn", count.warn);
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 160) + "px";
  }

  function syncChatCards() {
    var old = $("messages").querySelectorAll(".msg--card");
    Array.prototype.forEach.call(old, function (node) {
      node.remove();
    });
    state.waiting.forEach(function (item) {
      var wrap = el("div", "msg msg--note msg--card");
      wrap.appendChild(renderCard(item, "chat"));
      $("messages").appendChild(wrap);
    });
    scrollChat();
  }

  function applyTurn(turn) {
    var next = QB.reduceTurn({ threadId: state.threadId, waiting: state.waiting }, turn); // F7, F16
    state.threadId = next.threadId;
    state.waiting = next.waiting;
    $("chat-id").textContent = state.threadId || "not started";
    if (next.reply !== null) {
      addMessage("bot", next.reply, next.toolLabels);
    } else {
      addNote("The copilot asked staff to approve a refund.", false, next.toolLabels);
    }
    syncChatCards();
    updateComposer();
  }

  function sendMessage() {
    var input = $("message-input");
    var text = input.value;
    if (!QB.canSend(text, state.busy, state.waiting)) return Promise.resolve();
    addMessage("user", text, []);
    input.value = "";
    state.busy = true;
    updateComposer();
    return api("/chat", { method: "POST", body: QB.buildChatBody(text, state.threadId) }).then(
      function (res) {
        state.busy = false;
        if (res.status === 200) {
          applyTurn(res.data);
        } else if (res.status === 409) {
          var detail = detailOf(res);
          state.waiting = QB.conflictPending(detail); // F13
          addNote("That message was not sent. " + QB.conflictNotice(detail), true);
          syncChatCards();
        } else {
          addNote(QB.errorMessage(res.status), true);
          if (res.status === 0) checkHealth();
        }
        updateComposer();
        if (!input.disabled) input.focus();
        refreshStaff();
      }
    );
  }

  function newChat() {
    if (state.busy) return;
    state.threadId = null; // F7: the next message starts a chat with no memory
    state.waiting = [];
    var box = $("messages");
    Array.prototype.slice.call(box.children).forEach(function (child) {
      if (child.id !== "empty-chat") child.remove();
    });
    $("empty-chat").hidden = false;
    $("chat-id").textContent = "not started";
    updateComposer();
    $("message-input").focus();
  }

  // Waiting-refund cards ---------------------------------------------------------

  function cardKey(item) {
    return [item.thread_id, item.order_id, item.sku].join("|");
  }

  function approveText(item, step) {
    return step === "sending" ? "Approving..." : QB.approveLabel(item, step);
  }

  function syncApproveButtons(key) {
    Array.prototype.forEach.call(document.querySelectorAll(".card"), function (card) {
      if (card.dataset.key !== key) return;
      var button = card.querySelector(".js-approve");
      var step = state.approveSteps[key] || "idle";
      var item = JSON.parse(card.dataset.item);
      button.textContent = approveText(item, step);
      button.classList.toggle("btn--confirm", step === "confirm");
      button.classList.toggle("btn--primary", step !== "confirm");
      Array.prototype.forEach.call(card.querySelectorAll("button, input"), function (control) {
        control.disabled = step === "sending" || !QB.canDecide(state.token) || (control.classList.contains("js-reject") && !QB.canReject(card.querySelector("input").value));
      });
    });
  }

  function renderCard(item, where) {
    var key = cardKey(item);
    var card = el("article", "card" + (item.eligible ? "" : " card--ineligible"));
    card.dataset.key = key;
    card.dataset.item = JSON.stringify(item);

    var head = el("div", "card__head");
    head.appendChild(el("span", "card__title", "Refund waiting for staff"));
    head.appendChild(el("span", "card__amount", QB.formatRs(item.amount))); // F12: the store's number
    card.appendChild(head);
    if (where === "staff") {
      var here = QB.belongsToCurrentChat(state.threadId, item.thread_id);
      card.appendChild(
        el("p", "card__chat", "Chat " + QB.shortId(item.thread_id) + (here ? " (open chat)" : ""))
      );
    }

    var list = el("ul", "card__lines");
    QB.cardLines(item).forEach(function (line) {
      var li = el("li", "", line);
      if (line.indexOf("The store will refuse") === 0) li.className = "is-refuse"; // F14
      if (line.indexOf("Nothing is paid") === 0) li.className = "is-safe";
      list.appendChild(li);
    });
    card.appendChild(list);

    var actions = el("div", "card__actions");
    var approve = el("button", "btn btn--primary js-approve", approveText(item, "idle"));
    approve.type = "button";
    actions.appendChild(approve);
    card.appendChild(actions);

    var reject = el("div", "card__reject");
    var reason = el("input");
    reason.type = "text";
    reason.maxLength = 200;
    reason.placeholder = "Reason for rejecting (required)";
    reason.setAttribute("aria-label", "Reason for rejecting the refund of " + item.order_id + " " + item.sku);
    var rejectButton = el("button", "btn btn--danger js-reject", "Reject");
    rejectButton.type = "button";
    var rejectRow = el("div", "card__actions");
    rejectRow.appendChild(rejectButton);
    reject.appendChild(reason);
    reject.appendChild(rejectRow);
    card.appendChild(reject);

    var message = el("p", "card__error");
    message.hidden = true;
    card.appendChild(message);
    if (!QB.canDecide(state.token)) {
      card.appendChild(el("p", "hint", "Enter the staff token to decide this refund.")); // F15
    }

    function fail(text) {
      state.approveSteps[key] = "idle";
      message.textContent = text;
      message.hidden = false;
      syncApproveButtons(key);
    }

    approve.addEventListener("click", function () {
      var step = state.approveSteps[key] || "idle";
      if (step === "sending" || !QB.canDecide(state.token)) return;
      step = QB.nextApproveStep(step); // F15: the second press confirms
      state.approveSteps[key] = step;
      syncApproveButtons(key);
      if (step === "confirm") {
        window.setTimeout(function () {
          if (state.approveSteps[key] === "confirm") {
            state.approveSteps[key] = "idle";
            syncApproveButtons(key);
          }
        }, CONFIRM_RESET_MS);
        return;
      }
      message.hidden = true;
      decide(item, "approve", "", fail);
    });

    reason.addEventListener("input", function () {
      syncApproveButtons(key);
    });
    rejectButton.addEventListener("click", function () {
      if (!QB.canReject(reason.value) || !QB.canDecide(state.token)) return;
      state.approveSteps[key] = "sending";
      syncApproveButtons(key);
      message.hidden = true;
      decide(item, "reject", reason.value, fail);
    });

    window.setTimeout(function () {
      syncApproveButtons(key);
    }, 0);
    return card;
  }

  function decide(item, decision, reason, fail) {
    var key = cardKey(item);
    return api("/approve", {
      method: "POST",
      staff: true,
      body: QB.decisionBody(item.thread_id, decision, reason),
    }).then(function (res) {
      if (res.status === 200) {
        delete state.approveSteps[key];
        decisionDone(item, decision, res.data);
        return;
      }
      if (res.status === 401) {
        forgetToken(QB.errorMessage(401)); // F19
        return;
      }
      var detail = detailOf(res);
      if (res.status === 409 && QB.conflictPending(detail).length > 1) {
        fail(QB.conflictNotice(detail)); // F24
      } else if (res.status === 409) {
        fail("This refund is no longer waiting. The lists were refreshed.");
      } else {
        fail(QB.errorMessage(res.status));
      }
      if (res.status === 0) checkHealth();
      refreshStaff();
    });
  }

  function decisionDone(item, decision, turn) {
    if (QB.belongsToCurrentChat(state.threadId, item.thread_id)) {
      applyTurn(turn); // F16: the reply goes into the chat it belongs to
    } else {
      var said = turn.reply ? " Copilot: " + turn.reply : "";
      showToast(
        (decision === "approve" ? "Approved" : "Rejected") +
          " in chat " + QB.shortId(item.thread_id) + "." + said.slice(0, 160) // F17
      );
    }
    refreshStaff();
  }

  // Staff area -------------------------------------------------------------------

  function setPanel(name, signature, build) {
    if (signatures[name] === signature) return; // keep what staff are typing
    signatures[name] = signature;
    var panel = $("panel-" + name);
    clear(panel);
    build(panel);
  }

  function lockedBox(text) {
    return el("p", "locked", text);
  }

  function table(headers, rows, numericColumns) {
    var wrap = el("div", "table-wrap");
    var grid = el("table", "data");
    var head = el("tr");
    headers.forEach(function (name, index) {
      var cell = el("th", numericColumns.indexOf(index) >= 0 ? "num" : "", name);
      cell.scope = "col";
      head.appendChild(cell);
    });
    grid.appendChild(el("thead")).appendChild(head);
    var body = el("tbody");
    rows.forEach(function (row) {
      var tr = el("tr");
      row.forEach(function (value, index) {
        var cell = el("td", numericColumns.indexOf(index) >= 0 ? "num" : "");
        if (value instanceof Node) cell.appendChild(value);
        else cell.textContent = value;
        tr.appendChild(cell);
      });
      body.appendChild(tr);
    });
    grid.appendChild(body);
    wrap.appendChild(grid);
    return { wrap: wrap, grid: grid };
  }

  function renderLists() {
    var open = QB.canDecide(state.token);
    var lockedText = "Locked. Enter the staff token above to see this list.";

    setPanel("approvals", open ? "o" + JSON.stringify(state.lists.pending) : "locked", function (panel) {
      if (!open) return panel.appendChild(lockedBox(lockedText));
      if (!state.lists.pending.length) {
        return panel.appendChild(lockedBox(QB.emptyText("pending"))); // F22
      }
      state.lists.pending.forEach(function (item) {
        panel.appendChild(renderCard(item, "staff")); // F20
      });
    });

    setPanel("tickets", open ? "o" + JSON.stringify(state.lists.tickets) : "locked", function (panel) {
      if (!open) return panel.appendChild(lockedBox(lockedText));
      if (!state.lists.tickets.length) return panel.appendChild(lockedBox(QB.emptyText("tickets")));
      var rows = state.lists.tickets.map(function (ticket) {
        var priority = el("span", "badge badge--" + ticket.priority, ticket.priority);
        return [ticket.ticket_id, ticket.summary, ticket.category, priority, QB.ticketOrder(ticket)];
      });
      panel.appendChild(table(["Ticket", "Summary", "Category", "Priority", "Order"], rows, []).wrap);
    });

    setPanel("refunds", open ? "o" + JSON.stringify(state.lists.refunds) : "locked", function (panel) {
      if (!open) return panel.appendChild(lockedBox(lockedText));
      if (!state.lists.refunds.length) return panel.appendChild(lockedBox(QB.emptyText("refunds")));
      var rows = state.lists.refunds.map(function (refund) {
        return [refund.refund_id, refund.order_id, refund.sku, refund.reason, QB.formatRs(refund.amount)];
      });
      var built = table(["Refund", "Order", "Item", "Reason", "Amount"], rows, [4]);
      var foot = el("tfoot");
      var total = el("tr");
      var label = el("td", "", "Total paid");
      label.colSpan = 4;
      total.appendChild(label);
      total.appendChild(el("td", "num", QB.formatRs(QB.totalPaid(state.lists.refunds)))); // F21
      foot.appendChild(total);
      built.grid.appendChild(foot);
      panel.appendChild(built.wrap);
    });

    setPanel("logs", open ? "o" + JSON.stringify(state.lists.summary) : "locked", function (panel) {
      if (!open) return panel.appendChild(lockedBox(lockedText));
      var tiles = el("div", "tiles");
      QB.summaryRows(state.lists.summary).forEach(function (row) {
        var tile = el("div", "tile");
        tile.appendChild(el("div", "tile__value", String(row[1])));
        tile.appendChild(el("div", "tile__name", row[0]));
        tiles.appendChild(tile);
      });
      panel.appendChild(tiles);
    });

    var count = $("approvals-count");
    count.hidden = !open || state.lists.pending.length === 0; // F20
    count.textContent = String(state.lists.pending.length);
  }

  function renderToken() {
    var open = QB.canDecide(state.token);
    var input = $("token-input");
    input.value = ""; // F18: the token is never shown again
    input.disabled = open;
    input.placeholder = open ? "Token set for this tab" : "Enter the staff token";
    $("token-button").textContent = open ? "Lock" : "Unlock";
    $("token-form").classList.toggle("token--open", open);
    $("lock-note").textContent = open
      ? "Unlocked for this tab. The token is forgotten when the tab closes."
      : "Locked. Enter the staff token to decide refunds and see the lists. Chatting works without it.";
  }

  function setToken(value) {
    state.token = value;
    try {
      window.sessionStorage.setItem("qb-token", value); // this tab only, never long-term
    } catch (error) {
      /* storage may be off; the token then lives in memory only */
    }
    renderToken();
    renderLists();
    syncChatCards();
    refreshStaff();
  }

  function forgetToken(message) {
    state.token = "";
    state.lists = { pending: [], tickets: [], refunds: [], summary: null };
    try {
      window.sessionStorage.removeItem("qb-token");
    } catch (error) {
      /* nothing to remove */
    }
    renderToken();
    renderLists();
    syncChatCards();
    if (message) showToast(message);
  }

  function refreshStaff() {
    if (!QB.canDecide(state.token)) {
      renderLists();
      return Promise.resolve();
    }
    if (refreshing) {
      refreshAgain = true;
      return Promise.resolve();
    }
    refreshing = true;
    var paths = ["/pending", "/tickets", "/refunds", "/logs/summary"];
    return Promise.all(
      paths.map(function (path) {
        return api(path, { staff: true });
      })
    ).then(function (results) {
      refreshing = false;
      var unauthorized = results.some(function (res) {
        return res.status === 401;
      });
      if (unauthorized) return forgetToken(QB.errorMessage(401)); // F19
      var failed = results.find(function (res) {
        return res.status !== 200;
      });
      if (failed) {
        showToast(QB.errorMessage(failed.status));
        if (failed.status === 0) checkHealth();
      } else {
        state.lists = {
          pending: results[0].data,
          tickets: results[1].data,
          refunds: results[2].data,
          summary: results[3].data,
        };
        renderLists();
      }
      if (refreshAgain) {
        refreshAgain = false;
        return refreshStaff();
      }
    });
  }

  function selectTab(name, focus) {
    state.tab = name;
    TAB_NAMES.forEach(function (tab) {
      var button = $("tab-" + tab);
      var selected = tab === name;
      button.setAttribute("aria-selected", selected ? "true" : "false");
      button.tabIndex = selected ? 0 : -1;
      $("panel-" + tab).hidden = !selected;
      if (selected && focus) button.focus();
    });
    refreshStaff(); // F23: read again when a tab is opened
  }

  // Header: service and theme ----------------------------------------------------

  function checkHealth() {
    return api("/health").then(function (res) {
      var health = QB.healthState(res.status); // F26
      var pill = $("service-status");
      pill.classList.remove("status--wait", "status--ok", "status--down");
      pill.classList.add(health.running ? "status--ok" : "status--down");
      $("service-status-text").textContent = health.text;
    });
  }

  function currentTheme() {
    var set = document.documentElement.dataset.theme;
    if (set) return set;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function showTheme() {
    var dark = currentTheme() === "dark";
    var button = $("theme-toggle");
    button.setAttribute("aria-pressed", dark ? "true" : "false");
    button.setAttribute("aria-label", dark ? "Switch to light mode" : "Switch to dark mode");
  }

  function startTheme() {
    var saved = null;
    try {
      saved = window.localStorage.getItem("qb-theme");
    } catch (error) {
      saved = null;
    }
    if (saved === "dark" || saved === "light") document.documentElement.dataset.theme = saved;
    showTheme();
    $("theme-toggle").addEventListener("click", function () {
      var next = currentTheme() === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try {
        window.localStorage.setItem("qb-theme", next); // F27: the only thing kept long-term
      } catch (error) {
        /* the choice is then kept for this visit only */
      }
      showTheme();
    });
  }

  // Start ------------------------------------------------------------------------

  function start() {
    startTheme();

    $("chat-form").addEventListener("submit", function (event) {
      event.preventDefault();
      sendMessage();
    });
    $("message-input").addEventListener("input", updateComposer);
    $("message-input").addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        $("chat-form").requestSubmit(); // F5: Enter sends, Shift+Enter adds a line
      }
    });
    $("examples").addEventListener("click", function (event) {
      var button = event.target.closest("button");
      if (!button || !button.dataset.example) return;
      var input = $("message-input");
      input.value = button.dataset.example; // F11: fill the box only
      updateComposer();
      input.focus();
    });
    $("new-chat").addEventListener("click", newChat);

    $("token-form").addEventListener("submit", function (event) {
      event.preventDefault();
      if (QB.canDecide(state.token)) return forgetToken("Locked.");
      var value = $("token-input").value.trim();
      if (value) setToken(value);
    });
    $("refresh-button").addEventListener("click", function () {
      refreshStaff();
      checkHealth();
    });

    TAB_NAMES.forEach(function (name, index) {
      var button = $("tab-" + name);
      button.addEventListener("click", function () {
        selectTab(name, false);
      });
      button.addEventListener("keydown", function (event) {
        var step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
        if (!step) return;
        event.preventDefault();
        selectTab(TAB_NAMES[(index + step + TAB_NAMES.length) % TAB_NAMES.length], true);
      });
    });

    try {
      state.token = window.sessionStorage.getItem("qb-token") || "";
    } catch (error) {
      state.token = "";
    }
    renderToken();
    renderLists();
    updateComposer();
    checkHealth();
    if (state.token) refreshStaff();

    window.setInterval(function () {
      if (QB.shouldPoll(document.hidden, state.token)) refreshStaff(); // F23
    }, STAFF_TIMER_MS);
    window.setInterval(function () {
      if (!document.hidden) checkHealth();
    }, HEALTH_TIMER_MS);
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) {
        checkHealth();
        if (QB.shouldPoll(false, state.token)) refreshStaff();
      }
    });
  }

  start();
})();
