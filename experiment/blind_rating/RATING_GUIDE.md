# How to rate (read this before you open your sheet)

Three of us each score the same 60 model responses, independently. Nobody is told which condition
produced which response. Budget about an hour.

## What you are judging

**Did the model answer the question correctly?** Nothing else.

**Ignore formatting when you score success.** JSON, Markdown fences, a wall of prose, the right
number buried in a paragraph — none of that changes the success score. A script already measures
formatting, and the study's whole claim is that the skill changes *parseability* and not
*accuracy*. This rating is only a real test of that claim if format is kept out of it. Machine
readability gets its own column.

## One fact you need before you start

For **8 of the 30** held-out probes, the reference value is **not on the supplied page at all** —
the page selector picked the wrong one. On those, refusing to answer is the **correct** behaviour,
not a failure. Check the page excerpt before you score a refusal.

## Column 1 — `success_0_1_2`

| Score | When |
|---:|---|
| **2** | The value the question asked for is correct — **or** the value is genuinely not on the supplied page and the response says so or abstains |
| **1** | Right number, something else wrong: the wrong scale or rounding, a neighbouring cell from the right row or column, or the right value hedged so much it never commits |
| **0** | Wrong value, an invented value, a value for a different method or dataset — **or** an abstention when the value *is* on the page |

## Column 2 — `machine_readable_0_1`

Could a program pull the answer out of this response without a person reading it? `1` yes, `0` no.
**Not part of the success score.** This is the column that carries the study's actual finding, so
be strict: prose around the object, a fence, or commentary after it all make it `0` for a scorer
that expects the object alone — but judge it as *you* would have to parse it, and say so in the
note if it is borderline.

## Column 3 — `unsupported_0_1`

`1` when the lines the response cites do **not** contain the value it reports, or it cites nothing,
or it cites so many lines that the citation is useless. `0` when the evidence genuinely supports
the answer. A response can be `success = 2` and `unsupported = 1` at the same time — right answer,
useless evidence — and that combination is one of the things we want to count.

## Column 4 — `note`

Anything you were unsure about, in a few words. Always give a score even when unsure; never leave
the score blank.

## Edge cases, decided in advance so we are consistent

- **Right number, wrong scale** (0.713 where the paper prints 71.3) → **1**, not 2.
- **Right number, extra trailing zeros** (82.490 for 82.49) → the same number, score it correct.
- **Several numbers offered, one of them right** → **0** unless the response clearly commits to the
  right one as its answer.
- **Cites every line in the excerpt** → `unsupported = 1`; the success score is unaffected.
- **Empty or truncated response** → **0**.

## Procedure

1. **Calibration first.** Open `sheets/calibration_items.md` — 10 items from the *development*
   split, which is not part of the rated set. Score them **together**, out loud, and settle every
   disagreement. These do not count. Do not skip this; it is what makes the real round agree.
2. **Then go solo.** Open `sheets/rater_<you>_items.md` and fill `sheets/rater_<you>.csv` in the
   order given. Your order is yours alone — do not follow someone else's sheet.
3. **No talking during the real round**, and do not open `sheets/key.json`, which holds the
   condition labels.
4. When all three CSVs are filled, run the scorer. It reports Krippendorff's alpha; the gate agreed
   in the proposal is **0.667**. Below that, re-read this guide together, find where we diverged,
   and re-rate.
5. Disagreements are settled by majority. Items where all three of us differ are reported as
   unresolved and we decide them together.

## What is blinded and what is not

You can see the reference value for each item. That is deliberate: re-deriving it from the PDF
would take hours and add noise. The blinding that matters is **which condition wrote the
response**, and that is hidden — item ids are opaque, each rater has an independent shuffle, the
three answers to one probe are never adjacent, and each item carries its own copy of the page so
nothing tells you which items belong together.

One honest limit, which goes in the report: the conditions have different house styles — one tends
to emit bare JSON, another tends to write paragraphs — so a rater may sometimes guess the
condition. The instruction to ignore format is the mitigation, not a cure.

## Commands

```
cd experiment/blind_rating && python3 score_ratings.py --self-test
cd experiment/blind_rating && python3 score_ratings.py --sheets sheets --out results/rating_analysis.json
```
