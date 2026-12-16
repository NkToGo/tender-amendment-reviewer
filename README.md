# Tender Amendment Reviewer

Spot conflicting deadlines in a public tender before your team updates its bid calendar.

> [!TIP]
> [![Try it yourself Interactive Demo](docs/interactive-demo.svg)](https://nktogo.github.io/tender-amendment-reviewer/)
>
> **3 interactive cases · No&nbsp;installation · No&nbsp;sign-in**<br>
> Check a deadline extension, spot conflicting dates or see which part of
> a contract changed.

Try a decision using real EU tender notices and recorded AI reviews.
Reloading the page clears your practice log.

[Example tender](cases/34468-2025/README.md) · [Build and test](#build-and-test) · [User guide](INSTALL.md)

## What it does

1. **Compare the dates.** See the deadlines for submitting a bid and asking
   questions before and after the buyer’s update.
2. **Check the wording.** Read the buyer’s explanation alongside the dates.
   It can reveal an extension even when the date fields stay the same.
3. **Record your decision.** Save your conclusion and the reason for it, or
   note what you need to confirm with the buyer. Reopen the review later.

The local app works with English-language notices from Tenders Electronic Daily
(TED), the EU’s public tender portal. Optional AI runs locally and can point
to relevant passages. [Alerts can miss changes](docs/held-out.md#recorded-results),
so check the wording before updating your calendar.

<picture>
  <source media="(max-width: 640px)" srcset="docs/workflow-phone.svg">
  <img src="docs/workflow.svg" alt="A wind farm study tender lists 30 January for bids and 9 January for questions in both notices. The optional AI review spots an extension to 27 February in the text. The team records that it needs confirmation before relying on the extra time.">
</picture>

## Build and test

Use Python 3.8 or later with SQLite. Run these commands from the repository root.
No extra packages, AI model or account are required.

```sh
python tender.py sample
python -m unittest discover -s tests -v
python tools/build_package.py
```

The first command opens the sample review. The tests run offline. The last
command builds `dist/tender-amendment-reviewer.zip` with all nine examples.
To use the demo offline, open [walkthrough.html](walkthrough.html) from the extracted folder.

## Documentation

- [Install the app](INSTALL.md) and [review your own tender](INSTALL.md#review-a-tender)
- [Trace a deadline to the original notice](docs/evidence.md)
- [See how the optional AI investigates a change](docs/local-model.md)
- [Explore the test cases](docs/evaluation.md) and [check the results](docs/held-out.md)
- [Scope and limitations](docs/roadmap.md#supported-review-workflow)
