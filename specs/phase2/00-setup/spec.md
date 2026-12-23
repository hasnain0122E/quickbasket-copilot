# Spec: Phase 2 setup

- Feature: 00 Phase 2 setup (P1 to P7)
- Status: Draft

> A spec says WHAT and WHY. The names here are part of the contract in TECH-REQUIREMENTS-PHASE-2.md.

## 1. Goal
Prepare the project for the customer assistant: an embedding model, a vector database and offline test helpers. No customer feature is built here, and Phase 1 keeps working.

## 2. User stories
- As a developer, I want one command that checks the embeddings and the vector database, so that I know my setup works.
- As a developer, I want tests that need no key and no internet, so that they are free and always run.

## 3. Rules
- P1: Phase 2 has the packages it needs. `langchain-community` is never one of them.
- P2: Every new setting is in `.env.example`, with no secret value.
- P3: The settings file gives the embedding model and the vector database client. A check command prints the length of one embedding and "Pinecone OK". A missing or wrong setting gives a clear message.
- P4: The tests have fake embeddings and a vector database in memory.
- P5: The ticket database folder is never on GitHub.
- P6: The setup tests work with the Wi-Fi off.
- P7: All Phase 1 tests still pass, unchanged.
- G18 (setup part): the vector database key is never in a log.

### Changes to the given documents
| Given | This project | Why |
|---|---|---|
| Qdrant | Pinecone | Decided by the team, accepted by the lead (23 December 2026) |
| `memory_qdrant()` | `memory_pinecone()` | Follows from Pinecone |
| Local Qdrant folder when there is no address | Not possible | Pinecone is a cloud service |
| Collection `quickbasket_help` | Index `quickbasket-help` | Pinecone names cannot have an underscore |
| Gemini embeddings (768) | `multilingual-e5-small` on this computer (384) | Free, open source, no key. It is the backup named in the requirements |
| "Qdrant OK" | "Pinecone OK" | Follows from Pinecone |

## 4. Acceptance criteria
- P1-a: Given the project's packages, when they are listed, then the Phase 2 packages are there and `langchain-community` and Qdrant packages are not.
- P2-a: Given `.env.example`, when it is read, then every Phase 2 setting is there and every key and token is empty.
- P3-a: Given the settings, when embeddings are made, then a question is embedded as a question, a help page as a page, and each has 384 numbers.
- P3-b: Given an embedding model name without `fastembed:`, or no name, when embeddings are asked for, then a clear message names `EMBEDDING_MODEL`.
- P3-c: Given `EMBEDDING_DIM` that is not a whole number above 0, or is not the model's real size, then a clear message names `EMBEDDING_DIM`.
- P3-d: Given a Pinecone key, when the client is asked for, then it is made with that key and without using the network.
- P3-e: Given no Pinecone key, when the client is asked for, then a clear message names `PINECONE_API_KEY`.
- P3-f: Given a working setup, when the check runs, then it prints 384 and "Pinecone OK" and ends with 0.
- P3-g: Given a missing setting or a service that cannot be reached, when the check runs, then it prints a clear message without the key, ends with 1 and does not crash.
- P4-a: Given the fake embeddings, then the same text gives the same 64 numbers and another text gives other numbers.
- P4-b: Given the memory database used through LangChain, when the exact text of a stored page is searched, then that page is first with a score near 1 and its source is kept.
- P4-c: Given the memory database, when an index is deleted and made again, then it is empty; two databases share nothing.
- P5-a: Given `.gitignore`, then `db/` is ignored and `data/` is not.
- G18-a: Given a Pinecone key, when a log text holds it, then it is hidden.
- P7-a: Given a Phase 1 command, when it starts, then the embedding and Pinecone packages are not loaded.
- P6 and P7 are checked by running the tests: the Phase 2 tests block every outside connection.

## 5. Edge cases
- The first use downloads the model (about 118 MB) once. Later uses need no internet for embeddings.
- Phase 1 commands must not load the embedding or Pinecone packages, so they stay as fast as before.

## 6. Not included
- Reading the help pages, making the index and searching (Feature 4).
- Reading `PINECONE_INDEX`, `PINECONE_CLOUD`, `PINECONE_REGION`, `MIN_SCORE`, `DB_PATH`, `FRONTEND_ORIGIN` and `MAX_MESSAGES_PER_10_MIN`. The feature that uses each one adds it.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Which vector database? | Pinecone, accepted by the lead |
| Which embedding model? | Any free, open source model |

## 8. Change log
- v1 (23 December 2026): first version
