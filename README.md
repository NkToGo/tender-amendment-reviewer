# Tender Amendment Reviewer

Spot conflicting deadlines in a public tender before your team updates its bid calendar.

> [!TIP]
> [![Try it yourself Interactive Demo](docs/interactive-demo.svg)](https://nktogo.github.io/tender-amendment-reviewer/)
>
> **Real tender · No&nbsp;installation · No&nbsp;sign-in**<br>
> The deadline field says **30 January**. The buyer’s note says **27 February**.
> Which date would you use?

The demo uses a published EU tender and recorded AI results. Try a decision in
your browser. Reloading clears it.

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
