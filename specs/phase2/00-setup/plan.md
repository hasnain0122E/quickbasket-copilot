# Plan: Phase 2 setup

- Spec: specs/phase2/00-setup/spec.md

## 1. Approach
`copilot/config.py` stays the only file that reads settings and makes models or clients. FastEmbed runs the embedding model on this computer. It does not know `multilingual-e5-small`, so config registers it. LangChain's own FastEmbed class is in `langchain-community`, which we never use, so config has a small class of its own. FastEmbed and Pinecone are imported only inside the functions that need them.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| pyproject.toml, uv.lock | Changed | `langchain-pinecone`, `langchain-text-splitters`, `fastembed` |
| copilot/config.py | Changed | `LocalEmbeddings`, `get_embeddings()`, `get_vector_client()`, `rag` check, Pinecone key in `secret_values()` |
| tests/fakes.py | Changed (added to) | `fake_embeddings()`, `memory_pinecone()` |
| tests/phase2/ | New | `__init__.py`, `conftest.py` (blocks outside connections), `test_setup.py` |
| .env.example, AGENTS.md, README.md | Changed | Pinecone settings, rules and commands |

## 3. Data
Model file: `onnx/model_quantized.onnx` from `Xenova/multilingual-e5-small` (118 MB instead of 470 MB), 384 numbers, mean pooling, normalized. It is kept in `~/.cache/fastembed`, or in `FASTEMBED_CACHE_PATH` when that is set, because FastEmbed's own default is a temporary folder.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `get_embeddings()` | none | `LocalEmbeddings`; `ConfigError` on a wrong setting. Loads nothing yet | P3-a to P3-c |
| `LocalEmbeddings.embed_documents` / `embed_query` | texts / text | vectors; E5 needs "passage: " and "query: " in front | P3-a, P3-c |
| `get_vector_client()` | none | `Pinecone(api_key=...)`; `ConfigError` without a key | P3-d, P3-e |
| `check_rag()` | none | 0 or 1, prints the result | P3-f, P3-g |
| `fake_embeddings()` | none | `DeterministicFakeEmbedding(size=64)` | P4-a |
| `memory_pinecone()` | none | a client with `has_index`, `create_index`, `delete_index`, `Index` | P4-b, P4-c |

## 5. Screens
None. Terminal only: `uv run python -m copilot.config rag`.

## 6. Test plan
One test per criterion in `tests/phase2/test_setup.py`, named after its ID, such as `test_P3a_...`. No test loads the real model or calls Pinecone.

## 7. Risks
- The fake database could differ from the real one. It is used through LangChain's real `PineconeVectorStore`, and Feature 4 runs the real one in its evals.
- E5 scores are high even for unrelated texts: in a first try "Do you have a shop in Lahore?" scored 0.85 against a delivery text, and good answers scored 0.85 to 0.89. So `MIN_SCORE=0.6` will never say "not found". Feature 4 must tune it with the evals, and a cutoff alone may not be enough.
- A new Pinecone index needs a moment before new data can be searched. Feature 4 must wait for it.
