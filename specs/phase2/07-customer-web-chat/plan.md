# Plan: Customer web chat

- Spec: specs/phase2/07-customer-web-chat/spec.md

## 1. Approach
A plain HTML, CSS and JavaScript page in `web/`, served by the customer backend at `http://localhost:8000/`. Same idea as the Phase 1 staff page: every decision is a small function in `logic.js`, which Node can test, and `app.js` only connects it to the screen. The two pages share no files, so a change to one cannot break the other.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| web/index.html | New | Login screen, chat screen, "My tickets" |
| web/styles.css | New | Look, light and dark, phone sizes |
| web/logic.js | New | Pure functions, no page and no network |
| web/app.js | New | Screen, backend calls, tab storage |
| web/fonts/ | New | The title font and its licence |
| copilot/api.py | Changed | Serves the page at `/` and its files at `/static`, with security headers; gives the handover the customer's last messages |
| copilot/customer_agent.py | Changed, small | One function that returns the customer's last messages of a chat |
| tests/phase2/test_web_chat.py | New | Serving, headers, safety, structure, W6 |
| tests/phase2/test_web_chat_logic.py, tests/phase2/js/run_logic.js | New | Runs `logic.js` with Node |
| README.md, AGENTS.md | Changed | How to open the page |

No new package and no new setting.

## 3. Data
Only in the tab's `sessionStorage`: token, customer ID, name, chat ID and the messages on the screen. Removed on log out and on a 401. Nothing in `localStorage`, no cookies.

## 4. Functions
| Function in logic.js | Rules |
|---|---|
| `loginProblem(customerId, last4)` | W1-c |
| `errorText(status, detail)`: one short sentence for each failure | W1-b, W2-d, W2-e |
| `canSend(text, busy)`, `countState(length)` | W2-a, W2-b |
| `newChatId(randomBytes)`: only letters, digits and dashes | W7-c |
| `sourceGroups(reply, sources)`: named and checked pages | W3 |
| `replyParts(text)`: pieces of plain, bold and italic text | Edge case, W8-c |
| `ticketView(ticket)`, `sortTickets(tickets)`, `statusText(status)` | W4, W5 |
| `readSaved(text)`: the saved tab data, or nothing when it is broken | W7-d |
| `PERSON_MESSAGE` | W6-a |

- **All text goes in with `textContent`,** never as page code (W8-c).
- **Security headers** as on the staff page: only our own scripts, styles and connections, no frames.
- **W6-b:** before the assistant runs, the backend reads the customer's earlier messages of this chat from the assistant's memory and puts the last 5 on the ticket. Today a ticket made from words holds only the last message.

## 5. Screens
1. **Login:** name of the store, two boxes, "Log in", a place for the error.
2. **Chat:** top bar with the customer's name, "My tickets" and "Log out"; the conversation; "Talk to a person" and "New chat"; message box, counter and Send.
3. **My tickets:** a list of cards and a Refresh button; on a phone it takes the whole screen.

**The look (the client asked for a creative design):** a Karachi kiryana shop.
- The login is the closed shutter of the shop, with the form as a sign on it. After the login the shutter rolls up and the chat is behind it. This is the only big animation, and it is off when the system asks for less motion.
- A striped awning is at the top. Tickets are paper slips (parchi) with a stamped status. Sources are shelf price tags. A shopkeeper's scale moves while the assistant works.
- Colours: pistachio wall, bottle green, chilli red and mango. In dark mode the shop is open at night.
- Font for titles and buttons: Baloo Bhaijaan 2 (free, OFL licence), which also has Urdu letters. The files are in `web/fonts/` and come from our own backend. All drawings are our own SVG.

## 6. Test plan
- One automatic test per criterion marked (T), named after its ID. Node tests skip with a reason when Node is missing. GitHub's test computer has Node.
- `app.js` has no automatic test: it is checked by hand in a real browser, with every criterion marked (H), once at computer size and once at 360 pixels.
- The check by hand uses the real AI (about 5 questions) and a temporary database.

## 7. Risks
- **Slow answers.** An answer takes 20 to 50 seconds because of our limit of 6 Groq calls a minute. The page shows that it is working, but it cannot make it faster.
- **A restart of the backend** logs everyone out and the assistant forgets the chats. The page then asks to log in again.
- **Do not put it online before Feature 8:** nothing stops someone from guessing the 4 digits until then.
