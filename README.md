# BookReport

Turns a text you supply into a lore engine and a generator: give it an
instruction and some input text, and it answers with references drawn from your
source, without quoting it. No book is included.

## Status

Scope agreed. Stage 0 has had one run (`humour_test.py`, `prompts/bridge.md`).
Stage 1 is written (`python3 -m bookreport.text_in OUT_DIR scan.pdf ...`, needs
Tesseract and Poppler). On a fake scan of invented text (`tools/fake_scan.py`,
24 pages) it got 0.03% of words wrong on clean pages and 0.06% on degraded ones,
not counting quote-mark style. No real scan yet. A card
picker (code choosing a few cards per reply) is shelved until the lore engine.
Stage 2: text is split into numbered passages, cards can be drafted from them,
and `bookreport.search` finds the passages that bear on a question, using
keyword search and a local embedding model side by side. On 48 questions about
a public-domain novel the right passage was among the four returned 41 times
(31 with keywords alone); the questions were also used to choose the method, so
expect somewhat less on new ones. The quote guard is here too.

## Commands

```bash
python3 -m bookreport.text_in OUT_DIR scan1.pdf scan2.pdf
python3 -m bookreport.passages OUT_DIR/book.txt OUT_DIR --pages OUT_DIR/pages.jsonl
python3 -m bookreport.cards OUT_DIR/passages.jsonl OUT_DIR --model qwen3:8b
python3 -m bookreport.search OUT_DIR/passages.jsonl "Who hid the letters?"   # first: ollama pull qwen3-embedding:0.6b
python3 -m bookreport.quote_guard OUT_DIR/book.txt draft.txt --thread thread.txt --names names.txt
python3 -m unittest
```

## Scope

- Any source that can be turned into plain text. Fiction and history come first.
  Other kinds (how-to, dictionary) should be possible later by swapping how the
  text is split and what an entry holds.
- The input text (for example a forum thread) is supplied by the person, as text.
  Fetching it is outside this project. It is untrusted material, kept apart from
  the instruction, and the model gets no tools.
- "Training" means a build step (passages, cards, index) used by retrieval. The
  model's weights are not changed. Fine-tuning is a possible later experiment.

## Modes (chosen per source when it is built)

| | Fiction | Historical |
|---|---|---|
| New events | Allowed | Never |
| Claims about the source | Must not contradict it | Each supported by a passage |
| Link to the input | Can happen inside the story | A clearly worded comparison only |

"Accurate" means faithful to the source, which may itself be wrong or biased.
Historical drafts show the passages they rest on. The model's own background
knowledge does not count as support.

## How a draft is made

1. Build: cards for people, groups, objects and events, each with facts and
   themes, each checked by a person.
2. The model states what the input is about underneath (themes).
3. Cards with matching themes are picked, plus one or two at random.
4. The model writes several bridges; checks drop the broken ones; a person picks.

## Stages

0. Humour test: hand-written cards, a few threads, a couple of local models.
1. Text in: plain text from any source; OCR is a separate front end.
2. Lore engine, tested against questions with known answers.
3. Generator, lore check and quote guard.
4. First application (kept in its own project).
5. Release the blank-slate BookReport, demonstrated on a public-domain text.
6. Rebuild on an agent runtime and compare.

For a fair comparison both builds share the data formats, prompts, model and
test set, kept as plain files.
