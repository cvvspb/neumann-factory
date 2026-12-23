# Run a worker turn in three steps

## Why

Launching a worker reaches back into the run through two callbacks while the turn is
under way. A Verifier turn compares the checkout four times: when it is reserved,
right before the process starts, when the process ends and when the return is
recorded. The two in the middle need the run, its locks and its rules inside the code
that only has to start a program and save its output.

The user agreed to three steps on 2026-12-23 ("yes for 4").

## What Changes

1. **Reserve.** Under the checkout lock, compare the checkout and the inputs, write the
   worker's opening into its own folder and save that this worker starts.
2. **Run.** Start the CLI with that opening and save its output and outcome in the
   folder. This step gets the folder, the settings and the held worker locks. It
   knows nothing else about the run and takes no callback.
3. **Settle.** Under the checkout lock, compare the checkout and the inputs again,
   validate the captured files and accept the report or record why it does not
   count. If the launcher could not do this, the next command runs the same step.

- **Removed:** the comparisons right before the process starts and right after it
  ends, and both callbacks.
- A turn whose opening cannot be written is refused before anything is reserved.

## What stays

- One Builder at a time. The worker locks are held for the whole turn, also by a worker
  that outlives its launcher.
- A Verifier report does not count if the checkout or its inputs differ from the
  reservation when the return is settled.
- A cancelled or replaced run accepts no report. A takeover does not make one stale.
- Each return is recorded once, and a lost worker's result can never count later.

## Capabilities

- `role-model-selection` gains the three steps.

## Limits

- If the checkout changes or the run ends after the reservation and before the
  process starts, the worker still runs. Settling finds the difference, so that turn
  is wasted.
- If the launcher cannot settle a finished review, for example because another
  command holds the checkout lock, the comparison waits for the next command. A change
  that was undone by then goes unnoticed. This already holds when a launcher dies.
