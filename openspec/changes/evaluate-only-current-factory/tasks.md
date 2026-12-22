## 1. Remove support for older revisions

- [x] 1.1 Remove the native worker route from the driver, runtime evidence and
  attempt records, and refuse revisions before the current run records.
- [x] 1.2 Remove the cutover comparison and its two options.
- [x] 1.3 Read the exported modules from the pinned tree.

## 2. Keep the evidence rules covered

- [x] 2.1 Move the matching, usage, cost and inventory tests to dispatched
  workers, and cover refused revisions and undispatched sessions.
- [x] 2.2 Update the evaluation guide.
