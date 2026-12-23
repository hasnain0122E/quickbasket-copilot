# Spec: Customer web chat

- Feature: 07 Customer web chat (W1 to W8)
- Status: Done

> A spec says WHAT and WHY. The page uses the backend addresses of TECH-REQUIREMENTS-PHASE-2.md, section 4. No new address for data is added.

## 1. Goal
A customer opens our website, logs in, chats with the assistant and sees their tickets, on a computer or a phone.

## 2. User stories
- As a customer, I want to ask a question and see where the answer comes from.
- As a customer, I want to reach a person with one button.
- As a customer, I want to see what your team answered on my ticket.
- As the store owner, I want no key or secret in the page.

## 3. Rules
### Log in and log out
- W1: The login screen asks for the customer ID and the last 4 digits of the phone number. A failed login shows a clear message.
- W7: "Log out" ends the session in the backend and removes everything of this customer from the page.

### Chat
- W2: The chat screen has the conversation, a message box and a Send button. While the assistant works, Send is off and "typing…" shows.
- W3: Under each answer, its sources are shown.
- W4: When a ticket is made or found, the chat shows its number and status.
- W6: "Talk to a person" hands the chat to our team with the reason `asked_for_human`. The ticket holds the customer's last messages, so staff can see what it is about.
- W7: "New chat" starts a fresh chat. The assistant remembers nothing of the old one.

### My tickets
- W5: "My tickets" lists the customer's tickets with number, status, summary, order and staff reply.

### Safety and screens
- W8: The page has no key or secret, talks only to our backend, and works on a phone-sized screen.

## 4. Acceptance criteria
How each is checked: **(T)** automatic test, **(H)** by hand in a real browser.

### Log in and log out
- W1-a (H): Given C-101 and 4567, then the chat opens and greets the customer by name.
- W1-b (T, H): Given a wrong ID or wrong digits, then "Wrong customer ID or digits." shows, and the typed ID stays in the box.
- W1-c (T): Given an empty ID, or digits that are not exactly 4 digits, then the page says so and sends nothing.
- W7-a (H): Given a log out, then the login screen shows, the token no longer works, and no message or ticket is left on the page or in the browser's storage.
- W7-b (T, H): Given a token that no longer works (401), then the login screen shows with "Please log in again."

### Chat
- W2-a (T, H): Given a message was sent, then Send, New chat and "Talk to a person" are off and "typing…" shows until the answer comes.
- W2-b (T): Given an empty message, then it cannot be sent. Over 1,000 characters, a warning shows (G1).
- W2-c (H): Enter sends, Shift+Enter makes a new line.
- W2-d (T, H): Given no connection, or an error of the backend, then a short sentence shows, the message goes back into the box, and the page keeps working.
- W2-e (T): Given a 429 answer, then the polite text of the backend shows (used from Feature 8 on).
- W3-a (T): Given an answer that names its source, then that source shows as "Source".
- W3-b (T): Given sources that the answer does not name, then they show as "Help pages checked".
- W3-c (T): Given an answer without sources, then nothing shows under it.
- W4-a (T, H): Given an answer with a ticket, then a card with its number and status shows under it.
- W6-a (T): Given "Talk to a person", then the page sends a message that the backend reads as `asked_for_human`.
- W6-b (T): Given a chat with earlier messages and then a request for a person, then the ticket's chat summary has the customer's last 5 messages, with personal data hidden.
- W6-c (T): Given the same words in another chat, then nothing of the first chat is on the ticket.
- W7-c (T, H): Given "New chat", then the conversation is empty and a new chat ID is used, which the backend accepts.
- W7-d (T, H): Given a reload of the page in the same tab, then the login and the conversation are still there.

### My tickets
- W5-a (T, H): Given tickets, then each shows number, status in plain words, summary, order and staff reply, newest first.
- W5-b (T): Given no tickets, then "You have no tickets yet." shows. Given no staff reply, then "Our team has not replied yet." shows, and for a finished ticket nothing.

### Safety and screens
- W8-a (T): Given the page files, then they have no key, no token and no internal code, and no address outside our backend.
- W8-b (T): Given the page, then its security headers allow only our own scripts, styles and connections, and no other site may show it in a frame.
- W8-c (T): Given an answer with page code such as `<img onerror=...>`, then it shows as plain text. The scripts never put text in the page as code.
- W8-d (H): Given a screen of 360 pixels wide, then nothing is cut off and nothing scrolls sideways.
- W8-e (H): Everything works with the keyboard only, and screen readers are told about new answers.
- W8-f (T): Given the backend, then `GET /` gives the page without a token, and all addresses of Feature 5 work as before.

## 5. Edge cases
- Urdu script reads from right to left, English and Roman Urdu from left to right, in the same chat.
- The assistant writes `**bold**` and `*italic*`: the page shows them as bold and italic, not as stars.
- An empty chat greets the customer and offers 4 example questions.
- An answer that comes after a log out is thrown away.
- After 15 seconds, the note says "Still working, this can take up to a minute."

## 6. Not included, and where it is
| Part | Feature |
|---|---|
| 20 messages in 10 minutes, login lock, 2 refund requests per chat | 8 |
| Streaming answers, a staff page for customer tickets, putting it online | Bonus, after Feature 8 |

## 7. Questions and client answers
| # | Question | Our proposal | Answer |
|---|---|---|---|
| 1 | Plain page or a Next.js app? Both are allowed. | A plain page, served by our own backend. No new package, no second server | Yes, approved (23 December 2026) |
| 2 | W3: `sources` holds every page the search found, also when the answer is "not found" (open point of Feature 5). | Pages named in the answer show as "Source". The others show as "Help pages checked" | Yes, approved (23 December 2026) |
| 3 | W6: there is no address for this button in the contract. | The button sends the message "I want to talk to a person", which the backend already hands over (T5) | Yes, approved (23 December 2026) |
| 4 | Where does the page keep the login? | In this browser tab only, with the conversation. Closing the tab or logging out removes it | Yes, approved (23 December 2026) |

**Result in a real browser with the real AI (23 December 2026).** Checked in Chrome without a window, at 1280 x 800 and 360 x 740, with a temporary database:
- Login: wrong digits show the message and keep the ID; the right ones greet the customer by name.
- Chat: English, Urdu script (right to left) and Roman Urdu were answered. Send, New chat and "Talk to a person" were off while waiting, and the long wait note came after 15 seconds.
- A message with page code showed as plain text and nothing ran.
- C-108's refund of Rs 12,500 gave a ticket slip. "Talk to a person" gave a ticket with the earlier messages of the chat. A staff reply from the terminal showed in "My tickets" after Refresh.
- Reload kept the login and the chat. Without internet, the message went back into the box. After a log out, nothing was left in the tab and the old token gave 401. A dead token gave "Please log in again."
- At 360 pixels nothing was cut off or scrolled sideways, in light and dark. The tab key reaches the controls in a sensible order.
- Fixed during the check: sources that the AI writes in a shorter form or after the Urdu word "سورس" now show as "Source".
- Answers took 29 to 83 seconds with two customers at the same time (6 Groq calls a minute).
- Not checked: a real phone, a real screen reader, and other browsers than Chrome.

## 8. Change log
- v1 (23 December 2026): first version
- v2 (23 December 2026): the client asked for a creative look; see section 5 of the plan
