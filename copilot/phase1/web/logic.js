/* QuickBasket staff page: pure logic (specs/phase1/06-frontend).
 *
 * Every decision of the page is a small function here. Nothing in this file touches
 * the page or the network, so Node can test it. app.js connects it to the screen.
 */
(function (root, factory) {
  "use strict";
  var api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api; // Node (tests)
  } else {
    root.QB = api; // browser
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var MAX_CHARS = 1000; // G1, F6

  var SUMMARY_NAMES = [
    ["messages_in", "Messages in"],
    ["messages_out", "Messages out"],
    ["tool_calls", "Tool calls"],
    ["tool_errors", "Tool errors"],
    ["blocked", "Blocked messages"],
    ["refunds_approved", "Refunds approved"],
    ["refunds_rejected", "Refunds rejected"],
    ["errors", "Errors"],
  ];

  var EMPTY_TEXT = {
    pending: "No refunds are waiting for staff",
    tickets: "No tickets yet",
    refunds: "No refunds yet",
  };

  /** F12: whole rupees with thousands marks, like "Rs 6,500". */
  function formatRs(amount) {
    var whole = Math.round(Number(amount) || 0);
    return "Rs " + String(whole).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  /** F7: the first 6 letters of a chat ID. */
  function shortId(threadId) {
    return typeof threadId === "string" ? threadId.slice(0, 6) : "";
  }

  /** F13: why the message box is off, or "" when sending is allowed. */
  function sendHint(text, busy, waiting) {
    if (waiting && waiting.length > 0) return "A refund is waiting for staff.";
    if (busy) return "Waiting for the reply.";
    if (!String(text || "").trim()) return "Type a message to send it.";
    return "";
  }

  /** F5, F6, F13: may this message be sent now? */
  function canSend(text, busy, waiting) {
    return sendHint(text, busy, waiting) === "";
  }

  /** F13: the short reason shown in the message box when a refund waits or a reply is coming. */
  function sendBlockedReason(text, busy, waiting) {
    if (waiting && waiting.length > 0) return "A refund is waiting for staff.";
    if (busy) return "Waiting for the reply.";
    return "";
  }

  /** F6: the character counter. Over 1000 is a warning, not a stop. */
  function countState(length) {
    return { text: length + " / " + MAX_CHARS, warn: length > MAX_CHARS };
  }

  /** F5, F7: the body of POST /chat. The chat ID is added only when there is one. */
  function buildChatBody(message, threadId) {
    var body = { message: message };
    if (threadId) body.thread_id = threadId;
    return body;
  }

  /** F8: one label per tool call, in the order used. */
  function toolLabels(toolsUsed) {
    return Array.isArray(toolsUsed) ? toolsUsed.slice() : [];
  }

  /** F7, F12, F16, F20: what the page keeps after one answer of the service (B2). */
  function reduceTurn(state, turn) {
    var pending = Array.isArray(turn.pending) ? turn.pending.slice() : [];
    return {
      threadId: turn.thread_id || (state && state.threadId) || null,
      waiting: pending,
      reply: turn.status === "approval_needed" ? null : turn.reply,
      toolLabels: toolLabels(turn.tools_used),
      needsApproval: turn.status === "approval_needed",
    };
  }

  /** F12, F14: the text lines of a waiting-refund card. The numbers are the store's (G8). */
  function cardLines(item) {
    var lines = [
      "Order " + item.order_id,
      "Item " + item.sku,
      "Reason " + item.reason,
      "Amount " + formatRs(item.amount),
    ];
    if (item.eligible) {
      lines.push("Store check: " + item.message);
    } else {
      lines.push("The store will refuse this: " + item.message);
    }
    lines.push("Nothing is paid until staff approve.");
    return lines;
  }

  /** F14, F15: the approve button text. */
  function approveLabel(item, step) {
    if (step === "confirm" || step === "sending") {
      return item.eligible ? "Confirm approve " + formatRs(item.amount) : "Confirm approve anyway";
    }
    return item.eligible ? "Approve" : "Approve anyway";
  }

  /** F15: approve takes two presses (confirm), then stays sending. */
  function nextApproveStep(step) {
    if (step === "idle") return "confirm";
    return "sending";
  }

  /** F15: a reject needs a reason that is not empty. */
  function canReject(reason) {
    return String(reason || "").trim().length > 0;
  }

  /** F15, F18: deciding needs a staff token. */
  function canDecide(token) {
    return typeof token === "string" && token.length > 0;
  }

  /** F15: the body of POST /approve. A reason is sent only with a reject. */
  function decisionBody(threadId, decision, reason) {
    var body = { thread_id: threadId, decision: decision };
    if (decision === "reject") body.reason = String(reason || "").trim();
    return body;
  }

  /** F18: the token travels only in this header. */
  function staffHeaders(token) {
    return token ? { "X-Staff-Token": token } : {};
  }

  /** F17: is this refund in the chat that is open? */
  function belongsToCurrentChat(current, other) {
    return Boolean(current) && current === other;
  }

  /** F19, F25: a short human sentence for a failed request. Never raw data. */
  function errorMessage(status) {
    if (status === 0) return "Cannot reach the service. Check that it is running.";
    if (status === 401) return "The staff token was not accepted.";
    if (status === 404) return "This chat is not known to the service. Start a new chat.";
    if (status === 409) {
      return "A refund is waiting for staff, or nothing is waiting here. The lists were refreshed.";
    }
    if (status === 422) return "Please check what you typed and try again.";
    return "Something went wrong. Please try again.";
  }

  /** F13, F24: the waiting refunds inside a 409, or none. */
  function conflictPending(detail) {
    if (detail && typeof detail === "object" && Array.isArray(detail.pending)) {
      return detail.pending.slice();
    }
    return [];
  }

  /** F24: the sentence for a 409. Several refunds in one chat cannot be decided here (B10). */
  function conflictNotice(detail) {
    var pending = conflictPending(detail);
    if (pending.length > 1) {
      return (
        pending.length +
        " refunds are waiting in this chat. The service decides one refund per chat, " +
        "so please decide them in the terminal for now."
      );
    }
    if (pending.length === 1) return "A refund is waiting for staff. Decide it first.";
    return "Nothing is waiting in this chat.";
  }

  /** F26: the header sign for the service. */
  function healthState(status) {
    if (status === 200) return { running: true, text: "Service running" };
    return { running: false, text: "Service not reachable" };
  }

  /** F23: read staff data only when the page is visible and unlocked. */
  function shouldPoll(hidden, token) {
    return !hidden && canDecide(token);
  }

  /** F21: the total of the refunds paid. */
  function totalPaid(refunds) {
    return (refunds || []).reduce(function (sum, refund) {
      return sum + (Number(refund.amount) || 0);
    }, 0);
  }

  /** F21: the order of a ticket, or a dash. */
  function ticketOrder(ticket) {
    return ticket && ticket.order_id ? ticket.order_id : "-";
  }

  /** F22: the words of an empty list. */
  function emptyText(kind) {
    return EMPTY_TEXT[kind] || "Nothing yet";
  }

  /** F21: the 8 counts with plain names, in a fixed order. */
  function summaryRows(summary) {
    return SUMMARY_NAMES.map(function (pair) {
      return [pair[1], Number((summary || {})[pair[0]]) || 0];
    });
  }

  return {
    MAX_CHARS: MAX_CHARS,
    formatRs: formatRs,
    shortId: shortId,
    sendHint: sendHint,
    canSend: canSend,
    sendBlockedReason: sendBlockedReason,
    countState: countState,
    buildChatBody: buildChatBody,
    toolLabels: toolLabels,
    reduceTurn: reduceTurn,
    cardLines: cardLines,
    approveLabel: approveLabel,
    nextApproveStep: nextApproveStep,
    canReject: canReject,
    canDecide: canDecide,
    decisionBody: decisionBody,
    staffHeaders: staffHeaders,
    belongsToCurrentChat: belongsToCurrentChat,
    errorMessage: errorMessage,
    conflictPending: conflictPending,
    conflictNotice: conflictNotice,
    healthState: healthState,
    shouldPoll: shouldPoll,
    totalPaid: totalPaid,
    ticketOrder: ticketOrder,
    emptyText: emptyText,
    summaryRows: summaryRows,
  };
});
