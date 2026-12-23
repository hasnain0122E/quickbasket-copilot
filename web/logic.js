/* QuickBasket customer chat: the decisions (specs/phase2/07-customer-web-chat).
 *
 * Nothing here touches the page or the network, so Node can test it.
 * app.js connects it to the screen.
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

  var MAX_CHARS = 1000; // G1
  var SLOW_AFTER_SECONDS = 15; // spec section 5
  var FINISHED = ["resolved", "closed"];
  var STATUS_TEXT = {
    open: "Open",
    in_progress: "Being worked on",
    waiting_on_customer: "We replied",
    resolved: "Solved",
    closed: "Closed",
  };

  /** W6: the words that the backend hands to a person (T5). */
  var PERSON_MESSAGE = "I want to talk to a person";

  /** W1-c: what is wrong with the login boxes, or "" when they can be sent. */
  function loginProblem(customerId, last4) {
    if (!String(customerId || "").trim()) return "Enter your customer ID.";
    if (!/^[0-9]{4}$/.test(String(last4 || "").trim())) {
      return "Enter exactly the last 4 digits of your phone number.";
    }
    return "";
  }

  /** W1-b, W2-d, W2-e, W7-b: one short sentence for a failed request. 0 means no connection. */
  function errorText(where, status, detail) {
    var polite = typeof detail === "string" ? detail : "";
    if (status === 0) return "No connection. Check your internet and try again.";
    if (status === 401) return where === "login" && polite ? polite : "Please log in again.";
    if (status === 429) return polite || "Too many tries. Please wait a few minutes.";
    if (status === 422) return "This could not be sent. Please check it and try again.";
    return "Something went wrong on our side. Please try again.";
  }

  /** W2-a, W2-b: may this message be sent now? */
  function canSend(text, busy) {
    return !busy && String(text || "").trim() !== "";
  }

  /** W2-b: the character counter. Over the limit is a warning; the backend decides. */
  function countState(length) {
    return { text: length + " / " + MAX_CHARS, warn: length > MAX_CHARS };
  }

  /** W2: the note while the assistant works. */
  function waitingText(seconds) {
    return seconds < SLOW_AFTER_SECONDS
      ? "typing…"
      : "Still working, this can take up to a minute.";
  }

  /** W7-c: a new chat ID from 16 random bytes. */
  function newChatId(bytes) {
    var hex = Array.prototype.map.call(bytes, function (byte) {
      return ("0" + byte.toString(16)).slice(-2);
    });
    return "chat-" + hex.join("");
  }

  /** Only the letters and digits of a text, to compare names written in different ways. */
  function plain(text) {
    return String(text).toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
  }

  /** W3: the sources that the answer names after "From:" or "Source:", and all the others. */
  function sourceGroups(reply, sources) {
    var marker = /(?:from|sources?|سورس|ماخذ|ذریعہ)\s*\**\s*:/i.exec(String(reply || ""));
    var after = marker ? " " + plain(reply.slice(marker.index + marker[0].length)) + " " : "";
    function has(text) {
      var short = text.replace(/\([^)]*\)/g, " "); // the AI often leaves out "(…)" of a title
      return [text, short].some(function (name) {
        return after !== "" && after.indexOf(" " + plain(name) + " ") !== -1;
      });
    }
    var full = sources.filter(function (source) {
      return has(source);
    });
    var named = full.length
      ? full
      : sources.filter(function (source) {
          return has(source.split("›")[0]); // only the title of the page is named
        });
    return {
      named: named,
      checked: sources.filter(function (source) {
        return named.indexOf(source) === -1;
      }),
    };
  }

  /** W4: take the ticket sentence (T9) out of a reply, because the page shows a slip for it. */
  function splitTickets(reply, ticket) {
    var ending = /\s*((?:Ticket T-\d+ \(status: \w+\)\. )+)Our team replies within 24 hours\.\s*$/;
    var found = ending.exec(reply);
    if (!found) return { text: reply, tickets: ticket ? [ticket] : [] };
    var tickets = [];
    found[1].replace(/Ticket (T-\d+) \(status: (\w+)\)/g, function (all, number, status) {
      tickets.push({ ticket_id: number, status: status });
      return all;
    });
    return { text: reply.slice(0, found.index), tickets: tickets };
  }

  /** W5: a ticket status in plain words. */
  function statusText(status) {
    return STATUS_TEXT[status] || String(status);
  }

  /** W5: what "My tickets" shows of one ticket. */
  function ticketView(ticket) {
    var finished = FINISHED.indexOf(ticket.status) !== -1;
    return {
      number: ticket.ticket_id,
      status: ticket.status,
      statusText: statusText(ticket.status),
      summary: ticket.summary,
      order: ticket.order_id || "",
      reply: ticket.staff_reply || (finished ? "" : "Our team has not replied yet."),
      answered: Boolean(ticket.staff_reply),
    };
  }

  /** W5-a: the newest ticket first. */
  function sortTickets(tickets) {
    function number(ticket) {
      return Number(ticket.ticket_id.replace("T-", ""));
    }
    return tickets.slice().sort(function (a, b) {
      return number(b) - number(a);
    });
  }

  /** W8-c: pieces of plain, bold and italic text. The page puts each in as text, never as code. */
  function replyParts(text) {
    var pattern = /\*\*(?!\s)([^*\n]+?)(?<!\s)\*\*|\*(?!\s)([^*\n]+?)(?<!\s)\*/g;
    var parts = [];
    var place = 0;
    var match;
    while ((match = pattern.exec(text)) !== null) {
      if (match.index > place) parts.push({ text: text.slice(place, match.index), style: "plain" });
      parts.push(
        match[1] !== undefined
          ? { text: match[1], style: "bold" }
          : { text: match[2], style: "italic" }
      );
      place = match.index + match[0].length;
    }
    if (place < text.length) parts.push({ text: text.slice(place), style: "plain" });
    return parts;
  }

  /** W7-d: what this tab saved, or null when there is nothing useful. */
  function readSaved(text) {
    var saved;
    try {
      saved = JSON.parse(text);
    } catch (error) {
      return null;
    }
    if (!saved || typeof saved !== "object" || !Array.isArray(saved.entries)) return null;
    var complete = ["token", "customerId", "name", "chatId"].every(function (key) {
      return typeof saved[key] === "string" && saved[key] !== "";
    });
    return complete ? saved : null;
  }

  return {
    PERSON_MESSAGE: PERSON_MESSAGE,
    loginProblem: loginProblem,
    errorText: errorText,
    canSend: canSend,
    countState: countState,
    waitingText: waitingText,
    newChatId: newChatId,
    sourceGroups: sourceGroups,
    splitTickets: splitTickets,
    statusText: statusText,
    ticketView: ticketView,
    sortTickets: sortTickets,
    replyParts: replyParts,
    readSaved: readSaved,
  };
});
