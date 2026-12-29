# Quiz Figure Fairness

Before publishing a picture-based quiz, check that the figure provides the information students need without putting the answer in its filename, caption, or alt text. This is a small local checker for instructors and quiz authors using **Canvas Classic-style QTI 1.x ZIP exports**.

```sh
python3 quiz_figure_fairness.py /path/to/export.zip
python3 quiz_figure_fairness.py /path/to/export.zip --json
```

Python 3.9+; standard library only. No installation, account, or network is needed. The tool reads XML in the ZIP without extracting it, does not load external images, does not change the export, and does not print the correct answer or source figure text. Reports still contain member paths and question IDs, so keep real reports private.

## Review findings

- `review-alt`: a prompt-side figure lacks nonblank alt text and isn't explicitly marked decorative. Verify it has a meaningful alternative in context; a nearby equivalent or intentionally decorative image may make this warning unnecessary.
- `review-answer-phrase`: the recognized correct answer appears verbatim after normalization in a prompt-side image's filename, `alt`, `title`, `aria-label`, or enclosing HTML `figcaption`. Review whether it gives away the inference or is a legitimate data label.

The summary shows how many figure-bearing items had a recognized answer key. On unsupported scoring the tool still checks alt text, but it does not guess the answer. Scope is HTML images in direct prompt materials and QTI `matimage`; answer-option figures, feedback, New Quizzes, QTI 2/3, CSS, inline SVG, external captions, and complex scoring are out of scope. Short or yes/no answer choices may be skipped to avoid noisy matches. It neither interprets images nor evaluates the educational quality of descriptions, verifies a correct answer is factual, or certifies accessibility. Test in your real LMS with the tools and settings students use.

By default, review findings exit 0; `--strict` exits 1 with findings. Invalid/unsupported packages exit 2. The ZIP must be at most 128 MiB and contain at most 5,000 entries, at most 10,000 QTI questions, and UTF-8 XML limited to 4 MiB per member and 24 MiB total. XML DTD and entity declarations are not accepted.

## Try the original demo

```sh
python3 examples/make_demo.py demo.zip
python3 quiz_figure_fairness.py demo.zip
python3 -m unittest discover -s tests -v
```

The demo is a synthetic QTI fixture with generated vector art, not a Canvas-exported production bank. It contains four items, and the checker reports four review findings (three answer-phrase hints and one missing alt). The generator will not overwrite an existing ZIP. Only synthetic fixtures have been tested so far; privately running it on an authentic export is the next compatibility check. Do not submit private assessments or answer keys in issues.

## Why this exists

- [Idaho State’s Canvas quiz image guide](https://tigertracks.isu.edu/TDClient/1950/Portal/KB/Article/169556/Using-Images-in-Quiz-Questions-in-ISU-Canvas) recommends neutral filenames and alt that does not reveal answers.
- [UW Extension’s accessible quiz guidance](https://id.uwex.edu/instructional-resources/tip-sheets/accessible-quizzes/) explains how to give access to necessary visual information without answering the question.
- [UW–Madison’s comparison of Canvas checkers](https://kb.wisc.edu/helpdesk/page.php?id=158672) documents quiz-question coverage gaps in course-level scanners.

MIT licensed. Not affiliated with Canvas or Instructure.
