/* QuickBasket unified Staff Copilot: connects staff_logic.js to the screen and backend.
 *
 * Rules kept here (specs/phase2/09-unified-ui): all dynamic text goes in via textContent;
 * the staff token stays in sessionStorage for this tab only and travels only in X-Staff-Token;
 * polling runs only while visible, unlocked, and on the Staff tab.
 */
(function () {
  "use strict";

  var QB = window.QBStaff;
  var TOKEN_KEY = "qb-staff-token";
  var POLL_MS = 10000;
  var HEALTH_MS = 30000;
  var CONFIRM_MS = 6000;
  var STAFF_TABS = ["approvals", "tickets", "refunds", "logs"];

  var activeMode = "customer";
  var state = {
    threadId: null,
    waiting: [],
    busy: false,
    token: "",
    tab: "approvals",
    lists: { pending: [], tickets: [], refunds: [], summary: null },
    approveSteps: {},
  };
  var signatures = {};
  var refreshing = false;
  var refreshAgain = false;
  var visit = 0;
  var toastTimer = null;

  function $(id) {
    return document.getElementById(id);
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  // Mode switcher -----------------------------------------------------------------

  function selectMode(mode, focusTab) {
    activeMode = mode === "staff" ? "staff" : "customer";
    var isStaff = activeMode === "staff";
    $("mode-customer").setAttribute("aria-selected", String(!isStaff));
    $("mode-customer").tabIndex = isStaff ? -1 : 0;
    $("mode-staff").setAttribute("aria-selected", String(isStaff));
    $("mode-staff").tabIndex = isStaff ? 0 : -1;
    $("customer-mode").hidden = isStaff;
    $("staff-mode").hidden = !isStaff;
    if (focusTab) $(isStaff ? "mode-staff" : "mode-customer").focus();
    if (isStaff) {
      checkHealth();
      if (QB.canDecide(state.token)) refreshStaff();
      else $("staff-token-input").focus();
    }
  }

  // Backend calls -----------------------------------------------------------------

  function call(path, options) {
    options = options || {};
    var headers = { Accept: "application/json" };
    if (options.body) headers["Content-Type"] = "application/json";
    if (options.staff) Object.assign(headers, QB.staffHeaders(options.token || state.token));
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
        return { status: 0, data: null };
      });
  }

  function detailOf(res) {
    return res.data && res.data.detail !== undefined ? res.data.detail : null;
  }

  function showToast(text) {
    var toast = $("staff-toast");
    toast.textContent = text;
    toast.hidden = false;
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(function () {
      toast.hidden = true;
    }, 5000);
  }

  function scrollChat() {
    var box = $("staff-messages");
    box.scrollTop = box.scrollHeight;
  }

  // Token gate & workspace visibility --------------------------------------------

  function saveToken(token) {
    try {
      window.sessionStorage.setItem(TOKEN_KEY, token);
    } catch (error) {
      return;
    }
  }

  function loadToken() {
    try {
      return window.sessionStorage.getItem(TOKEN_KEY) || "";
    } catch (error) {
      return "";
    }
  }

  function dropToken() {
    try {
      window.sessionStorage.removeItem(TOKEN_KEY);
    } catch (error) {
      return;
    }
  }

  function showGate(errorMessage) {
    var unlocked = QB.canDecide(state.token);
    $("staff-gate").hidden = unlocked;
    $("staff-workspace").hidden = !unlocked;
    $("staff-login-error").textContent = errorMessage || "";
  }

  function lockStaff(message) {
    visit += 1;
    state.token = "";
    state.threadId = null;
    state.waiting = [];
    state.busy = false;
    state.lists = { pending: [], tickets: [], refunds: [], summary: null };
    state.approveSteps = {};
    signatures = {};
    dropToken();
    clearChat();
    renderLists();
    updateComposer();
    showGate(message || "");
    if (activeMode === "staff") $("staff-token-input").focus();
  }

  function unlockWith(token) {
    var clean = String(token || "").trim();
    if (!clean) {
      shakeGate("Enter the staff token.");
      return;
    }
    var thisVisit = visit;
    $("staff-unlock-button").disabled = true;
    $("staff-login-error").textContent = "";
    call("/api/staff/verify", { method: "POST", staff: true, token: clean }).then(function (res) {
      $("staff-unlock-button").disabled = false;
      $("staff-token-input").value = "";
      if (thisVisit !== visit) return;
      if (res.status === 200) {
        state.token = clean;
        saveToken(clean);
        showGate("");
        renderLists();
        updateComposer();
        refreshStaff();
        $("staff-message-input").focus();
      } else {
        shakeGate(QB.errorMessage(res.status));
      }
    });
  }

  function shakeGate(text) {
    $("staff-login-error").textContent = text;
    $("staff-token-form").classList.remove("is-wrong");
    void $("staff-token-form").offsetHeight;
    $("staff-token-form").classList.add("is-wrong");
    $("staff-token-input").focus();
  }

  // Staff simulation chat --------------------------------------------------------

  function toolsRow(tools) {
    var row = el("div", "tools");
    row.appendChild(el("span", "tools__label", "Tools used"));
    tools.forEach(function (name) {
      row.appendChild(el("span", "chip", name));
    });
    return row;
  }

  function addMessage(role, text, tools) {
    $("staff-empty-chat").hidden = true;
    var wrap = el("div", "said" + (role === "user" ? " said--me" : ""));
    wrap.appendChild(el("span", "sr-only", role === "user" ? "Customer:" : "Copilot:"));
    wrap.appendChild(el("div", "bubble", text));
    if (tools && tools.length) wrap.appendChild(toolsRow(tools));
    $("staff-messages").appendChild(wrap);
    scrollChat();
  }

  function addNote(text, isError, tools) {
    $("staff-empty-chat").hidden = true;
    var wrap = el("div", "said");
    wrap.appendChild(el("p", "note" + (isError ? " note--error" : ""), text));
    if (tools && tools.length) wrap.appendChild(toolsRow(tools));
    $("staff-messages").appendChild(wrap);
    scrollChat();
  }

  function clearChat() {
    var box = $("staff-messages");
    Array.prototype.slice.call(box.children).forEach(function (child) {
      if (child.id !== "staff-empty-chat") child.remove();
    });
    $("staff-empty-chat").hidden = false;
    $("staff-chat-id").textContent = "not started";
  }

  function updateComposer() {
    var input = $("staff-message-input");
    var text = input.value;
    var waiting = state.waiting.length > 0;
    input.disabled = waiting;
    $("staff-send-button").disabled = !QB.canSend(text, state.busy, state.waiting);
    $("staff-new-chat").disabled = state.busy;
    $("staff-typing").hidden = !state.busy;
    $("staff-send-hint").textContent = QB.sendBlockedReason(text, state.busy, state.waiting);
    var count = QB.countState(text.length);
    var counter = $("staff-char-count");
    counter.textContent = count.text;
    counter.classList.toggle("count--warn", count.warn);
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 150) + "px";
  }

  function syncChatCards() {
    Array.prototype.forEach.call($("staff-messages").querySelectorAll(".js-staff-card"), function (node) {
      node.remove();
    });
    state.waiting.forEach(function (item) {
      var wrap = el("div", "said js-staff-card");
      wrap.appendChild(renderCard(item, "chat"));
      $("staff-messages").appendChild(wrap);
    });
    scrollChat();
  }

  function applyTurn(turn) {
    var next = QB.reduceTurn({ threadId: state.threadId, waiting: state.waiting }, turn);
    state.threadId = next.threadId;
    state.waiting = next.waiting;
    $("staff-chat-id").textContent = state.threadId || "not started";
    if (next.reply !== null) {
      addMessage("bot", next.reply, next.toolLabels);
    } else {
      addNote("The copilot asked staff to approve a refund.", false, next.toolLabels);
    }
    syncChatCards();
    updateComposer();
  }

  function sendMessage() {
    var input = $("staff-message-input");
    var text = input.value;
    if (!QB.canSend(text, state.busy, state.waiting) || !QB.canDecide(state.token)) return;
    var thisVisit = visit;
    addMessage("user", text, []);
    input.value = "";
    state.busy = true;
    updateComposer();
    call("/api/staff/chat", {
      method: "POST",
      staff: true,
      body: QB.buildChatBody(text, state.threadId),
    }).then(function (res) {
      if (thisVisit !== visit) return;
      state.busy = false;
      if (res.status === 200) {
        applyTurn(res.data);
      } else if (res.status === 401) {
        lockStaff(QB.errorMessage(401));
        return;
      } else if (res.status === 409) {
        var detail = detailOf(res);
        state.waiting = QB.conflictPending(detail);
        addNote("That message was not sent. " + QB.conflictNotice(detail), true);
        syncChatCards();
      } else {
        addNote(QB.errorMessage(res.status), true);
        if (res.status === 0) checkHealth();
      }
      updateComposer();
      if (!input.disabled) input.focus();
      refreshStaff();
    });
  }

  function newChat() {
    if (state.busy) return;
    state.threadId = null;
    state.waiting = [];
    clearChat();
    updateComposer();
    $("staff-message-input").focus();
  }

  // Refund cards -----------------------------------------------------------------

  function cardKey(item) {
    return [item.thread_id, item.order_id, item.sku].join("|");
  }

  function approveText(item, step) {
    return step === "sending" ? "Approving..." : QB.approveLabel(item, step);
  }

  function syncApproveButtons(key) {
    Array.prototype.forEach.call(document.querySelectorAll(".staff-card"), function (card) {
      if (card.dataset.key !== key) return;
      var button = card.querySelector(".js-approve");
      var step = state.approveSteps[key] || "idle";
      var item = JSON.parse(card.dataset.item);
      button.textContent = approveText(item, step);
      button.classList.toggle("button--confirm", step === "confirm");
      button.classList.toggle("button--green", step !== "confirm");
      Array.prototype.forEach.call(card.querySelectorAll("button, input"), function (control) {
        var rejectLocked = control.classList.contains("js-reject") && !QB.canReject(card.querySelector("input").value);
        control.disabled = step === "sending" || !QB.canDecide(state.token) || rejectLocked;
      });
    });
  }

  function renderCard(item, where) {
    var key = cardKey(item);
    var card = el("article", "staff-card" + (item.eligible ? "" : " staff-card--ineligible"));
    card.dataset.key = key;
    card.dataset.item = JSON.stringify(item);

    var head = el("div", "staff-card__head");
    head.appendChild(el("span", "staff-card__title", "Refund waiting for staff"));
    head.appendChild(el("span", "staff-card__amount", QB.formatRs(item.amount)));
    card.appendChild(head);
    if (where === "staff") {
      var here = QB.belongsToCurrentChat(state.threadId, item.thread_id);
      card.appendChild(
        el("p", "staff-card__chat", "Chat " + QB.shortId(item.thread_id) + (here ? " (open chat)" : ""))
      );
    }

    var list = el("ul", "staff-card__lines");
    QB.cardLines(item).forEach(function (line) {
      var li = el("li", "", line);
      if (line.indexOf("The store will refuse") === 0) li.className = "is-refuse";
      if (line.indexOf("Nothing is paid") === 0) li.className = "is-safe";
      list.appendChild(li);
    });
    card.appendChild(list);

    var actions = el("div", "staff-card__actions");
    var approve = el("button", "button button--green js-approve", approveText(item, "idle"));
    approve.type = "button";
    actions.appendChild(approve);
    card.appendChild(actions);

    var reject = el("div", "staff-card__reject");
    var reason = el("input");
    reason.type = "text";
    reason.maxLength = 200;
    reason.placeholder = "Reason for rejecting (required)";
    reason.setAttribute("aria-label", "Reason for rejecting the refund of " + item.order_id + " " + item.sku);
    var rejectBtn = el("button", "button button--danger js-reject", "Reject");
    rejectBtn.type = "button";
    var rejectRow = el("div", "staff-card__actions");
    rejectRow.appendChild(rejectBtn);
    reject.appendChild(reason);
    reject.appendChild(rejectRow);
    card.appendChild(reject);

    var err = el("p", "staff-card__error");
    err.hidden = true;
    card.appendChild(err);

    function fail(text) {
      state.approveSteps[key] = "idle";
      err.textContent = text;
      err.hidden = false;
      syncApproveButtons(key);
    }

    approve.addEventListener("click", function () {
      var step = state.approveSteps[key] || "idle";
      if (step === "sending" || !QB.canDecide(state.token)) return;
      step = QB.nextApproveStep(step);
      state.approveSteps[key] = step;
      syncApproveButtons(key);
      if (step === "confirm") {
        window.setTimeout(function () {
          if (state.approveSteps[key] === "confirm") {
            state.approveSteps[key] = "idle";
            syncApproveButtons(key);
          }
        }, CONFIRM_MS);
        return;
      }
      err.hidden = true;
      decide(item, "approve", "", fail);
    });

    reason.addEventListener("input", function () {
      syncApproveButtons(key);
    });
    rejectBtn.addEventListener("click", function () {
      if (!QB.canReject(reason.value) || !QB.canDecide(state.token)) return;
      state.approveSteps[key] = "sending";
      syncApproveButtons(key);
      err.hidden = true;
      decide(item, "reject", reason.value, fail);
    });

    window.setTimeout(function () {
      syncApproveButtons(key);
    }, 0);
    return card;
  }

  function decide(item, decision, reason, fail) {
    var thisVisit = visit;
    var key = cardKey(item);
    call("/api/staff/approve", {
      method: "POST",
      staff: true,
      body: QB.decisionBody(item.thread_id, decision, reason),
    }).then(function (res) {
      if (thisVisit !== visit) return;
      if (res.status === 200) {
        delete state.approveSteps[key];
        if (QB.belongsToCurrentChat(state.threadId, item.thread_id)) {
          applyTurn(res.data);
        } else {
          var said = res.data.reply ? " Copilot: " + res.data.reply : "";
          showToast(
            (decision === "approve" ? "Approved" : "Rejected") +
              " in chat " + QB.shortId(item.thread_id) + "." + said.slice(0, 160)
          );
        }
        refreshStaff();
        return;
      }
      if (res.status === 401) {
        lockStaff(QB.errorMessage(401));
        return;
      }
      var detail = detailOf(res);
      if (res.status === 409 && QB.conflictPending(detail).length > 1) {
        fail(QB.conflictNotice(detail));
      } else if (res.status === 409) {
        fail("This refund is no longer waiting. The lists were refreshed.");
      } else {
        fail(QB.errorMessage(res.status));
      }
      if (res.status === 0) checkHealth();
      refreshStaff();
    });
  }

  // Staff panels & polling -------------------------------------------------------

  function setPanel(name, signature, build) {
    if (signatures[name] === signature) return;
    signatures[name] = signature;
    var panel = $("staff-panel-" + name);
    clear(panel);
    build(panel);
  }

  function table(headers, rows, numericColumns) {
    var wrap = el("div", "table-wrap");
    var grid = el("table", "data-table");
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
    setPanel("approvals", open ? "o" + JSON.stringify(state.lists.pending) : "locked", function (panel) {
      if (!open) return;
      if (!state.lists.pending.length) {
        return panel.appendChild(el("p", "locked-box", QB.emptyText("pending")));
      }
      state.lists.pending.forEach(function (item) {
        panel.appendChild(renderCard(item, "staff"));
      });
    });

    setPanel("tickets", open ? "o" + JSON.stringify(state.lists.tickets) : "locked", function (panel) {
      if (!open) return;
      if (!state.lists.tickets.length) {
        return panel.appendChild(el("p", "locked-box", QB.emptyText("tickets")));
      }
      var rows = state.lists.tickets.map(function (ticket) {
        var badge = el("span", "badge badge--" + ticket.priority, ticket.priority);
        return [ticket.ticket_id, ticket.summary, ticket.category, badge, QB.ticketOrder(ticket)];
      });
      panel.appendChild(table(["Ticket", "Summary", "Category", "Priority", "Order"], rows, []).wrap);
    });

    setPanel("refunds", open ? "o" + JSON.stringify(state.lists.refunds) : "locked", function (panel) {
      if (!open) return;
      if (!state.lists.refunds.length) {
        return panel.appendChild(el("p", "locked-box", QB.emptyText("refunds")));
      }
      var rows = state.lists.refunds.map(function (refund) {
        return [refund.refund_id, refund.order_id, refund.sku, refund.reason, QB.formatRs(refund.amount)];
      });
      var built = table(["Refund", "Order", "Item", "Reason", "Amount"], rows, [4]);
      var foot = el("tfoot");
      var total = el("tr");
      var label = el("td", "", "Total paid");
      label.colSpan = 4;
      total.appendChild(label);
      total.appendChild(el("td", "num", QB.formatRs(QB.totalPaid(state.lists.refunds))));
      foot.appendChild(total);
      built.grid.appendChild(foot);
      panel.appendChild(built.wrap);
    });

    setPanel("logs", open ? "o" + JSON.stringify(state.lists.summary) : "locked", function (panel) {
      if (!open) return;
      var tiles = el("div", "tiles");
      QB.summaryRows(state.lists.summary).forEach(function (row) {
        var tile = el("div", "tile");
        tile.appendChild(el("div", "tile__value", String(row[1])));
        tile.appendChild(el("div", "tile__name", row[0]));
        tiles.appendChild(tile);
      });
      panel.appendChild(tiles);
    });

    var count = $("staff-approvals-count");
    count.hidden = !open || state.lists.pending.length === 0;
    count.textContent = String(state.lists.pending.length);
  }

  function refreshStaff() {
    if (!QB.canDecide(state.token)) return Promise.resolve();
    if (refreshing) {
      refreshAgain = true;
      return Promise.resolve();
    }
    refreshing = true;
    var thisVisit = visit;
    var paths = [
      "/api/staff/pending",
      "/api/staff/tickets",
      "/api/staff/refunds",
      "/api/staff/logs/summary",
    ];
    return Promise.all(
      paths.map(function (path) {
        return call(path, { staff: true });
      })
    ).then(function (results) {
      refreshing = false;
      if (thisVisit !== visit) return;
      if (results.some(function (res) { return res.status === 401; })) {
        lockStaff(QB.errorMessage(401));
        return;
      }
      var failed = results.find(function (res) { return res.status !== 200; });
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

  function selectStaffTab(name, focus) {
    state.tab = name;
    STAFF_TABS.forEach(function (tab) {
      var button = $("staff-tab-" + tab);
      var selected = tab === name;
      button.setAttribute("aria-selected", String(selected));
      button.tabIndex = selected ? 0 : -1;
      $("staff-panel-" + tab).hidden = !selected;
      if (selected && focus) button.focus();
    });
    refreshStaff();
  }

  function checkHealth() {
    return call("/api/health").then(function (res) {
      var ok = res.status === 200;
      var pill = $("staff-service-status");
      pill.classList.remove("staff-status--ok", "staff-status--down");
      pill.classList.add(ok ? "staff-status--ok" : "staff-status--down");
      $("staff-service-text").textContent = ok ? "Service running" : "Service not reachable";
    });
  }

  // Initialization ---------------------------------------------------------------

  function start() {
    $("mode-customer").addEventListener("click", function () {
      selectMode("customer", false);
    });
    $("mode-staff").addEventListener("click", function () {
      selectMode("staff", false);
    });
    $("mode-bar").addEventListener("keydown", function (event) {
      if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
        event.preventDefault();
        selectMode(activeMode === "customer" ? "staff" : "customer", true);
      }
    });

    $("staff-token-form").addEventListener("submit", function (event) {
      event.preventDefault();
      unlockWith($("staff-token-input").value);
    });
    $("staff-lock").addEventListener("click", function () {
      lockStaff("");
    });
    $("staff-refresh").addEventListener("click", function () {
      refreshStaff();
      checkHealth();
    });

    $("staff-chat-form").addEventListener("submit", function (event) {
      event.preventDefault();
      sendMessage();
    });
    $("staff-message-input").addEventListener("input", updateComposer);
    $("staff-message-input").addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        $("staff-chat-form").requestSubmit();
      }
    });
    $("staff-examples").addEventListener("click", function (event) {
      var button = event.target.closest("button");
      if (!button || !button.dataset.staffExample) return;
      var input = $("staff-message-input");
      input.value = button.dataset.staffExample;
      updateComposer();
      input.focus();
    });
    $("staff-new-chat").addEventListener("click", newChat);

    STAFF_TABS.forEach(function (name, index) {
      var button = $("staff-tab-" + name);
      button.addEventListener("click", function () {
        selectStaffTab(name, false);
      });
      button.addEventListener("keydown", function (event) {
        var step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
        if (!step) return;
        event.preventDefault();
        selectStaffTab(STAFF_TABS[(index + step + STAFF_TABS.length) % STAFF_TABS.length], true);
      });
    });

    var savedToken = loadToken();
    if (savedToken) {
      state.token = savedToken;
      showGate("");
      renderLists();
      updateComposer();
      call("/api/staff/verify", { method: "POST", staff: true, token: savedToken }).then(function (res) {
        if (res.status !== 200) lockStaff("");
      });
    } else {
      showGate("");
      updateComposer();
    }

    window.setInterval(function () {
      if (QB.shouldPoll(document.hidden, state.token, activeMode === "staff")) refreshStaff();
    }, POLL_MS);
    window.setInterval(function () {
      if (!document.hidden && activeMode === "staff") checkHealth();
    }, HEALTH_MS);
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden && activeMode === "staff") {
        checkHealth();
        if (QB.shouldPoll(false, state.token, true)) refreshStaff();
      }
    });
  }

  start();
})();
