/* QuickBasket unified Staff Copilot: pure logic (specs/phase2/09-unified-ui).
 *
 * Nothing here touches the DOM or the network, so Node can test it.
 * staff.js connects it to the screen.
 */
(function (root, factory) {
  "use strict";
  var api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.QBStaff = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var MAX_CHARS = 1000;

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

  /** Format whole rupees with comma thousands marks, like "Rs 6,500". */
  function formatRs(amount) {
    var whole = Math.round(Number(amount) || 0);
    return "Rs " + String(whole).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  /** First 6 characters of a chat thread ID. */
  function shortId(threadId) {
    return typeof threadId === "string" ? threadId.slice(0, 6) : "";
  }

  /** Why sending is blocked, or "" when allowed. */
  function sendHint(text, busy, waiting) {
    if (waiting && waiting.length > 0) return "A refund is waiting for staff.";
    if (busy) return "Waiting for the reply.";
    if (!String(text || "").trim()) return "Type a message to send it.";
    return "";
  }

  /** May this message be sent now? */
  function canSend(text, busy, waiting) {
    return sendHint(text, busy, waiting) === "";
  }

  /** Short note shown under the box while waiting for a refund decision or reply. */
  function sendBlockedReason(text, busy, waiting) {
    if (waiting && waiting.length > 0) return "A refund is waiting for staff.";
    if (busy) return "Waiting for the reply.";
    return "";
  }

  /** Character counter state. Warns above 1,000; backend enforces G1. */
  function countState(length) {
    return { text: length + " / " + MAX_CHARS, warn: length > MAX_CHARS };
  }

  /** Body of POST /api/staff/chat. */
  function buildChatBody(message, threadId) {
    var body = { message: message };
    if (threadId) body.thread_id = threadId;
    return body;
  }

  /** One label per tool call, in the order used. */
  function toolLabels(toolsUsed) {
    return Array.isArray(toolsUsed) ? toolsUsed.slice() : [];
  }

  /** Reduce a TurnResponse into the next UI state. */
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

  /** Display lines of one waiting-refund approval card. */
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

  /** Label for the Approve button by confirmation step. */
  function approveLabel(item, step) {
    if (step === "confirm" || step === "sending") {
      return item.eligible ? "Confirm approve " + formatRs(item.amount) : "Confirm approve anyway";
    }
    return item.eligible ? "Approve" : "Approve anyway";
  }

  /** Two-step confirmation: idle -> confirm -> sending. */
  function nextApproveStep(step) {
    if (step === "idle") return "confirm";
    return "sending";
  }

  /** A rejection requires a non-empty reason. */
  function canReject(reason) {
    return String(reason || "").trim().length > 0;
  }

  /** Deciding or polling requires a staff token. */
  function canDecide(token) {
    return typeof token === "string" && token.length > 0;
  }

  /** Body of POST /api/staff/approve. */
  function decisionBody(threadId, decision, reason) {
    var body = { thread_id: threadId, decision: decision };
    if (decision === "reject") body.reason = String(reason || "").trim();
    return body;
  }

  /** Token header only; never sent in URLs or bodies. */
  function staffHeaders(token) {
    return token ? { "X-Staff-Token": token } : {};
  }

  /** Whether a pending refund belongs to the open chat. */
  function belongsToCurrentChat(current, other) {
    return Boolean(current) && current === other;
  }

  /** Short human sentence for failed staff requests. */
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

  /** Pending list inside a 409 detail, or []. */
  function conflictPending(detail) {
    if (detail && typeof detail === "object" && Array.isArray(detail.pending)) {
      return detail.pending.slice();
    }
    return [];
  }

  /** Notice text for a 409 conflict. */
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

  /** Poll staff data only while tab is visible, unlocked, and Staff tab is active. */
  function shouldPoll(hidden, token, isStaffTab) {
    return !hidden && Boolean(isStaffTab) && canDecide(token);
  }

  /** Sum of paid refunds. */
  function totalPaid(refunds) {
    return (refunds || []).reduce(function (sum, refund) {
      return sum + (Number(refund.amount) || 0);
    }, 0);
  }

  /** Order ID of a ticket, or "-". */
  function ticketOrder(ticket) {
    return ticket && ticket.order_id ? ticket.order_id : "-";
  }

  /** Empty-list message. */
  function emptyText(kind) {
    return EMPTY_TEXT[kind] || "Nothing yet";
  }

  /** 8 log summary rows in display order. */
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
    shouldPoll: shouldPoll,
    totalPaid: totalPaid,
    ticketOrder: ticketOrder,
    emptyText: emptyText,
    summaryRows: summaryRows,
  };
});
