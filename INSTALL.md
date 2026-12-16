# Run Tender Amendment Reviewer offline

**[Open the guided walkthrough](https://nktogo.github.io/tender-amendment-reviewer/)** in a browser, or open [walkthrough.html](walkthrough.html) from the extracted folder. You can copy that file on its own. Only the external TED links need a connection.

Choose a case, read the buyer’s update and try a decision. In the third case, switch between Lots 3 and 1 to see which part of the contract the update covers. Expand the recorded AI review to see what the model found. The demo runs without a model.

JavaScript enables the exercises and the practice log. Reloading clears the log, including the example follow-ups for each lot. To keep decisions about bid or question deadlines, use the local application below.

## Run the application and keep a review history

You need Python 3.8 or later with its standard SQLite module. The portable ZIP contains the reviewer, examples and recordings. With Python installed, you need no additional packages, model, account or network connection.

1. Extract the entire ZIP into a new folder. Open a terminal in the extracted `tender-amendment-reviewer` folder, alongside `tender.py`. From a source checkout, use the repository root.
2. Use the same Python command throughout. Substitute `py -3` on Windows or `python3` on Linux if needed. If you already use Linux through WSL, you can run `wsl.exe -e python3 tender.py sample` from PowerShell. Windows and Linux normally have separate home directories and review histories.
3. Check that Python can load SQLite, then open the first sample.

```sh
python -c "import sqlite3, sys; print(sys.version, sqlite3.sqlite_version)"
python tender.py sample
```

If the first command fails, check that your chosen Python installation includes SQLite. If sample verification fails, extract a fresh copy of the complete package. Keep the scripts and examples from the same version together.

In [amendment 34468-2025](cases/34468-2025/README.md), the submission fields agree on **30 January**. The buyer's text says **27 February**. The question deadline remains **9 January**. Ask the buyer to resolve the conflict before changing the bid calendar.

## Try a decision

```sh
python tender.py sample --record
```

Enter initials, choose `1` for submission and `1` for needs confirmation. Enter a reason such as “Confirm the February extension with the buyer.” Type `y` to save. Run `python tender.py sample` again to see the entry under the evidence.

Samples use `.tender-amendment-reviewer/samples/reviews.sqlite3` under your home directory. Regular reviews use `.tender-amendment-reviewer/reviews.sqlite3`. To change either location, supply the same `--state-dir DIRECTORY` when saving and reopening. Keep the two directories separate.

## Explore the evidence

| Command | What it shows |
| --- | --- |
| `python tender.py list` | All nine sample reviews by publication pair and lot. |
| `python tender.py sample 4` | The buyer's text for lot 3. Compare with `sample 5` for lot 1 of the same amendment. |
| `python tender.py recordings` | What a reviewer saw in four recorded AI investigations. |
| `python tender.py scores` | How the original proposals and displayed findings compare with the [held-out targets](docs/held-out.md#recorded-results). Request counts refer to the recorded trial. |

The first sample uses the two published XML files. The others use [extracts](docs/evaluation.md) with the fields and text needed for review. The examples cannot establish the contents of missing attachments. Follow up on changes even when the AI shows no alert.

## Review a tender

Replace the file names and lot with your linked English-language TED notices. The original comes first. Quote paths containing spaces.

```sh
python tender.py review original.xml amendment.xml --lot LOT-0001
```

Read the English change descriptions linked to this lot alongside the date fields. Check wider changes and attachments separately. The [evidence guide](docs/evidence.md) shows how to verify the dates and wording.

### Save and reopen a decision

1. Add `--record` to the command. Enter your name or initials and select **Submission** or **Questions**.
2. Choose **Needs confirmation**, **Change confirmed** or **No change**. Record a reason or follow-up such as “Ask the buyer which submission date applies.”
3. Confirm with `y` to save. Run the original command again without `--record` to see the evidence and decision history. Each save adds a dated entry so earlier decisions remain visible.

Keep both XML files. The review matches the lot, publication numbers and SHA-256 hashes of both documents. You can rename the files. If the same publication numbers appear with different file contents, the command warns about the other version and keeps its decisions separate.

The default database is `.tender-amendment-reviewer/reviews.sqlite3` under your home directory. Use `--state-dir DIRECTORY` on both commands to choose a different location. The database holds reviewer names, reasons, decisions, UTC timestamps and source identifiers. Protect it as local business data. Reviewer names are self-reported. The command makes no calendar changes.

To upgrade, extract the new package into a fresh folder and keep the same history directory.

## Build from a source checkout

Run `python tools/build_package.py` from the repository root. It writes `dist/tender-amendment-reviewer.zip` and prints its SHA-256 digest. The builder includes only the paths in `tools/package-files.txt`. Build from a clean checkout and keep business files outside it. The build tools and test suite stay in the repository.
