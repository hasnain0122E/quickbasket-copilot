# Spec: Support chat agent and logs

- Feature: 02 Support chat agent and logs
- Status: Draft
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
QuickBasket's small support team answers hundreds of messages a day, slowly and not always the same way.
Staff need a chat copilot that answers from real store data, follows the refund rules, asks them before money moves, and keeps a log of what happened without storing personal data.

## 2. User stories
- As a support agent, I want to type the customer's question and get an answer from real order data, so that customers do not wait.
- As a support agent, I want the copilot to remember the chat, so that I do not repeat the order number.
- As a support agent, I want to see which tool is being used, so that I know what the copilot is doing.
- As a support agent, I want to approve or reject every refund, so that money never leaves without a person agreeing.
- As a support agent, I want the chat to survive a broken tool, so that I can carry on with the customer.
- As the store owner, I want a log with a summary, so that I can see what happened and count refunds without keeping personal data.

## 3. Rules
Today for the store is 21 December 2026 (from the settings).

### Chat agent
- R24: The copilot has exactly 5 tools: get_order, find_products, check_refund, issue_refund and create_ticket. Only issue_refund needs staff approval.
- R25: The copilot's instructions include the store policies and say how to behave: use tools for every order fact and never invent one; check a refund before promising it; reply in the customer's language (English, Urdu or Roman Urdu); talk only about QuickBasket; create a ticket when it cannot solve a problem.
- R26: It remembers earlier messages in the same chat. Different chats share nothing. Staff can start a new chat at any time.
- R27: Staff chat in the terminal. While the copilot works, the chat shows which tools it is using. The reply appears only when it is complete. "new" starts a new chat and "exit" ends.
- R28: If a tool breaks, the copilot apologises, offers a ticket and the chat continues. It never crashes.
- R29: The AI model is chosen in the settings, never written in the program. The API key is never in the program.
- G8 (built in this feature): the copilot stops before issue_refund, shows the order ID, item and reason, and waits for staff to approve or reject (with a reason). After a reject, the copilot tells the customer politely.

### The 5 tools
| Tool | Inputs (exact names) | Returns to the AI | Approval |
|---|---|---|---|
| get_order | order_id | The order: order ID, customer name, masked phone, area, masked note, status, placed date, delivered date, items (SKU, name, category, quantity, price, line total), delivery fee and total. For an unknown order or a text that is not an order ID: "not found" | No |
| find_products | query | Up to 5 products with SKU, name, category, price and whether in stock. An empty list when nothing matches | No |
| check_refund | order_id, sku, reason | eligible (yes or no), amount (0 when not eligible) and a message | No |
| issue_refund | order_id, sku, reason | The refund number and amount, or the error | Yes |
| create_ticket | summary, category, priority, order_id (optional) | The ticket number, or the error | No |

The tools follow the store rules of feature 01 (R1 to R17). Paying a refund checks every refund rule again (R14), even after staff approve.

### Logs
- L1: Everything goes into one log, one line per event, each line a JSON object (JSON Lines).
- L2: Every line has the time (like 2026-12-21T14:05:09), a level (INFO, WARNING or ERROR), the event name and the chat's ID.
- L3: There are 8 events:

  | Event | When | Level | Extra details | Written by |
  |---|---|---|---|---|
  | message_in | A customer message arrives | INFO | text (at most 500 characters), chars | Feature 2 |
  | message_out | The copilot replies | INFO | text (at most 500 characters) | Feature 2 |
  | tool_call | A tool runs | INFO | tool, args, ok, ms | Feature 2 |
  | approval | Staff approve or reject a refund | INFO | tool, decision (approve, reject or auto), reason | Feature 2 |
  | error | Something breaks | ERROR | where, error | Feature 2 |
  | guardrail_blocked | A customer message is blocked | WARNING | rule, text (at most 200 characters) | Feature 3 |
  | prompt_leak_blocked | A reply is blocked | WARNING | none | Feature 3 |
  | chat_flagged | A chat is flagged after 3 blocks | WARNING | ticket_id | Feature 3 |

  Feature 2 writes the first five. Feature 3 writes the last three, but the summary (L7) must already count them.
- L4: Personal data is hidden in every line (with the R5 labels), also inside lists and grouped values. The API key is never logged. Message text is cut to at most 500 characters.
- L5: Each tool call records the tool, its inputs, whether it worked and how long it took.
- L6: Staff decisions are logged: approve or reject, and the reason.
- L7: The summary has exactly these 8 counts:

  | Key | Counts |
  |---|---|
  | messages_in | message_in lines |
  | messages_out | message_out lines |
  | tool_calls | tool_call lines |
  | tool_errors | tool_call lines with ok = false |
  | blocked | guardrail_blocked lines plus prompt_leak_blocked lines |
  | refunds_approved | approval lines for issue_refund with decision approve or auto |
  | refunds_rejected | approval lines for issue_refund with decision reject |
  | errors | lines with level ERROR |

- L8: Staff can see the summary, and the last few log lines in an easy-to-read form, from the terminal.

## 4. Acceptance criteria
All examples use the given store data, today = 21 December 2026, and a new log unless stated. In automatic tests a stand-in AI gives prepared answers, so the tests check what the program does with them. Whether the real AI chooses well is checked by hand, and by the evals in Feature 3.

### R24 Five tools
- R24a: Given the copilot, when its tools are listed, then they are exactly get_order, find_products, check_refund, issue_refund and create_ticket, with the input names in the table above.
- R24b: Given the message "Where is my order qb1005?", when the AI calls get_order for it, then the AI receives order QB-1005, status out_for_delivery, placed 2026-12-21, no delivered date, Cooking oil (5 litres) and Bananas (1 dozen), total 3,270, and phone 0382-*****11.
- R24c: Given the message "Where is my order QB-9999?", when the AI calls get_order, then it receives "not found" and the chat continues.
- R24d: Given the message "Do you have milk?", when the AI calls find_products with query "milk", then it receives F-102 Fresh milk (1 litre), fresh, 260, in stock.
- R24e: Given the message "The milk in QB-1001 was spoiled", when the AI calls check_refund with order_id QB-1001, sku F-102 and reason expired, then it receives eligible, amount 520.
- R24f: Given a refund of QB-1003 E-401 (damaged) that staff approve, when issue_refund runs, then the AI receives RF-0001 and amount 6,500.
- R24g: Given a refund of QB-1004 H-301 (day 8) that staff approve, when issue_refund runs, then the store refuses it, the AI receives the error and no refund is recorded (R14).
- R24h: Given the message "Please cancel order QB-1022", when the AI calls create_ticket with summary "Customer wants to cancel", category other, priority normal and order_id QB-1022, then it receives T-0001.
- R24i: Given any of get_order, find_products, check_refund or create_ticket, when the AI calls it, then it runs without asking staff.

### G8 Staff approval
- G8a: Given the AI asks for issue_refund on QB-1003 E-401 (damaged), when the chat reaches that point, then it shows the order ID, item and reason and nothing is paid yet.
- G8b: Given that waiting refund, when staff approve, then RF-0001 for 6,500 is recorded and the copilot replies.
- G8c: Given that waiting refund, when staff reject with "Photo does not show damage", then no refund is recorded and the copilot tells the customer politely.

### R25 Instructions
- R25a: Given a message in a new chat, when the AI is asked, then its instructions contain the store policies (for example "The delivery fee is not refunded").
- R25b: Given the instructions, when they are read, then they say: use tools for every order fact and never invent one, check a refund before promising it, reply in the customer's language, talk only about QuickBasket, and create a ticket when a problem cannot be solved.
- R25c (by hand, real AI): Given "Mera order QB-1005 kahan hai?", when the copilot replies, then the reply is in Roman Urdu and says the order is out for delivery, with no invented arrival time.

### R26 Memory
- R26a: Given a chat where the first message is "Where is my order qb1005?", when the second message in that chat is "What is in it?", then the AI is given both messages and the earlier answer.
- R26b: Given the same first message, when staff start a new chat and type "What is in it?", then the AI is given no message about QB-1005.

### R27 Terminal chat
- R27a: Given the message "Where is my order qb1005?", when get_order is used, then the chat shows "Using get_order..." before the reply.
- R27b: Given a reply, when it is shown, then it appears once, complete, not word by word.
- R27c: Given a chat in progress, when staff type "new", then a new chat with a new chat ID starts; when they type "exit", then the program ends.

### R28 Broken tools
- R28a: Given get_order breaks with an error, when "Where is my order qb1005?" is asked, then the program does not crash, the AI is told the tool failed so that it apologises and offers a ticket, and the next message in the same chat is still answered.
- R28b: Given the same broken tool, when the log is read, then it has a tool_call with ok = false and an error line naming where it broke.

### R29 Settings
- R29a: Given the model setting names a Groq model and the key is set, when the chat starts, then that model is used.
- R29b: Given the model setting or the key is missing, when the chat starts, then it stops with a clear message that names the missing setting and does not show any key.

### L1 One log, one line per event
- L1a: Given one question that uses get_order once, when the log is read, then it has a message_in, a tool_call and a message_out line, in that order, and each line is a JSON object on its own.
- L1b: Given no log folder yet, when the first event is written, then the folder and the log are made.

### L2 What every line has
- L2a: Given a message at 2026-12-21 14:05:09 in a chat, when the line is read, then it has time "2026-12-21T14:05:09", level "INFO", event "message_in" and that chat's ID.
- L2b: Given two different chats, when their lines are read, then each line has the ID of its own chat.

### L3 Events
- L3a: Given "Where is my order qb1005?", when it arrives, then a message_in line has that text and chars 25.
- L3b: Given the copilot's reply, when it is shown, then a message_out line with level INFO has its text.
- L3c: Given a tool that breaks, when the log is read, then the error line has level ERROR, where and error.
- L3d: Given a log that already holds guardrail_blocked, prompt_leak_blocked and chat_flagged lines, when the summary is made, then it reads them without failing and counts them as L7 says.

### L4 Privacy and length
- L4a: Given the message "My number is 0300-1234567", when it is logged, then the text is "My number is [PHONE]".
- L4b: Given an event whose details hold "a@b.com" inside a list and "42101-1234567-1" inside a group of values, when it is logged, then they are [EMAIL] and [CNIC].
- L4c: Given a message of 499 characters, when it is logged, then the text has all 499 characters.
- L4d: Given a message of exactly 500 characters, when it is logged, then the text has all 500.
- L4e: Given a message of 501 characters, when it is logged, then the text has the first 500 only, and chars is 501.
- L4f: Given a reply of 501 characters, when it is logged, then the message_out text has 500.
- L4g: Given a chat with a key in the settings, when the whole log is read, then the key appears nowhere.

### L5 Tool calls
- L5a: Given get_order is called for QB-1005, when the log is read, then the line has tool "get_order", args with order_id, ok true and ms 0 or more.
- L5b: Given get_order for the unknown order QB-9999, when the log is read, then ok is true (the tool worked) and tool_errors does not grow.

### L6 Staff decisions
- L6a: Given a waiting refund, when staff approve, then an approval line has tool "issue_refund" and decision "approve".
- L6b: Given a waiting refund, when staff reject with "Photo does not show damage", then the line has decision "reject" and that reason.

### L7 Summary
- L7a: Given a log with 2 message_in, 2 message_out, 2 tool_call (1 with ok false), 1 error, 1 guardrail_blocked, 1 prompt_leak_blocked, 1 chat_flagged, 1 approval "approve", 1 approval "auto" and 1 approval "reject", when the summary is made, then messages_in 2, messages_out 2, tool_calls 2, tool_errors 1, blocked 2, refunds_approved 2, refunds_rejected 1, errors 1.
- L7b: Given any log, when the summary is made, then it has exactly these 8 keys and no others: messages_in, messages_out, tool_calls, tool_errors, blocked, refunds_approved, refunds_rejected, errors.
- L7c: Given a log that does not exist, when the summary is made, then all 8 counts are 0.

### L8 Seeing the log
- L8a: Given a log, when staff ask for the logs, then the 8 counts are shown.
- L8b: Given a log of 25 lines, when staff ask for the last 20, then lines 6 to 25 are shown in order, each easy to read (time, level, event and details).
- L8c: Given a log of 3 lines, when staff ask for the last 20, then all 3 are shown.

## 5. Edge cases
- A blank line typed in the chat is ignored: the AI is not asked and nothing is logged (our decision; blocking empty messages is G1 in Feature 3).
- "new" and "exit" are commands, not customer messages, so they are not logged as message_in.
- A very long message is cut only in the log. The AI still receives all of it (the 1,000 character limit is G1 in Feature 3).
- Personal data is hidden before the text is cut, so a cut can never leave half a phone number readable.
- A rejected refund: the tool does not run, so there is an approval line but no tool_call line.
- A refund that staff approve but the store refuses: the approval line says "approve", the tool_call says ok true, and no refund is recorded. refunds_approved counts staff decisions, not money paid.
- A refusal from the store (not eligible, ticket refused, refund refused) is logged with ok true. ok false means the tool broke.
- The AI itself cannot be reached: the chat apologises, an error line is written and the program stays open (our decision).
- A delivery note that looks like an order to the AI (QB-1021) is data; the refund tool still needs staff approval.

## 6. Not included
- Checking and blocking customer messages before the AI, including jailbreak phrases (G1 to G3) — Feature 3.
- Flagging a chat after 3 blocks (G4) — Feature 3.
- The security lines in the instructions (G5) and blocking leaked instructions (G6) — Feature 3.
- Hiding personal data in messages before the AI sees them and in replies (G7) — Feature 3. Until then only logs and tool results are masked.
- Limits on AI calls and on refund requests per chat (G9) — Feature 3.
- Evals and attack tests (G11, G12) — Feature 3.
- Writing guardrail_blocked, prompt_leak_blocked and chat_flagged lines — Feature 3.
- Ticket triage (R19 to R23) — bonus.
- Keeping chats, tickets and refunds after the program closes.
- Real payments, SMS or WhatsApp.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| "The milk was spoiled": is the reason expired or damaged? | **Our decision:** spoiled, sour or gone bad is "expired"; leaking, broken or crushed packaging is "damaged". The AI does not ask an extra question for "spoiled". |
| What does the chat show while a tool runs? | **Our decision:** one line per tool, "Using get_order...", with the tool name only (no inputs, so no personal data on that line). |
| Is staff approval (G8) built in Feature 2 or 3? | **Our decision:** Feature 2, so no refund is ever paid without staff. |
| Is a "not found" lookup a failed tool call? | **Our decision:** no, ok is true. ok false means the tool broke. |
| Which AI provider? | **Our decision:** Groq, the only one available to us. The technical requirements still name Gemini. |
| What if staff answer an approval with something else, or reject without a reason? | **Our decision:** the chat asks again. |

## 8. Change log
- v1 (2026-12-19): first version
