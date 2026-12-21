# Spec: Frontend (bonus)

- Feature: 06 Frontend
- Status: Done
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Staff use the copilot from a web page instead of the terminal. One page, served by the backend service, lets a support agent chat as a customer would, see the refund that waits for approval, approve or reject it, and read tickets, refunds and the log summary.
The page only shows and sends. Every rule (guardrails, refund checks, approval, token) stays in the backend, so the page can never be a way around them.

## 2. User stories
- As a support agent, I want to open one address and start chatting, so that I need no terminal and no install.
- As a support agent, I want to send a customer message and read the copilot's reply, with the tools it used, as in the terminal.
- As a support agent, I want to see a waiting refund with the store's numbers (order, item, reason, amount, eligible), so that I decide with facts, not with the AI's words.
- As a support agent, I want to approve or reject that refund on the page, with a reason for a reject, so that money only moves when I agree.
- As a support agent, I want to see tickets, refunds and the log summary on the same page, so that I can follow what the copilot did.
- As the store owner, I want the staff token to stay out of the page's address, storage on disk and screen, so that a shared computer does not leak it.
- As a support agent, I want clear messages when something fails (wrong token, service down, waiting refund), so that I know what to do and the page never breaks.
- As a support agent, I want a clean page that works with keyboard, on a small screen and in dark mode, so that it is pleasant to use all day.

## 3. Rules
The page uses only the service of feature 05 (B1 to B24) and changes none of its rules. Today for the store is 21 December 2026.

### Serving the page
- F1: The page is served by the same service at its main address (`/`) and needs no token, because it holds no data. Its style and script files are served by the same service.
- F2: The page loads nothing from another website (no fonts, scripts, images or tracking). It works with no internet other than the service itself.
- F3: Serving the page does not change any rule of the service: the staff endpoints still need the token (B16, B17), and a path outside the page's own files is never served.
- F4: The page and its files hold no staff token, no API key and no system prompt.

### Chat
- F5: Staff type a message and send it (button, or Enter; Shift+Enter makes a new line). The message appears at once as typed, then the reply appears when it is finished (B1, R27). While waiting for the reply, a "typing" sign shows and sending is paused.
- F6: An empty message, or one with only spaces, is not sent by the page (the send button stays off). A message over 1,000 characters is still sent, because the service answers it with the refusal reply (G1); a character counter turns to a warning when it goes over 1,000.
- F7: The first answer gives the chat's ID and the page keeps it for every next message, so the chat has memory (R26). A "New chat" button forgets it and clears the screen, so the next message starts a new chat with no memory.
- F8: Every reply shows the tools used in that step, in order, one label per call (B4). A step with no tool shows none.
- F9: Every message and reply is shown as plain text. A message that looks like HTML or a command is never run or shown as page code, and line breaks are kept (data, never instructions).
- F10: A blocked message shows the refusal reply like any reply (B19). The page adds no "blocked" sign of its own.
- F11: The page offers a few example messages to click (order status, refund, a blocked one) which fill the box; they are only text and are not sent until staff send them.

### Waiting refund and decision
- F12: When the answer says a refund waits (status `approval_needed`), the chat shows a card with order, item, reason, the amount in rupees with thousands marks (for example Rs 6,500), and the store's message. The card says clearly that nothing is paid yet. The amount is the one the service sent, never one read from the reply text (G8).
- F13: While a refund waits in the current chat, the message box is off and says why. After the refund is decided it is on again (B8).
- F14: If the waiting refund is not eligible (eligible false), the card says the store will refuse it and shows the store's message. Staff can still approve it, as the service allows; the button then says so ("Approve anyway").
- F15: Deciding needs the staff token (F18). Approve asks for one more click to confirm ("Confirm approve Rs 6,500") because it moves money. Reject needs a reason that is not empty, and the reject button stays off until there is one (B5).
- F16: After a decision the card goes away, the copilot's reply is added to the chat it belongs to, and its tools are shown (B5, B6). If the service says the refund needs another approval (B5i), a new card shows.
- F17: A refund waiting in another chat (for example after a reload) is shown in the staff list, can be decided there, and the reply is shown as a short note naming the chat; the reply is not added to the wrong chat (B23).

### Staff area
- F18: The staff area has a field for the token. Until a token is entered the staff lists are locked and say so; chatting still works. The token is only sent in the header `X-Staff-Token`. It is never put in an address, never written to the disk (only kept while this browser tab is open), never shown again after it is entered, and never printed to the console.
- F19: A 401 from the service (wrong, missing or not set token) shows one plain message, "The staff token was not accepted", locks the staff area again and forgets the token. The page does not say which of the three cases it was (B17).
- F20: The Approvals list shows every waiting refund of every chat, oldest first, with the same card as in the chat (B11), and a count on its tab.
- F21: The Tickets list shows ticket number, summary, category, priority and order number (a dash when there is none) (B12). The Refunds list shows refund number, order, item, reason and amount, with the total paid (B13). The Log summary shows the 8 counts with plain names (B14).
- F22: With nothing to show, each list says so in words ("No refunds yet").
- F23: Staff data is read again when a tab is opened, after every chat step and every decision, on a "Refresh" button, and every 10 seconds while the page is open, unlocked and visible. It is not read while the page is hidden.
- F24: A chat with more than one waiting refund cannot be decided by the service in one call (B10). The page shows all of them, says that staff must decide them in the terminal for now, and does not try to guess.

### Messages for problems
- F25: Every failure shows a short human message and never raw data: service not reachable (and a "service running" sign in the header turns off), 401 (F19), 404 ("this chat is not known to the service"), 409 (a refund waits, or nothing waits: the page refreshes its lists), 422 (what to fix) and any other error ("something went wrong, try again"). After a failure the page is still usable.
- F26: The header shows whether the service is running, read from the health address when the page opens and again every 30 seconds.

### Look and use
- F27: The page follows the system light or dark setting and has a button to switch; the choice is remembered (only the choice, never the token).
- F28: On a narrow screen (a phone) the chat and the staff area are one under the other, or in tabs, with nothing cut off or scrolling sideways.
- F29: Everything works with the keyboard, with a visible focus mark. Buttons and fields have names for screen readers, new replies are announced politely, text contrast is readable, and animation stops when the system asks for less motion.
- F30: The page shows the store's name and does not claim anything the copilot cannot do. It says it is a staff tool.

## 4. Acceptance criteria
All examples use the given store data, today = 21 December 2026, a new store and no waiting refunds unless stated. Automatic tests use the service with a stand-in AI (never the real one). The staff token in tests is "test-staff-token" (made up). Rules that are about the look are checked by hand in a real browser (section 6 of the plan) and by tests of the page's text and structure.

### F1 to F4 Serving
- F1a: Given the service, when `GET /` is read with no token, then the answer is 200 and HTML with a title that holds "QuickBasket".
- F1b: Given the page, when its style file and its script files are read, then each answers 200 with the right content type.
- F2a: Given the page and its files, when every address in them is read, then none points to another website.
- F3a: Given the page is served, when `GET /tickets` is read with no token, then it is still 401 (B16).
- F3b: Given a path that goes out of the page's folder (for example `/static/../api.py`), when it is read, then it is not served.
- F3c: Given an address under the static path that does not exist, when it is read, then the answer is 404.
- F4a: Given the page and its files, when their text is read, then "test-staff-token", "GROQ_API_KEY", "QB-SECRET-7731" and the system prompt do not appear.

### F5 to F11 Chat
- F5a: Given the page, when it is read, then it has a message box, a send button, a message list and a typing sign, each with a name for screen readers.
- F5b: Given the page's script, when a message is sent, then it goes to `POST /chat` as JSON with the message (and the chat's ID when there is one).
- F6a: Given an empty text or only spaces, when the page decides if it can send, then it cannot.
- F6b: Given a text of 1,000 characters, then the counter is normal; with 1,001 it is a warning, and sending is still allowed.
- F7a: Given the first answer holds a chat ID, when the next message is sent, then it carries that ID.
- F7b: Given "New chat" is pressed, when the next message is sent, then it carries no ID.
- F8a: Given an answer with tools_used ["get_order", "get_order"], when it is shown, then two labels show, in that order; with an empty list, none.
- F9a: Given a reply "<img src=x onerror=alert(1)>", when it is shown, then it appears as text and no element is made from it.
- F10a: Given the refusal reply, when it is shown, then it looks like any other reply.
- F11a: Given the example messages, when one is clicked, then the box holds its text and nothing is sent.

### F12 to F17 Waiting refund and decision
- F12a: Given an answer with a pending refund QB-1003 E-401 damaged amount 6500, when it is shown, then the card has those details, "Rs 6,500" and the words that nothing is paid yet.
- F12b: Given the amount 520, then "Rs 520"; 1100 gives "Rs 1,100"; 0 gives "Rs 0".
- F13a: Given a waiting refund in the current chat, when the box state is read, then sending is off with a reason; after the decision it is on.
- F14a: Given a pending refund with eligible false, then the card shows the store's message and the approve button says "Approve anyway".
- F15a: Given no token entered, when the card is shown, then the decision buttons are off and say the staff token is needed.
- F15b: Given a reject reason of "" or only spaces, then reject is off; with "Photo does not show damage" it is on.
- F15c: Given approve is pressed once, then no request is sent and the button asks for confirmation; the second press sends `POST /approve` with decision approve.
- F16a: Given a decision answer with status reply, then the card is gone and the reply is added to the chat with its tools.
- F16b: Given a decision answer with status approval_needed, then a new card shows.
- F17a: Given a refund waiting in another chat, when it is decided from the staff list, then the reply is not added to the current chat.

### F18 to F26 Staff area and problems
- F18a: Given no token, when the staff area is opened, then the lists are locked and no staff request is sent.
- F18b: Given a token is entered, when requests are sent, then it is in the header `X-Staff-Token` only, not in any address or body.
- F18c: Given the token is entered, when the page storage and the field are read, then it is not in long-term storage, and the field is cleared and cannot be read back.
- F19a: Given a 401 answer, when it is handled, then the message is "The staff token was not accepted", the staff area is locked and the token is forgotten.
- F20a: Given 2 waiting refunds, then 2 cards show in the order given and the tab count is 2.
- F21a: Given tickets, refunds and a log summary, then their lists show every field; a ticket with no order shows a dash; the refunds list shows the total paid.
- F22a: Given empty lists, then each shows its "nothing yet" words.
- F23a: Given the page is hidden, when the timer fires, then no staff request is sent; when it is visible and unlocked, it is.
- F24a: Given a 409 answer for a chat with two waiting refunds, then both show and the message says to use the terminal.
- F25a: Given the answers 401, 404, 409, 422, 500 and no connection, when each is turned into a message, then each is a short sentence and none shows raw JSON.
- F26a: Given the health answer is not 200 or fails, then the header says the service is not reachable.

### F27 to F30 Look and use
- F27a: Given the page, then it has a theme switch, and the theme is the only thing kept in long-term storage.
- F28a: Given a narrow screen of 375 px, when the page is opened in a real browser, then nothing scrolls sideways and the chat and staff area are both reachable. (checked by hand)
- F29a: Given the page, then every button and field has a text name; the live region for replies exists; a rule for reduced motion exists in the style.
- F29b: Given the keyboard only, when the page is used in a real browser, then a message can be sent, a refund approved and the tabs changed. (checked by hand)
- F30a: Given the page, when its text is read, then it holds the store's name and says it is a staff tool.

## 5. Edge cases
- A page that is reloaded while a refund waits: the chat's memory in the browser is gone, but the Approvals list shows the refund and staff can still decide it (F17).
- Two browser tabs open: a message to a chat that waits gets 409; the page then shows the waiting refund (F13, F25).
- The service restarts: chats are lost (feature 05). A decision for a chat the service does not know gets 404 and the page says so (F25).
- A very long reply or a reply with many lines wraps inside the bubble and never makes the page wider.
- The staff token is wrong while a refund waits: nothing is decided, the refund stays on the list (F19, B17).
- A reply with personal data: the service already hides it (G7); the page shows what it gets.
- Pressing Approve twice quickly: the second press is the confirmation, and after it the button is off until the answer comes, so only one request is sent (B7 is the backstop).

## 6. Not included
- Logging in, several users or roles. One shared staff token only (feature 05).
- Chat history after a reload, a list of chats, or reading log lines on the page (not in the service).
- Deciding several waiting refunds of one chat (not in the service, B10); the page only says to use the terminal.
- Sending a customer message through WhatsApp or SMS, file or photo upload, voice.
- Streaming the reply word by word (the reply is sent complete, R27).
- Deployment, HTTPS, and a separate website for the page.
- Translating the page itself. Staff text is English; the copilot answers in the customer's language.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Which kind of page? | **Our decision:** one page served by the backend service at `/`, plain HTML, CSS and JavaScript, no build step and no new package. Same address as the service, so no CORS (feature 05, section 6). |
| Where is the staff token kept? | **Our decision:** typed by staff, kept only while the browser tab is open (session storage), sent only in the header, never shown again (F18). Reason: a shared computer must not leak it. |
| Can the page decide several refunds of one chat? | **Our decision:** no, the service refuses (B10). The page shows them and says to use the terminal. Changing the service is a new feature. |
| What if the amount in the AI's words differs from the card? | **Our decision:** the card always shows the service's number (G8, B3d). |
| Does the page need internet? | **Our decision:** no. Nothing is loaded from other sites (F2). |
| Do customers use this page? | **Our decision (to check):** no. It is a staff tool in which staff type what the customer wrote. A customer page would need its own spec (no staff area, no token field). |
| Must the example messages be in the page? | **Our decision (to check):** yes, a few, so a demo works without typing. They only fill the box (F11). |

## 8. Change log
- v1 (2026-12-21): first version
- v2 (2026-12-21): checked in a real browser; F10a test narrowed to the script's real intent (no branch on the refusal text), because "Blocked messages" is the legitimate name of a log count (F21)
