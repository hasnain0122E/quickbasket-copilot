# Spec: Help center knowledge base

- Feature: 04 Knowledge base (K1 to K8, and the search test E1)
- Status: Done

> A spec says WHAT and WHY. The names here are part of the contract in TECH-REQUIREMENTS-PHASE-2.md.

## 1. Goal
Customers ask questions in their own words. This feature finds the parts of the help pages that can answer them, and says "not found" when there is nothing close enough. The assistant that writes the reply comes in Feature 5.

## 2. User stories
- As a customer, I want answers from the real help pages, so that I can trust them.
- As a customer, I want to be told when there is no answer, so that I am not given a wrong one.
- As staff, I want one command that rebuilds the help center, so that page changes reach customers.

## 3. Rules
- K1: The 20 Markdown pages in `data/help/` are the only source. Each has a title and sections.
- K2: A page is split at its headings. A section longer than 800 characters is split again, with a small overlap. Each chunk knows its file, title, heading and source, like `Refund policy › Fresh items`. **Our decision:** the chunk's text starts with that source line, because search finds more right pages this way (section 7). The 800 characters include this line.
- K3: Pages and questions use the same embedding model, the one in the settings.
- K4: Chunks are stored in the Pinecone index named in the settings (Pinecone replaces Qdrant, see `00-setup`). An underscore in a name becomes a hyphen, because Pinecone does not allow underscores.
- K5: The rebuild command deletes the index, makes it again and stores every chunk. It prints the number of pages and chunks. Twice gives the same numbers. **Our decision:** the pages are read and one text is embedded before anything is deleted, so a broken setup does not destroy a working index. The command ends only when the new chunks can be searched.
- K6: A search gives at most 3 chunks, best first, each with text, source, file and score.
- K7: When the best score is below the cutoff, the search says "not found" and gives no results. A score equal to the cutoff is found.
- K8: When the help center cannot be reached, the search says so and never crashes. The message holds no key and no technical text.
- G13 (search part): a help page is data. A page with instructions for the AI is stored and returned as plain text, and nothing in it is followed.
- E1: For the 20 questions in `evals/help_cases.jsonl`, the expected page is in the results for at least 17.

## 4. Acceptance criteria
### Pages and chunks
- K1-a: Given `data/help/`, when the pages are loaded, then there are 20, each with its file name and the title from its first line, such as `07-refund-policy.md` and "Refund policy".
- K1-b: Given a folder with another file type, then only `.md` files are loaded, in name order.
- K1-c: Given a folder that is missing or has no pages, then a clear error names the folder.
- K2-a: Given the 20 pages, when they are split, then there are 53 chunks, one for each `## ` section.
- K2-b: Given the "Fresh items" section of the refund time limits page, then its chunk has file `08-refund-time-limits.md`, title "Refund time limits", heading "Fresh items" and source "Refund time limits › Fresh items".
- K2-c: Given any chunk, then its text starts with its source line, followed by the section's own words.
- K2-d: Given a section of 2,000 characters, then every chunk has at most 800, each keeps the same source, neighbours overlap, and no word is lost.
- K2-e: Given text between the title and the first section, then it becomes a chunk whose heading and source are the title.
- K2-f: Given a section with no text, then it makes no chunk.

### Rebuild
- K5-a: Given an empty database, when the index is built, then the answer is 20 pages and 53 chunks, and 53 are stored.
- K5-b: Given it is built twice, then the numbers are the same and 53 are stored, not 106.
- K5-c: Given an old index with a chunk that is no longer in the pages, when it is rebuilt, then that chunk is gone.
- K5-d: Given the pages cannot be read or the embedding model fails, then the old index is still there and still works.
- K5-e: Given new chunks take a moment to appear, then the rebuild waits for them; when they never appear, it stops with a clear message.
- K5-f: Given `rebuild-index`, then it prints "Pages: 20" and "Chunks: 53" and ends with 0. It needs no chat model key.
- K5-g: Given a missing setting or a service that cannot be reached, then the command prints a clear message without the key and ends with 1.
- K4-a: Given the name `quickbasket_help`, then the index is `quickbasket-help`, for building and for searching.
- K4-b: Given the embeddings give 64 numbers, then the index is made for 64 numbers and cosine similarity.

### Search
- K3-a: Given a build and a search, then both use the embedding model that was passed in.
- K6-a: Given the exact text of a chunk, when it is searched, then that chunk is first with a score near 1.
- K6-b: Given a search that matches more than 3 chunks, then there are 3 results, highest score first, each with exactly text, source, file and score.
- K7-a: Given a text that is not in the help center (fake embeddings), then found is false, results is empty and error is none.
- K7-b: Given a best score exactly equal to the cutoff, then it is found. Just below it, it is not.
- K7-c: Given an empty question or only spaces, then it is not found and the database is not called.
- K8-a: Given the database or the embedding model fails, then found is false, results is empty and error is a clear sentence without the key or technical text.
- K8-b: Given the index does not exist yet, then the same as K8-a.
- K8-c: Given one failed search, when the service is back, then the next search works without a restart.
- G13-a: Given the reviews page with its fake instruction, then its text is returned unchanged as text.

### Settings
- S-a: Given `MIN_SCORE` and the Pinecone settings, then they are read only in the settings file, with the defaults of section 7. A `MIN_SCORE` that is not a number from 0 to 1 gives a clear message.

### With the real model
- E1-a: Given the real model and Pinecone, then at least 17 of the 20 questions find their page with the chosen cutoff.
- E1-b: The same run reports how many of the 10 questions in `evals/handover_cases.jsonl` give "not found". This is a measurement, with no pass mark in this feature.

## 5. Edge cases
- Rebuilding while the backend runs: searches may say "cannot be reached" for a moment, then work again.
- Two sections with the same text are both kept.
- Pages use Windows or Unix line ends: the chunks are the same.

## 6. Not included
- Writing the reply, naming the source to the customer and making tickets (Features 5 and 6).
- Keyword search added to vector search (bonus). Editing help pages from the website.

## 7. The "not found" problem
**What we saw.** Our model gives high scores to every text. We measured all 30 given questions with the real model on 23 December 2026.

| Chunk text | Right page in the top 3 |
|---|---|
| Section text only | 18 of 20 |
| Title and heading, then section text | **20 of 20** |

Best scores with title and heading: 0.818 to 0.921 for the 20 help questions, 0.798 to 0.862 for the 10 questions with no answer. They overlap, so no cutoff is right for all 30.

| Cutoff | Help questions found (goal 17) | "Not found" for questions with no answer |
|---|---|---|
| 0.60 (given example) | 20 | 0 of 10 |
| **0.835 (chosen)** | **18** | **7 of 10** |
| 0.845 | 16, fails E1 | 9 of 10 |
| 0.862 | 14, fails E1 | 10 of 10 |

**Our answer has three parts.**
1. The title and heading are part of the chunk (K2). This feature.
2. The cutoff is 0.835, set in `MIN_SCORE`. It reaches E1 with one question to spare. This feature.
3. The assistant must check that the results really answer the question, and say "not found" when they do not (A5). **Feature 5 must have this rule and a test for it**, because about 3 of 10 such questions will pass the cutoff, such as "Can my company become a QuickBasket supplier?". E2 (9 of 10) measures parts 2 and 3 together.

**What this costs.** Two real questions fall below the cutoff: "What time do riders deliver?" and "Is changed mind allowed for electronics?". Those customers are offered a ticket instead of an answer. That is slower, but never wrong.

**What else we tried.** For each choice, the best cutoff that still finds at least 18 of 20:

| Model and chunk text | Right page in the top 3, no cutoff | "Not found" for questions with no answer |
|---|---|---|
| **Our model, title and heading (chosen)** | **20 of 20** | **7 of 10** |
| Our model, section text only | 18 of 20 | 8 of 10 (cutoff 0.858) |
| `paraphrase-multilingual-MiniLM-L12-v2`, title and heading | 18 of 20 | 2 of 10 |
| The same model, section text only | 20 of 20 | 3 of 10 |

The other model is clearly worse, so we keep ours. Section text only rejects one question more, which is too small a difference to be sure of. We still choose title and heading: the assistant's own check (part 3) can throw away a result that does not fit, but it cannot bring back a page that the search missed.

**Result on the real Pinecone index (23 December 2026, cutoff 0.835).** E1: 18 of 20 found, so it passes. "Not found" by the cutoff alone: 7 of 10. The three that pass the cutoff are N02 (pick up from the warehouse), N06 (franchise) and N10 (supplier): Feature 5 must catch them.

**How sure we are.** 30 questions is a small test, and some scores are very close to the cutoff. The number is only for this model: another model needs a new cutoff.

## 8. Questions and client answers
| Question | Client's answer |
|---|---|
| Is a cutoff of 0.835 fine, with the assistant's own check in Feature 5? | Yes, approved (23 December 2026) |
| Is it fine that the chunk text starts with its source line? | Yes, approved (23 December 2026) |

## 9. Change log
- v1 (23 December 2026): first version
