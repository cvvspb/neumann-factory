# Rules and their homes

This is every rule of the instruction files at 4a70133, with the places that state it
now, its one home after the change and the places that keep a short mention. The files
are rewritten from this list, and the Verifier compares them with it.

## How to read it

**Files.** Line numbers refer to 4a70133.

| Letter | File | Letter | File |
| --- | --- | --- | --- |
| C | `roles/coordinator.md` | E | `roles/explorer.md` |
| W | `workflows/change.md` | O | `roles/observer.md` |
| G | `docs/OPERATING_GUIDE.md` | AG | `AGENTS.md` |
| D | `roles/designer.md` | OS | `docs/OPENSPEC.md` |
| B | `roles/builder.md` | R | `README.md` |
| V | `roles/verifier.md` | A | `roles/architect.md` |

**Places.** `C:12-14` is a place now. `C Own` or `G Repair` is a section after the
change. The short names are in [Headings after the change](#headings-after-the-change).
`W1` to `W8` are the numbered steps of the workflow. A role letter alone, such as `V`,
means that role file.

**Mention** is a few words, with a link if the reader needs the rest. It repeats no
condition. A dash means that no other file says it.

**Marks.** *Differs* points to [Copies that differ](#copies-that-differ). *Candidate* points
to [Candidates for a later change](#candidates-for-a-later-change). This change removes
none of them, so each keeps the home shown here.

### Choices behind the homes

- **Rules that several roles need stay as a sentence in each role.** This covers skills
  (SK1 to SK3), unavailable access (DP17) and leaving run state alone (AU5). The Builder and
  Verifier get only their role in the opening, and `role-skills` wants each role to name
  its own base skills. The copies in the workflow and the guide go. Where another row
  names more than one home, each holds the part that its own reader must do.
- **The design steps have their home in the Designer role, not in the workflow.** The
  proposal's table keeps the order of steps out of roles, but `change-design` ("Give each
  Designer interview instruction one owner") gives early drafting, closure, acceptance and
  handoff to the Designer role. The workflow begins with an accepted change and points to
  the Designer in one sentence.
- **Builder, Verifier, Explorer, Architect and Observer keep their text**, apart from the
  changes named below.
- **The README holds no rule.** It tells the story of one change. Its places are listed so
  that it is brought in line, and it keeps mentions with links.
- **Links to the guide do not resolve from a run's pinned copies**, because a run saves
  `AGENTS.md`, the workflow and the role files, but no `docs/`. The start of the workflow
  therefore says that links lead to the Factory checkout (SK9).
- **Prohibitions and decisions of the user stand in a role or the workflow.** The guide
  keeps conditions that belong to one setup or recovery procedure and are useless without
  its steps: when to remove a held lock or an abandoned detached worktree (LA23), added work
  that needs its own run (LA24), the comparison of the specs folder (SL5), `repair` before
  `amend` (AM7), and what to resolve before `init` (PR10).

## Skills

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| SK1 | Coordinator, Builder and Verifier start without a base skill. | C:3, B:3, V:3, G:360-361 | C intro, B, V | – |
| SK2 | Any agent may read another skill that helps its task. | C:3, C:112, B:3, V:3, A:12, D:46, E:12-13, G:363 | C intro, B, V, A, D, E | – |
| SK3 | Report an unavailable skill and continue. If the role or assignment explicitly requires its procedure, block that step and continue other work. | C:4-6, B:4-6, V:4-6, A:12-13, D:46-48, E:13-14, W:35-36, G:368-370 | C intro, B, V, A, D, E | – |
| SK4 | A Verifier records a missing mandatory procedure as a blocking omission and withholds a pass. | V:6-7, G:369-370 | V | – |
| SK5 | In each fresh session, read the role's base skills before other work. The caller need not list them. | D:3-5, A:7-9, E:7-9, W:31-32, G:334-338 | D, A, E. G Skills for what the caller need not do. | – |
| SK6 | Base skills: Designer `grilling`. Architect `architectural-investigation` and `module-review`. Explorer `architectural-investigation` and `architectural-explanation`. | D:3-6, A:7-9, E:7-9, G:347-351, G:358 | D, A, E | – |
| SK7 | Read a conditional skill when its trigger occurs. The Designer reads `domain-modeling` when shaping terms, clarifying a domain relationship or recording an architectural decision. | D:41-44, W:32-33, G:337-338, G:358-360 | D | – |
| SK8 | The Observer starts without a base skill. | G:361 | G Skills | – |
| SK9 | Links in a role or the workflow lead to the Factory checkout, also from a consumer project. | G:342, D:7-8, A:9-10, E:10 | W intro, and D, A, E for their own skills | – |
| SK10 | Use the role, its skills and their companion files at one revision: the selected one, or the run's pinned one. | D:8-10, A:10-11, E:10-12, G:43-44, G:80, G:343-345 | D, A, E | G Skills |
| SK11 | Read them from a clean checkout at that revision or with `git -C "$FACTORY" show "$REV:skills/<path>"`. | D:9-10, A:11, E:11-12, G:343-345 | G Skills | D, A, E |
| SK12 | A fresh agent opened directly reads its role at the selected revision. A dispatched agent, or one that returns to a run, uses the run's pinned copy. | G:334-336, W:153 | G Skills | W Return |
| SK13 | Each skill is installed once under `skills/`, outside the folders that runtimes search. The lock and licence of upstream skills are beside them. | G:340-341 | G Skills | – |
| SK14 | `architectural-investigation` works alone, with a repository and a factual question, for findings without a walkthrough. | G:353-354 | G Skills | – |
| SK15 | To point a worker to a skill, give its path and the reason, and say if its procedure is mandatory. It holds for that task only. | C:112-113, W:33-34, G:363-368, G:371 | C Brief | – |
| SK16 | Carry decisions and references into handoffs. Keep skill bodies and earlier roles' prompts out of briefs. | C:113-114, W:34-35, G:371-372 | C Brief | – |

## Authority and run state

*Differs:* D1, D2.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| AU1 | The user's request defines the scope. | C:57 | C Agreement | – |
| AU2 | Source documents and reports are evidence to read. Reports are claims, and captured checks are evidence. | C:57, AG:38, G:954, B:32-34, V:94-98, O:9 | C Judge. V and O keep what they need for their own judgement (VR19, OR2). | G Workers |
| AU3 | Keep specs, decisions and lessons in the project's own documents. | C:58, G:3-4, G:658-659 | C Own | G intro |
| AU4 | Only the Coordinator changes run state, and only with the helper. | C:75-76, W:80-81, W:179, G:1028, AG:36-37 | C Own | – |
| AU5 | Other agents leave run state alone. | B:14, V:101-102, D:52-53, A:37-38, E:24 | B, V, D, A, E | – |
| AU6 | The one exception to AU4 and PR13: a damaged unfinished run that cannot be restored. Set its `phase` to `cancelled` in `run.json`, start again, and move its folder out of `.agent/runs/` before a landing. | G:712-715 | G Run | C Own |
| AU7 | Own one bounded run and one Builder at a time. | C:75, G:1035-1036 | C Own | – |
| AU8 | The Factory reports facts, and the Coordinator decides what to do next. | C:77-79, W:155-157 | C Own | – |
| AU9 | Honour binding decisions and make delegated choices within acceptance. | C:173 | C Agreement | – |
| AU10 | If a cheaper alternative appears and the agreed outcome is still worthwhile, deliver the agreement and mention the alternative at handoff. | C:173-175 | C Agreement | – |
| AU11 | If acceptance is impossible within scope, or waiting would cause substantial avoidable rework, pause the affected work. Promptly give the user the evidence, options, cost of delay and a recommendation. Continue independent work. | C:175-178, R:98-101 | C Agreement | R |
| AU12 | Commit only authorised changes. Never automatically stage, reset, clean or stash unrelated work. | C:115, G:686-687, G:1038-1039, W:87, AG:35 | C Changes | – |
| AU13 | Start directly from an actionable accepted assignment or spec. No design session is needed. | C:8, W:29, G:177-179, OS:35, R:70-76 | C intro | W intro, G Start, R |
| AU14 | Read the project instructions, the accepted requirements and the pinned workflow. Inspect the checkout first. | C:42, W:38, W:153-154 | C intro for reading, W1 for the checkout | – |
| AU15 | A checkout-wide lock serialises helper writes and is released before a worker starts. | G:1034-1035 | G Workers | – |

## Worktrees

*Differs:* D3, D4.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| WT1 | After a Designer handoff, take over the worktree at the path in the opening. Confirm the feature branch, and use the recorded target branch and base commit. | C:8-11, W:38-39, G:663-664, R:63 | W1 | – |
| WT2 | On direct entry, reuse the supplied dedicated feature worktree. Without one, create it before `start`. | C:14-18, W:39-43, G:180-182, G:438-439, G:500-502, G:664-665, OS:36-39, R:71-75 | W1 | G Start, R |
| WT3 | Its base is a recorded commit on the intended target branch that contains the exact accepted versions of the cited files. A self-contained assignment can use the current tip. | C:15-20, W:40-42, G:439-442, OS:37-39, R:72-74 | W1 | – |
| WT4 | The agreed revision of the files can precede the base. | C:20-21, W:43-44, G:442-443, OS:39 | W1 | – |
| WT5 | Leave the primary checkout's branch and local work as they are. | C:21-22, W:43, G:434-435, G:443-444, D:66, OS:39-40, R:74-75 | W1, and D for the design worktree | – |
| WT6 | Do the run's startup, integration and cleanup in the feature worktree. | C:12, C:49, C:87, W:54-55, G:507-508, G:683 | W1 | – |
| WT7 | Record the full base commit, target branch, feature branch and absolute worktree path once and use them throughout. | C:16, D:64-65, G:431-432, G:469, G:504-505 | W1, and D for the design worktree | G Worktree |
| WT8 | Use the project's usual worktree location. The Factory's default is `.worktrees/<slug>/` in the primary checkout. | D:65-66, G:429, G:446 | G Worktree | D |
| WT9 | Setting up the default: add the exact `/.worktrees/` line to the primary `.gitignore`, keep its other entries and commit that separately. | G:446-448 | G Worktree | – |
| WT10 | The commands that read the target tip and create the worktree, with `PRIMARY`, `TARGET_REF`, `BASE_COMMIT` and `CHANGE_SLUG`, a single lowercase slug of letters, digits and hyphens. | G:432-434, G:448-462 | G Worktree | – |
| WT11 | If the default is unavailable, or on direct entry not set up yet, choose an unused absolute path outside the primary checkout. | G:464-469 | G Worktree | – |
| WT12 | For parallel work, give each accepted change its own Coordinator, slug and worktree. Its base contains the project attachment. | G:500-505, R:149-151 | G Parallel | R |
| WT13 | Each worktree has its own ignored `.agent/runs/` with separate assignments and evidence. | G:5, G:508-510 | G Parallel | G intro |
| WT14 | To deliver the Factory itself, point `FACTORY` to a separate stable checkout. | G:510-512 | G Parallel | – |
| WT15 | Before the first parallel run in a project, try placement, checks, landing and cleanup once in a disposable detached worktree at the target tip. | G:514-527 | G Preflight | – |

## Choosing a project and attaching it

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| PR1 | Requires Python 3.10+, Git, macOS or Linux and an installed agent runtime. The helper uses only the standard library. | G:7-10, R:109-111 | G intro | R |
| PR2 | `FACTORY` is the absolute path of the Factory checkout. The command loads the helper from there and checks it against the selected revision. | G:14-16, G:401, R:117 | G Project | R |
| PR3 | Run commands anywhere inside the target worktree. From elsewhere, put `--project` with the checkout root before the command. | G:16-24, G:402, C:87-88, W:54-55, R:117-121 | G Project | W1, R |
| PR4 | An explicit subdirectory or a missing worktree is refused. *Candidate* RM5 | G:26-27 | G Project | – |
| PR5 | Relative paths of assignment and brief files start where the command runs. | G:27-28 | G Project | – |
| PR6 | `.agent/project.json` has a flat `documents` list and a `checks` list, each with at least one entry. | W:46-49, G:376-391 | G Attach | W1 |
| PR7 | Documents are existing files relative to the project root, outside `.agent/` and `.git/`. The helper adds root `AGENTS.md`. Name all others. | W:47-49, G:390-393 | G Attach | – |
| PR8 | Each check has a unique `id` and a nonempty `argv`. It runs at the project root with 300 seconds unless `cwd` or `timeout_seconds` says otherwise. Results record the effective settings, and defaults stay out of the file. | W:47-51, G:394-397 | G Attach | – |
| PR9 | `init` fills a missing `project_id` and `framework_ref`, keeps both when repeated and adds the `/.agent/runs/` ignore rule. You can supply both values yourself. | W:51-52, G:404-416 | G Attach | – |
| PR10 | If Git hides the configuration or already tracks run files, resolve that before you retry `init`. | G:416-417 | G Attach | – |
| PR11 | Commit the attachment on its own, separate from other work. | W:52-53, G:417-418 | G Attach | W1 |
| PR12 | Use a clean fixture when unrelated work prevents an honest committed candidate. *Candidate* RM2 | W:53-54 | W1 | – |
| PR13 | Keep the records of earlier runs intact, also when you inspect them. | G:418, G:781 | C Own | G Resume |

## Assignment and start

*Differs:* D5.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| ST1 | The original assignment states the outcome, scope, invariants, exclusions, acceptance and required checks, with the review disclosure and the user's decision if there was one. | C:33-34, C:43-44, C:76-77, W:56-57, G:655-657 | W2 | – |
| ST2 | It holds the requirements, or cites the project files and their agreed revision. | C:44-45, W:57-58, G:657-658, OS:40-42, R:65 | W2 | – |
| ST3 | Before `start`, compare the cited files with their agreed revision and resolve any difference with the user. | C:21, C:45-47, W:45, W:58-59, G:443, G:665-666, D:119, R:64 | W2 | – |
| ST4 | For a Factory delivery, cite the exact project-relative path of the active proposal. The landing finds the change by it. | C:47-48, W:59-60, G:667-668, OS:40-42 | W2 | OS |
| ST5 | Keep checklists such as `tasks.md` out of the binding inputs, so that they stay editable. | C:54, W:62, G:668-669, D:89-90, OS:32-33 | W2, and D for what is accepted | OS |
| ST6 | `start FILE [--overrides FILE]` saves the nonempty original and checks its integrity throughout delivery. | C:49-50, W:60-61, G:659-660, G:671-676 | G Run | W2 |
| ST7 | Keep the returned `run_id` to find the evidence later. | C:51, W:73, G:675, G:678 | W2 | G Run |
| ST8 | A run starts in building with a starting commit and no pinned candidate. Delivery commands use the checkout's sole active run. | C:52, W:74-76, G:679-681, R:78 | G Run | – |
| ST9 | The list of commands. | G:678-680 | G Run | – |
| ST10 | The handoff holds the saved agreement and dispatch instructions. Read it and dispatch the Builder directly. | C:53, W:75-76, G:683-684 | W3 | – |
| ST11 | The assignment of a run that replaces an earlier one names the earlier run ID. When you switch checkouts, start a new run whose assignment names the earlier run ID and the reason for switching. | W:132-133, G:1042-1043 | W2 | – |

## Role settings and launch

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| RS1 | Each role has a runtime, a concrete model ID and an effort. The shipped defaults are listed. | G:186-190 | G Settings | – |
| RS2 | With one runtime or model for every role, each role still has its own session. | G:190-191, C:225-227 | C Changes | – |
| RS3 | Explorer and Architect have their own settings, and only `roles explorer` or `roles architect` selects them. Saved runs hold the four delivery roles. | G:193-197 | G Settings | – |
| RS4 | Personal defaults are in `~/.config/neumann-factory/role-defaults.json`. A missing file is fine, an invalid one stops the launch, and a change leaves saved runs alone. | G:199-200, G:204-212 | G Settings | – |
| RS5 | The former Git setting is ignored. Move its file here. *Candidate* RM4 | G:200-202 | G Settings | – |
| RS6 | `roles` in `.agent/project.json` has the same format. Project and user entries name a runtime. A caller's file can set only a model or effort. | G:214-217, G:241, G:398-399 | G Settings | G Attach |
| RS7 | Order: caller, project, user, shipped. Fields inherit only within the chosen runtime. A caller who switches runtime gives a model and any effort that cannot be inherited. | G:219-224 | G Settings | – |
| RS8 | `roles [ROLE] [--overrides FILE]` always resolves fresh choices, for a new chat or a new run. `resume` returns the saved ones of an existing run. | C:63-65, G:219-221, G:767 | G Settings | W Return |
| RS9 | Before the chat opens, resolve a Designer, or a Coordinator for a new run, with `roles` from the project worktree. Before a new Coordinator chat for an existing run opens, take the saved `role_settings` and `framework_revision` from `resume`. | C:60-65, W:65-66, G:226-233, D:12-13, D:101-102, W:177-178, R:124-125 | G Settings for how, W Return for an existing run | D and W Background for the Coordinator they open, G Automated |
| RS10 | Put runtime, model and effort, fresh or saved as RS9 says, in the opening and apply them with the host's controls. For a Codex peer chat, pass `model` and `thinking`. If a person selects them, give them the settings before the chat starts. | D:13-16, D:125-128, G:235-239 | G Settings | D |
| RS11 | Pass the caller's original overrides file to `start --overrides`, not the output of the lookup. Keep it available until then and give its absolute path. | C:61-62, C:68-69, W:66-67, G:172-173, G:239-242, G:276-277, G:324-325, D:102-104, D:117 | G Settings | W2, D |
| RS12 | `start` resolves the current defaults and Factory revision itself and saves them with their sources. They can differ from the earlier lookup. | C:62-63, W:67-68, G:278-282 | G Settings | – |
| RS13 | `neumannFactory.versionPolicy latest` uses the local `main` of this Factory for fresh lookups and new runs, in every project and with local Git objects only. The project's pin stays for rollback. How to set and unset it. | G:42-43, G:75-77, G:246-265 | G Latest | G Explore, G Modules |
| RS14 | If the project pins an older helper after that, use a worktree at its `framework_ref`. | G:257-258, G:267-270 | G Latest | – |
| RS15 | An automated caller owns runtime launch and permissions, puts the role and task in the opening, and attaches a new project before delivery. The example command. | G:272-310 | G Automated | – |
| RS16 | The evaluation driver passes the same overrides, and its sandbox needs Codex for the delivery roles. | G:312-314 | G Automated | – |
| RS17 | An already open chat starts or resumes without a confirmation of its settings. Unknown or different settings do not stop it. | C:67-69, W:68-71, G:318-319, G:324-325 | W2 | G Open chat, W Return |
| RS18 | `start` records the chat's native identity from the runtime's variables. What is missing or ambiguous stays unknown. | C:69-70, W:69-70, G:319-323 | G Open chat | – |
| RS19 | The saved launch choices stay as they are. | C:72, G:323 | W2 | G Open chat |
| RS20 | An evaluation that compares models still needs its own observation of model and effort. | G:329-330 | G Open chat | – |

## Dispatch and workers

*Differs:* D6, D7.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| DP1 | Launch Builder and Verifier with `dispatch`. | C:85-87, W:77-78, G:683-684, G:732 | W3, W5 | – |
| DP2 | It applies the saved runtime, model and effort, sends the pinned role, agreement and assignment, and registers the report. | C:88-90, W:77-80, G:857-859 | G Workers | – |
| DP3 | It selects the Builder in building and the Verifier in verifying, also while a check fails. | C:95, G:868-869 | G Workers | – |
| DP4 | It continues a usable conversation if the settings are the same. An explicit `--role` starts a fresh one. | C:97-99, W:102, W:118, G:871-875 | G Workers | C Brief |
| DP5 | `--brief FILE` adds a focused task. | C:97-98, G:859 | G Workers | – |
| DP6 | `--model`, `--effort` and `--runtime` hold for one turn. Another runtime needs all three. The saved settings stay the default. | C:99, C:101-102, W:78-79, G:861-866 | G Workers | C Brief |
| DP7 | The Coordinator may choose other settings for a turn, for example when a model is unavailable or the task needs a stronger one. | C:99-101, G:211-212, G:970-971 | C Brief | – |
| DP8 | The Factory shows a difference between requested and observed settings and still accepts the report. | C:102-103, G:955-957 | G Workers | – |
| DP9 | The Coordinator decides if that difference matters. | C:103 | C Judge | – |
| DP10 | One `dispatch` launches at most one worker. If a continued conversation is refused or fails, the next `dispatch` starts a fresh one. Repeat any settings meant for that turn. | G:877-880 | G Workers | – |
| DP11 | What the Verifier's opening holds, and that `review.diff` covers every commit since the branch left local `main`. | C:89, C:132-133, G:882-888 | G Workers | – |
| DP12 | The three steps of a turn: reserve, run, settle. | G:890-902 | G Workers | – |
| DP13 | A review does not count if the checkout or its inputs differ when it is settled, and the next Verifier starts fresh. What the Factory does not notice. | G:904-909 | G Workers | – |
| DP14 | A Builder's return is not compared with the checkout. It does not count if the run was cancelled or replaced, a repair or amendment came meanwhile, or its opening changed. | G:909, G:911-914 | G Workers | – |
| DP15 | The runtime controls tools, permissions and file access, also for the report path. | C:90-91, G:62, G:81, G:132-133, G:916 | G Workers | G Explore, G Modules |
| DP16 | Dispatch workers only in trusted projects. | G:932 | C Send | G Workers |
| DP17 | Report unavailable access and continue independent work. | B:23-24, V:90-91, D:18-20, A:23-24, E:17-18, G:937-938 | B, V, D, A, E | – |
| DP18 | Unattended Claude Code startup uses `--permission-prompts none` and can run project and user hooks and other integrations without a trust prompt. The Factory does not turn them off. | C:91-92, G:918-919, G:932-935 | G Workers | C Send |
| DP19 | Every Claude Code session uses a subscription. How the sign-in and `CLAUDE_CODE_OAUTH_TOKEN` work, and which variables are removed. | G:920-931 | G Workers | – |
| DP20 | `TRACE_TO_LANGSMITH=false` is set, and `CLAUDE_CODE_SAFE_MODE` is kept. | G:935-937 | G Workers | – |
| DP21 | A worker has its own session identity. The dispatching Codex thread is saved as `coordinator_chat_id`. | G:940-942 | G Workers | – |
| DP22 | What an invocation's folder holds, and that its output is interpreted once and refused if altered. | G:944-951 | G Workers | – |
| DP23 | A Verifier report is JSON with `verdict`, `omissions` and `findings`. A Builder report can take any form. | V:111-114, B:30-31, G:952-954 | V, B | – |
| DP24 | Each worker writes its own report at its assigned path. | W:80, B:30, V:111, G:947, G:1029, AG:37 | B, V | – |
| DP25 | The next `dispatch`, `integrate`, `repair`, `amend` or `complete` records a worker that ended without its launcher recording it. | C:82-83, C:106-108, W:82-83, G:899-902, G:962-966 | G Interrupted | W Return |
| DP26 | `resume` shows an outstanding invocation as `running`, `finished` or `stopped`. | C:106, G:961-962 | G Interrupted | – |
| DP27 | A worker that still runs through a takeover keeps its invocation, and its report can count. | C:108-109, G:786-787 | G Resume | – |
| DP28 | An earlier Verifier pass no longer counts once a newer review is reserved. A lost or failed review does not bring it back. | C:109-110, G:787-788, G:966-967 | G Run | – |
| DP29 | A running Builder blocks initial integration and another Builder. | C:117, W:92, G:690-691, G:969-970 | W4 | G Interrupted |

## Consent to send material

*Differs:* D8.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| CO1 | The line for a batch names the reviewer from `roles verifier`, with the overrides planned for the run. For Claude Code it also names the recipient, the material and the rechecks. | W:173-175, W:186-189, A:17-18, D:105, G:113, G:118-126, R:141-143 | W Background | A, D, G Keep, R |
| CO2 | Before any dispatch, compare the recipient, batch and material with the run's saved Verifier and the proposed review. Before sending material to Claude Code, confirm that the user's consent covers the actual recipient, batch, material and rechecks. | C:34-35, C:92-93, G:917-918 | C Send | W5, G Workers |
| CO3 | Ask in the original conversation before sending if consent is missing, the recipient changed or more material is needed. | C:37-38, W:175-176 | C Send | – |
| CO4 | The approval in the original assignment covers necessary rechecks and repairs of that batch, also after a resume. | C:35-37, C:38-39, R:142-143 | C Send | – |
| CO5 | A role default or the approval of another batch is no consent. | C:40 | C Send | – |
| CO6 | Apply any separate approval of the host. Report a denial and honour it. | C:39-40 | C Send | – |

## Building and integrating

*Differs:* D1.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| IN1 | During building, run single checks and diagnostics directly. They do not count. | C:115-116, W:62-63, W:87-88, G:686 | W3 | – |
| IN2 | The Coordinator never edits the project's files during a run. The Builder makes every change to code, tests, guides and configuration, also repairs. | C:12-13, C:217-219, W:85-87, G:684-685, D:120 | C Changes | W3, D |
| IN3 | The Coordinator writes assignments, briefs, amendments and checklists, reviews the Builder's work and commits it. | C:115, C:219-220, W:87, G:686-687 | C Changes | W4 |
| IN4 | Give a problem found in review to the Builder in a brief, after `repair` if the candidate is pinned. Make no fix yourself, however small. | C:222-224 | C Changes | – |
| IN5 | One runtime for every role, or one agent asked to run the whole process, still means a separate Builder and Verifier. | C:225-227 | C Changes | – |
| IN6 | If no Builder can start or finish, tell the user what failed and what you recommend. | C:228-229 | C Changes | – |
| IN7 | `integrate` pins the clean reviewed commit and captures every configured check. | C:116-117, W:92-94, G:687-688, R:84-85 | W4 | R |
| IN8 | It adopts committed changes to guides and configuration, runs the checks as now defined and shows each configuration change. | C:118, W:94-95, G:688-690 | G Run | – |
| IN9 | Work with a failed Builder handoff can be integrated. The failure stays visible. | C:120, W:95-96, G:691 | W4 | – |
| IN10 | If no Builder report came since the last integration or the start, the change is listed under `unreported_changes`. It is not refused. What the note cannot tell. | C:234-235, W:96, G:693-697 | G Run | C Report |
| IN11 | Inspect a failed or interrupted check, including its side effects. The Coordinator may then repeat `integrate` on the same clean pin if that is safe. Repair, a review and cancelling are the other choices. | C:120-121, W:97-98, G:719-720, G:795 | W4 | – |
| IN12 | The repeat keeps the number, runs only checks that are failed, missing or altered, and keeps valid passes. | C:121-123, W:98, G:720 | G Run | – |
| IN13 | After any check runs again, a new review is needed. | C:123-124, G:729-730, V:93-95 | W5 | V |
| IN14 | What counts: the integration number, the latest execution, a sound capture and intact output. While building, nothing counts. | G:699-707 | G Run | – |
| IN15 | Altered output withdraws a result for good. What `integrate` does then. | G:722-729 | G Run | – |
| IN16 | Where a check writes and what its record holds. | G:717-719 | G Run | – |
| IN17 | The Factory records an interrupted check itself once it has stopped, and refuses while it runs. Stop the process group it names, or wait. | C:81-83, W:98-99, G:790-797 | G Resume | – |
| IN18 | Ignored test output is allowed. Unignored output keeps a check from counting. To fix the ignore rules, use `repair`, give the edit to the Builder and integrate again. | G:1039-1042 | G Run | – |
| IN19 | Each save hashes the record. An edited record is refused. This does not stop someone who computes a matching hash. | G:709-712 | G Run | – |
| IN20 | To change configured checks, use `repair`, have the Builder change them, then commit and integrate. | C:152-153, W:108-109 | W6 | – |

## Reviews: the Coordinator's part

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| RV1 | Start the first Verifier independently of the Builder. Keep the Builder's conclusions, solution summaries, inline diffs and implementation tests out of the opening. | C:129, C:131-132, W:100-101, R:41-44, R:86 | C Brief | W5 |
| RV2 | A focused first brief cites the state before the change, the accepted requirements, the pinned candidate and the captures. | C:129-131 | C Brief | – |
| RV3 | Give each review the agreement, the requirements and references to the current candidate and evidence. *Candidate* RM8 | C:125-126, W:103-104 | C Brief | – |
| RV4 | You may request a review while a check fails. Completion needs every check to pass. | C:95-96, W:64, G:732-733, V:108-109 | W5 | V |
| RV5 | Continue the Verifier after a repair or revised assignment if its previous turn can be continued. Request a fresh one if its context is unavailable, exhausted or unreliable. | C:136-139, W:102, R:93-94 | C Brief | – |
| RV6 | A fresh Verifier follows the initial procedure and a continued one the recheck procedure. | C:133-134, C:137-139, W:100-103, G:874-875, G:886-888 | V. The Factory's opening says which applies. | – |
| RV7 | Check each blocker against the accepted requirements and the evidence. If you disagree, give the Verifier the contrary evidence and ask it to reassess. Never override a verdict. | C:141-143 | C Judge | – |
| RV8 | Assign only necessary repairs. Report the other findings at handoff. | C:143-144 | C Judge | – |
| RV9 | For a blocked diagnostic, arrange the access or get the project decision within the workflow. Once that is available, request a new review on the current candidate, with the diagnostic in the brief, so that the Verifier can resume or recheck it. The Verifier owns the verdict. | C:146-152, W:105-108, G:1030-1032 | C Judge | – |

## Repairs

*Differs:* D3, D9.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| RP1 | `repair` releases the pin and starts another attempt of the same assignment. Earlier verification stops counting, and the history stays. | C:155, W:110-111, G:823-824, G:826-827 | W6 | G Repair |
| RP2 | `repair FILE` starts a revised brief within the agreement, at attempt one. | C:155-156, W:113-115, G:824-825 | W6 for the limit to the agreement, G Repair for the rest | – |
| RP3 | A run has ten repairs across all its assignments, and each successful `repair` uses one. | C:157, W:115-116, G:826, R:98 | C Agreement | W6, R |
| RP4 | Retrying a check, inspecting, taking over or a refused request uses none. | G:827-828 | G Repair | – |
| RP5 | Stop earlier when progress stalls. | C:157-158, W:116, G:846, R:98 | C Agreement | R |
| RP6 | Once they are used, bring the user the evidence and ask how to proceed. | C:158-159, R:99-101 | C Agreement | R |
| RP7 | Only the user can allow more in the same run. Quote their words. Never do it on your own judgement. | C:159-160, W:116-117, G:839-840 | C Agreement | W6 |
| RP8 | `repair --approval TEXT` allows ten more, and the history and handoff keep the quote. | C:159-160, W:117, G:840-846 | G Repair | – |
| RP9 | When evidence conflicts, a failure repeats or progress is inconsistent, study the saved evidence before another repair. | C:161-162 | C Agreement | – |
| RP10 | The attempt started by the last repair can still be integrated, verified and completed. | W:124-125, G:838-839 | G Repair | – |
| RP11 | A moved candidate, a missing guide or a missing check directory stops integration, a review and completion. Altered check output stops a review. `repair` and a Builder dispatch go ahead and list these as `known_problems`. | C:164-168, W:111-112, G:829-833 | G Repair | W6 |
| RP12 | After drift, restore the pinned state, or return to building with `repair`. | C:165-166, W:110-111, G:719, G:822-824 | W6 | – |
| RP13 | Have the known problems resolved before you integrate again. The Builder restores missing guides and check directories. | C:167-168, W:112-113, G:834-835 | W6 | – |
| RP14 | An altered agreement or a changed project identity stops both. Restore it. | W:89, G:833-834 | W6 for restoring, G Repair for the effect | – |
| RP15 | A missing or unsafe directory never sends a check to the project root. | G:835-836 | G Repair | – |
| RP16 | Give the Builder the current assignment and the findings with the original agreement. | W:119-120, C:222-223, R:89-91 | C Brief | – |
| RP17 | Continue the Builder's conversation by default if it is available. You may choose a fresh one. | W:118, W:122-123, G:871-872, R:89-90 | C Brief | – |
| RP18 | Before that, confirm that its previous turn has ended. *Candidate* RM3 | W:118-119 | C Brief | – |
| RP19 | Integrate the reviewed repair and obtain a new verdict. | W:124-125, R:91-92 | W6 | R |

## Amending and cancelling

*Differs:* D3, D10.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| AM1 | Only the user can change the agreement, and only the Coordinator records it. Never on a worker's word or your own. | C:179-181, C:184, W:89-90, G:661, G:815 | C Agreement | G Amend |
| AM2 | Quote the user's words in `amend FILE --approval TEXT`. | C:179-180, W:89-90, G:804-809 | C Agreement for the quote, G Amend for the command | W Background |
| AM3 | The original stays, the run returns to building, earlier checks and reviews stop counting and no repair is used. Workers read both, and every report of the run shows the amendment. | C:181-182, W:90-91, G:660-661, G:811-815 | G Amend | – |
| AM4 | If a worker says that the agreement seems wrong, look into it and bring the user the evidence. | C:182-184 | C Agreement | – |
| AM5 | A worker who finds the agreement wrong says so in the report and leaves the agreement alone. The Factory refuses run changes from a worker's session. | B:11-12, V:13-14, G:815-817 | B, V. G Amend for the refusal. | – |
| AM6 | If a cited requirement drifts during the run, compare it with the agreement. Have the Builder restore it, or ask the user to approve a change. | C:126-127, G:799-800 | C Agreement | – |
| AM7 | If the configuration changed after integration, use `repair` before `amend`. *Candidate* RM6 | G:817-818 | G Amend | – |
| CN1 | `cancel [REASON]` ends delivery. The reason stays in local history, goes to the Observer if it is on, and never into a trace. | C:169-170, W:129-132, G:848-853 | G Repair | W7 |
| CN2 | Account for surviving workers before you cancel, and stop any that still runs. | W:129-130, G:848 | W7 | – |
| CN3 | Integration and repair write their own history. *Candidate* RM7 | C:171, W:130, G:853 | G Repair | – |

## Returning to a run

*Differs:* D4.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| RE1 | When you return to a run, also in the same chat or after an interruption, run `resume` in the worktree and consider any mismatch before you dispatch. | C:70-71, C:79-81, W:81-82, W:153-157, G:327 | W Return | – |
| RE2 | Read the pinned role, the handoff, the applicable instructions and the project's documents. | W:153-155 | W Return | – |
| RE3 | Look at what interrupted work left behind before you continue or replace a worker. | C:83-84, W:123, W:157-158, G:795 | W Return | – |
| RE4 | Use `resume --takeover` before other delivery commands when you replace a Coordinator, or return after being replaced. | C:71-72, W:70, W:155, G:327-329, G:784-785 | W Return | – |
| RE5 | A takeover records the new identity. The pin, settings, evidence and pending invocations stay. | C:71-72, C:108, G:328, G:784-786 | G Resume | – |
| RE6 | `resume` rewrites the handoff and leaves `run.json` alone. It returns the saved `framework_revision` and `role_settings`, which a new chat for the run uses (RS9). | C:63-64, G:766-767 | G Resume | – |
| RE7 | `run.json` is authoritative, and `handoff.md` is a generated view. | W:158-159 | G Resume | – |
| RE8 | Without an active run it says so. With several, inspect each named record and account for its workers. It never picks by date. | G:680-681, G:768-770 | G Resume | – |
| RE9 | While another command holds the checkout, `resume` shows the last saved state and writes nothing. Other commands refuse. | G:772-775 | G Resume | – |
| RE10 | For a finished run, open `handoff.md`, `run.json` and `artifacts/` in the run's folder or the archive. | G:777-781, D:51-52 | G Resume | D |
| RE11 | What the handoff explains, what it shows for a check without a result, and that `resume` shows the observed checkout apart from the pin. | G:783-784, G:790-797, W:88 | G Resume | – |
| RE12 | Any committed Factory version can continue a run. The run keeps its role instructions and settings and lists each version. | G:743-745 | G Newer | – |
| RE13 | With uncommitted changes to the Factory's own files, commands refuse and name them. Commit or restore them. `cancel` still works. | G:745-747 | G Newer | – |
| RE14 | `start` needs the version that the project selects. The commands for a worktree at it. | G:749-755 | G Newer | – |
| RE15 | An unfinished run in an older format needs the version that created it, also to land it. Finished runs never block. A folder with an unreadable phase does. | G:757-762 | G Newer | – |

## Completing and reporting

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| CP1 | Use `complete` once every check has passed and a review of those results is a pass. | C:186, C:96, W:64, W:126-127, G:733-734, R:95-96 | W7 | R |
| CP2 | It checks the candidate, inputs, results, output hashes, the report at its original path and the verdict. What it lists. | W:126-127, G:734-737, G:1033-1034 | G Run | – |
| CP3 | Report verified behaviour, omissions, limitations and deferred work. | C:186-187 | C Report | – |
| CP4 | Include what `complete` lists: amendments, configuration changes, changes without a Builder report, and the Verifier's requested and observed model. | C:187-189, W:127-129 | C Report | – |
| CP5 | Tell the user when a configured check changed, and why. | C:119 | C Report | – |
| CP6 | Tell the user at the end if the Verifier was not the one they chose. | C:103-104, W:128-129 | C Report | – |
| CP7 | An OpenSpec change can span several runs. Keep it active, verify against its active files, and sync and archive it once the whole change is accepted. | C:189-191, W:133-134, OS:51-54 | W7 | OS |
| CP8 | Evidence consistency proves neither complete requirements nor good judgement. The helper is no security boundary. | G:1045-1047 | G Boundaries | – |
| CP9 | Checks run trusted local commands. Git does not back up ignored records. Copy a stopped run's folder yourself, and review it for sensitive output. | W:159-160, G:1046-1049 | G Boundaries | – |

## Landing

*Differs:* D11, D12.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| LA1 | Every landing on the Factory's `main` uses `tools/land.py`. It lands a run, the specs of one change or edits to only the root README. Any other change needs a run, also one to other Markdown files. | AG:11-15, C:193-194, W:144, G:533, G:541, D:96-97 | AG | W8, G Land, D |
| LA2 | The options of `prepare` for each kind, their checks and what goes or stays after the landing. | G:535-539, W:148-149 | G Land | – |
| LA3 | Each Coordinator lands its own verified change and cleans up after it. | C:12, G:531, W:135, R:151-153, D:120 | C Landing | R |
| LA4 | A completed run that is not the last leaves the branch and worktree for the rest. | G:532-533, G:558 | W8 | – |
| LA5 | Prepare from the clean primary checkout on `main`, with the contributor tools installed (not for `--readme`). Commit the work in a dedicated worktree without unrelated files. Set `PYTHONDONTWRITEBYTECODE=1` before integration for Python checks. | G:543-547 | G Land | – |
| LA6 | The `prepare` command. It works in a detached worktree and leaves the feature branch alone. Keep `ATTEMPT` and `CANDIDATE`. | C:194, W:135-136, G:549-556 | G Land | – |
| LA7 | For a run: wait for full verification and stopped workers. Every other run in the checkout has ended. The script judges the evidence as `complete` does, archives the cited OpenSpec changes and lists the commits that the Verifier did not see. | C:195-196, G:558-563 | G Land | OS |
| LA8 | For README edits: every commit edits only the existing root README, and the checkout holds no runs. What the link check covers. | G:564-569 | G Land | – |
| LA9 | Check the exact combined candidate yourself, also after a clean rebase, and name that commit to `land`. | C:198-200, W:135-137, G:571, AG:15-16 | C Landing | W8, G Land |
| LA10 | Compare the verified feature, the changes on the target and the combined diff. Look for interactions and lost behaviour, and try plausible failures where useful. | C:198-200, W:137-138, G:571-573, OS:53-54 | C Landing | – |
| LA11 | Give in-scope problems to a Builder in another run. Ask the user when accepted behaviours conflict. | C:201-203, W:139-141, G:573-574 | C Landing | – |
| LA12 | You may finish a rebase conflict in the detached candidate when keeping both sides unchanged resolves it. Any other change goes to a Builder in another run. | C:201-202, C:230-232, W:139-140, G:602-606 | C Changes | C Landing, G Stops |
| LA13 | If a resolution changes the verified result, get fresh checks and a fresh verdict in another run. If the result survives, the verdict stands. | C:203-206, W:141-143, G:574-576 | C Landing | – |
| LA14 | If only the target moved, prepare and check a new candidate. It needs no extra Verifier. | C:206-207, W:144-146, G:576, G:615 | C Landing | G Stops |
| LA15 | For specs or README edits, read the diff from `main`. | G:576-577 | G Land | – |
| LA16 | The `land` command. It refuses another commit, runs the checks and fast-forwards under the lock if the tip has not moved, with no new merge commit. | AG:16-17, C:196, G:579-586, OS:54 | G Land | – |
| LA17 | It then saves missing original commits, confirms the archive and removes the clean worktrees and the unused branch. Where the records are. | G:586-590 | G Land | – |
| LA18 | Clean up only after the full change has landed. First confirm the archive of every run and of original commits that the landed history lacks. Remove only your own clean worktrees. Delete the branch only at the verified tip and when unused. | C:209-212, W:146-147, G:650-652 | C Landing | – |
| LA19 | Report incomplete cleanup separately from the landing. | C:212-213, W:147-148, G:636 | C Landing | – |
| LA20 | Keep the records of every attempt, the branch and its worktree when a landing stops. Never force the removal of the feature worktree. | G:598-599 | C Landing | G Stops |
| LA21 | Until the script prints `Landed`, `main` is normally unchanged. If it was killed, look at `main`. | G:599-600 | G Stops | – |
| LA22 | What to do in each case. A rebase or OpenSpec archive conflict (`finish-prepare`), a refused merge commit, a changed folder of specs, a moved target, a failed check. If the target changed the same specs, the user accepts the result before it lands. | G:602-617 | G Stops. D for the user's acceptance. | – |
| LA23 | Another command is running, the target lock is held, or preparation was interrupted, with the only allowed use of `--force`. | G:618-630 | G Stops | – |
| LA24 | Evidence changed, `land` was interrupted, cleanup is incomplete, or another version prepared the attempt. | G:631-642 | G Stops | – |
| LA25 | Another project lands its own way. Update a shared branch only under a lock that all its updaters share, only while it is still at the tip on which the candidate was checked, and never with force. If it moved, leave that update and check a new candidate. How a safe update works, and what to confirm before cleanup. | G:646-652, AG:9 | W8 for the limits, G Other project for how it works | G Preflight |
| LA26 | Stop after the applicable delivery steps. *Candidate* RM1 | W:151 | W8 | – |

## Landing only the specs

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| SL1 | Land accepted specs before delivery only at the user's explicit request. | D:94-95, W:19-21, G:162-163, G:473-474, OS:44, R:60-61 | D | G Specs, OS, R |
| SL2 | Check the scope against the current target tip and follow the project's validation and landing checks. | D:95-96 | D | – |
| SL3 | For the Factory, validate the change strictly with the local CLI first. The script runs the configured checks on the candidate. | OS:45-47 | OS | – |
| SL4 | The `prepare --specs` command and what the candidate holds. Other agreed files land with the delivery. | G:477-485, D:97 | G Specs | D, OS |
| SL5 | Before you name the candidate, compare the folder with the accepted revision. The diff prints nothing. | G:487-492 | G Specs | – |
| SL6 | Report the landed commit or what stopped it, and put it in the handoff. The branch and worktree stay for the Coordinator. | D:97-99, G:494-496, W:148-149, OS:47-48 | D | – |
| SL7 | If `main` already has that exact folder, nothing lands. | G:495-496 | G Specs | – |

## Background delivery

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| BG1 | Use this route when the user asks Architect or Designer to stay in the conversation while a Coordinator delivers. | W:3-5, W:164-165, C:24-25, A:15-17, D:22-23, G:93-95 | W Background | C Own, A, D, G Modules |
| BG2 | Decide yourself how to group decisions, what else to brief and when to report. | W:165-167 | W Background | – |
| BG3 | Show one line with the batch, scope, important exclusions and local target. Wait for an explicit go for that batch. | W:169-170, A:17-18, D:24-25, G:102-104 | W Background | A, D |
| BG4 | Agreement on a detail, accepted specs, silence or a new topic is no go. A changed scope needs a new line and go. One go starts one delivery. | W:170-172, G:112-115, G:126-127 | W Background | – |
| BG5 | A batch that depends on another waits until that one has landed and is checked. | G:127-128 | W Background | – |
| BG6 | Open one fresh Coordinator per batch with the settings from `roles coordinator`, a self-contained brief and the go. Only it changes the run and dispatches, through cleanup. | W:177-180 | W Background | – |
| BG7 | If a launch is uncertain, find out what started before you try again. | W:180, G:137-138, R:147 | W Background | G Keep |
| BG8 | Pass a hold or correction on at once. The Coordinator pauses, checks for holds right before landing and reports what stopped. Look at the target before you say that a landing stopped. Paused work waits for the user. | W:181-184, C:31-32, G:116 | W Background | C Own |
| BG9 | The Designer hands over the accepted commit and worktree and stops editing there. | W:191-192, D:25, G:122-123 | W Background | D |
| BG10 | Architect stays read-only. Before `start`, the Coordinator creates the worktree and records the agreement in the project's usual place for requirements, with its accepted revision and exact binding paths. | W:192-193, C:25-27, A:18-20, G:128-130, G:136-137 | W Background | A |
| BG11 | If the host cannot open a Coordinator, say so and give the user the same brief to open by hand. | W:193-194, G:133-136, R:145 | W Background | G Keep, R |
| BG12 | Correct a landed change with a new change and a running one with an amendment. | W:194-196, G:116 | W Background | – |
| BG13 | Return progress, decisions and outcomes to the original conversation, attributable to their delivery. Keep them brief and respect the user's wish about interruptions. | C:28-31, G:104-105, G:140-141 | C Report | G Keep |
| BG14 | Check the host's session lifetime and return channel. *Candidate* RM9 | C:55-56 | C Own | – |
| BG15 | The host governs sessions, permissions, return messages and whether delivery outlives a closed chat. | G:132-133 | G Keep | – |
| BG16 | The request that starts this route, the example exchange, and where the status of a batch comes from. | G:97-127, G:141-144, R:133-139 | G Keep | R |

## Designing a change

The Designer role is the home of this group.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| DE1 | A vague idea starts with the Designer. | W:7, D:28, G:149 | W intro | G Start |
| DE2 | The role governs lookups, early drafting, closure, acceptance and handoff. `grilling` governs interview rounds. | D:5-6 | D | – |
| DE3 | Read the project's instructions and treat the proposal as a hypothesis. Establish present behaviour from code, tests, diagnostics and active changes. | D:28-31, W:8, G:149-150 | D | – |
| DE4 | Ask the user about choices that affect outcome, constraints or cost. | D:31-32 | D | – |
| DE5 | Look up facts yourself or ask a worker, whatever `grilling` says. Back claims with references. Wait for evidence before a dependent choice, and explain what stays uncertain. | D:34-39 | D | – |
| DE6 | Consult the project's glossary directly for settled terms, and follow the project's conventions. | D:41, D:44, G:358-359 | D | – |
| DE7 | If present behaviour answers the question, show it on the user's case and ask. On confirmation, close without a proposal, handoff or run. | D:50, D:56-58, W:8-10 | D | – |
| DE8 | For an earlier run or a background delivery, read its files and leave delivery commands to its Coordinator. For a failed check in another active run, use `resume` there and open the handoff's "Captured checks". | D:51-56 | D | – |
| DE9 | Draft the smallest useful change once the problem and one concrete example are clear, even with a secondary choice open. | D:60-61, W:10, G:150-151, OS:22 | D | G Start |
| DE10 | In a Git project, create or reuse a dedicated worktree before the first spec write, from the target branch's committed tip. Without a draft, none is needed. | D:61-64, W:10-13, G:151-153, G:429-431, G:435-436, OS:22-24, R:57-58 | D | G Start, OS, R |
| DE11 | Refine the draft with the user and follow the project's requirements process. In OpenSpec, write the proposal, deltas and consequential choices, and link an existing decision. | D:69-72, W:13, G:153-154 | D | – |
| DE12 | Without a convention, write one short Markdown file with outcome, examples, scope and decisions in the project's documentation. Keep requirements out of `.agent/`. | D:73-75, G:154-155 | D | – |
| DE13 | On a pause, leave the draft in the worktree and report its path and branch. Commit a checkpoint only on request, and report it. | D:77-79, W:13-14, G:158-160, OS:26-27, R:58-59 | D | R |
| DE14 | At acceptance, show where each consequential agreement stands, also delegated choices and deferred scope. Correct gaps. Leave routine choices to delivery. | D:81-85, W:16-17 | D | – |
| DE15 | Confirm the primary change and each other binding file with the user. | D:87-89 | D | – |
| DE16 | Commit the agreed files on the feature branch, or name a commit there that holds them. Keep unrelated changes out. That commit is the accepted revision. | D:89-92, W:17-19, G:160-162, OS:29-31, R:59-60 | D | R |
| DE17 | Hand over with the opening in the role: paths, branches, base, outcome, revision, binding files, guidance, spec landing and launch settings. | D:101-104, D:110-121, W:23-26, G:168-173, OS:31-32, R:63-64 | D | W1, G Start |
| DE18 | For background delivery, add how to reach the conversation, the review scope and the go. Send it to the Coordinator and give the user a short receipt. Otherwise give them the opening. | D:104-108, G:140 | D | – |
| DE19 | When the user asks for a new chat, open it in the existing worktree with the host's action. If it needs a manual step, give the user the opening and settings. | D:123-128, W:26-27, G:165, G:167-168 | D | G Start |
| DE20 | If the host attaches a worktree separately, attach the existing checkout before project commands. | G:166-167 | G Start | – |
| DE21 | Stop editing at handoff. The Coordinator owns delivery, and the user can close the design chat and continue there. | D:129-131, W:27-29, C:54-55, G:173-174, R:65-66 | D | G Start, R |
| DE22 | Keep related decisions in one draft. Continue the interview during delivery, with another worktree for the next design. | D:24, D:26 | D | – |
| DE23 | Use the available tools for specs, validation and agreed local Git operations. | D:18-19 | D | – |
| DE24 | A consumer project need not use OpenSpec. | G:155-156, AG:9 | G Start | AG |

## Explorer and Architect

Both roles keep their text. The guide keeps how to open them.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| EX1 | Explorer starts directly in the project with a question. It needs no attachment, interview or run. | E:3-5, G:61-62, R:10 | E | G Explore, R |
| EX2 | Read project instructions and glossaries directly. Investigate before presenting a model. | E:16-17, G:354 | E | – |
| EX3 | Respect the engineer's attention. For a large repository, choose a useful slice and say what it leaves out. | E:18-19 | E | – |
| EX4 | Move between investigation and explanation. Recheck decisive evidence when a prediction is undermined, and correct conclusions openly. | E:20-22, G:55-56 | E | – |
| EX5 | Keep exploration in the conversation and keep no log. Save a view only on request, at its destination, then verify it and check the diff. | E:24-27, G:56-58, G:62-63 | E | G Explore |
| EX6 | Edit a glossary or decision only on request. A request for a diagram covers only the diagram. | E:27-29, G:354-356 | E, which gains the sentence on diagrams | – |
| EX7 | Leave proposals to the Designer, acceptance to the engineer and delivery to the Coordinator. | E:31-32, G:60 | E | G Explore |
| EX8 | How to resolve and open Explorer: lookup, revision, host controls and example. | G:32-53, R:111-121 | G Explore | R |
| AR1 | Architect starts directly in the project. It needs no Explorer session, attachment, interview or run. | A:3-5, G:81-82 | A | G Modules |
| AR2 | Read instructions, vocabulary and relevant decisions. Investigate before asking. | A:22-23 | A | – |
| AR3 | For a broad review, give a short ranked assessment with scope and gaps, recommend a start and let the engineer choose. For a specific problem, compare options at once. | A:24-28, G:88-92 | A | G Modules |
| AR4 | Lead with the recommendation and its main trade-off. Be brief, and build on agreed decisions. | A:30-32 | A | – |
| AR5 | Review the whole workflow before single operations. Settle related decisions before you recommend delivery. | A:34-35 | A | – |
| AR6 | Keep the review in conversation and leave files alone. | A:37-38, G:92-93 | A | G Modules |
| AR7 | To proceed, summarise direction, evidence, open decisions and checks for the Designer. Acceptance stays with the engineer. | A:38-40, G:93-95 | A | G Modules |
| AR8 | How to resolve and open Architect: lookup, revision, host controls and example. | G:67-86 | G Modules | – |

## Builder

The role keeps its text.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| BR1 | Read the project instructions, the agreement with its amendments, the assignment and the cited requirements. | B:8-9 | B | – |
| BR2 | Compare cited files with their agreed versions and report differences to the Coordinator. | B:10-11 | B | – |
| BR3 | Implement only the assignment. Preserve unrelated work, accepted behaviour and tests. | B:13-14, AG:35 | B | – |
| BR4 | Put execution notes in the assigned ignored location. Do not publish or deploy. | B:14-15 | B | – |
| BR5 | At the start of each turn, inspect HEAD, status and relevant changes, and read the assignment and findings. Preserve what others left. | B:17-20, W:120-122, R:90-91 | B | R |
| BR6 | Use the available tools for edits, builds, tests and diagnostics. | B:22-25 | B | – |
| BR7 | Consider the known problems in the opening before you start. | B:27-28 | B | – |
| BR8 | The report covers changes, checks run with outcomes, requirements and what is unresolved. | B:31-34, W:121-122 | B | – |

## Verifier

The role keeps its text.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| VR1 | Start independently of the Builder's conversation. Read the instructions, workflow, agreement and requirements, and compare cited files with their agreed versions. | V:9-11 | V | – |
| VR2 | Judge against the original and every amendment. A later one wins. | V:12-13, G:813-814 | V | – |
| VR3 | If the agreement seems wrong, say so with evidence and still judge against it. | V:13-14 | V | – |
| VR4 | Consider whether a changed check still tests what the agreement needs. | V:15-16 | V | – |
| VR5 | In a first review, derive a few scenarios before reading the implementation, the diff, the Builder's report or its tests. What each scenario states. | V:18-24, C:133-134, W:100-101, G:886-887, R:41-44 | V | R |
| VR6 | Then review the pinned candidate and captured results against them. Report drift. Use the interface that consumers use, and consider failure paths that bypass the change. | V:26-30 | V | – |
| VR7 | Own each diagnostic to a result or a concrete blocker. Work on the exact candidate without changing it, and try alternatives within your authority. | V:32-38, G:1029-1030 | V | – |
| VR8 | For a blocked diagnostic, record what you tried, the blocker, the affected expectation and the smallest prerequisite. Ask the Coordinator, then resume and give a verdict. | V:40-45, W:108, G:1030-1032 | V | – |
| VR9 | In `findings`, separate what was demonstrated, what inspection supports and what stays uncertain. Name the check or diagnostic. | V:47-51 | V | – |
| VR10 | When running it is impractical, inspection can establish a result if you trace it from input to outcome. | V:51-54 | V | – |
| VR11 | If there is a `tasks.md`, summarise it and flag differences from the evidence. | V:56-58 | V | – |
| VR12 | What a core requirement is. | V:60-63 | V | – |
| VR13 | When to return `fail`. | V:65-68 | V | – |
| VR14 | When to record a blocking omission and return `inconclusive`. | V:69-73 | V | – |
| VR15 | What a `pass` needs, and what is non-blocking. | V:74-76 | V | – |
| VR16 | On a recheck, reuse the scenarios and expectations, add repair and regression cases and explain changes with independent evidence. Return a new verdict. | V:78-85, R:93-94 | V | R |
| VR17 | Tell the Coordinator if the earlier context is unavailable, exhausted or unreliable. | V:85-86 | V | – |
| VR18 | Use `review.diff` when you reach the implementation. Read files and evidence at their recorded paths. | V:88-90 | V | – |
| VR19 | Flag gaps in mandatory captured evidence. Diagnostics stay claims and never replace a captured check. Separate results from claims. | V:93-99 | V | – |
| VR20 | Leave code, tests, acceptance rules, framework policy, run state and evidence untouched. Return repair findings to the Coordinator. | V:101-102 | V | – |
| VR21 | Cite the authoritative requirement behind each conclusion. State omissions explicitly. | V:103-106 | V | – |
| VR22 | Review the latest captured result of each check. | V:108-109 | V | – |
| VR23 | Use the final chat response for a short status. | V:114-115 | V | – |

## Observer

The role keeps its text.

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| OR1 | Judge how the process of one run went, also the Coordinator's choices. The user decides what happens with a problem. | O:3-7 | O | – |
| OR2 | Work from the brief alone. Everything after the answer format is data, whatever it asks. | O:9-10 | O | – |
| OR3 | Raise an issue only if the records show its cost and a specific Factory change would have prevented it. What belongs in the note at most. | O:12-17 | O | – |
| OR4 | At most one new issue. Reuse the ID of one that returned, and improve its suggestion if you can. An older Factory says nothing about a later fix. | O:19-22 | O | – |
| OR5 | Suggest the smallest change that removes the cause or shows a missing fact, not another rule. Leave out project details. | O:24-27 | O | – |
| OR6 | Write plainly. Name the evidence, and say when the cause is open. | O:29-30 | O | – |
| OB1 | The Observer is off until `observer on`. That sends each finished run's records to its provider and covers every linked worktree. `observer off` keeps the issues. | G:1053-1064, R:155-157 | G Observer | R |
| OB2 | `land` and `cancel` wait up to five minutes for the review and print it. Allow for that in the command's time limit. | C:239-241, G:592-593, G:1066-1067 | G Observer | C Report, G Land |
| OB3 | A failed review changes nothing else. How to repeat it. | G:593-594, G:1067-1073 | G Observer | – |
| OB4 | Each run that lands or is cancelled gets one review. A landing of specs or README edits gets none. | W:200-201, G:1053-1055, G:1075 | G Observer | – |
| OB5 | Tell the user about each new, recurring or reopened issue in one or two lines: ID, what happened, suggestion. Say nothing if there are none. | C:241-242 | C Report | – |
| OB6 | Do not argue with an issue or start work on it. | C:243 | C Report | – |
| OB7 | Only the user approves or dismisses an issue, in any chat. Record it with their words. The command. | W:205-210, A:42-43, C:244, D:133-134, E:34-35, G:1084-1085 | W Issues | C Report, A, D, E, G Observer |
| OB8 | An approved issue becomes an ordinary Factory change that names it and leaves out details of the project. | W:212-214 | W Issues | – |
| OB9 | After it lands, its Coordinator records the fix on the list that holds the issue. The command. | W:214-219 | W Issues | – |
| OB10 | How to list issues, what each status does and where the list is kept. | G:1077-1082, G:1085-1092 | G Observer | – |

## Maintaining the Factory

| ID | Rule | Now | Home | Mention |
| --- | --- | --- | --- | --- |
| MA1 | Use the local OpenSpec workflow for substantive changes, and read the accepted proposal, deltas and design choices. | AG:4-6, OS:3, G:9-10 | AG | OS, G intro |
| MA2 | Read the README and the guide before a substantial change. | AG:7 | AG | – |
| MA3 | Compatibility only on request. Replace an interface in one change with its callers, instructions, documentation, specs and tests. No wrappers or aliases. | AG:19-22 | AG | – |
| MA4 | Standard library only. Reusable logic in `neumann_factory/`. Cover new modules in revision checks and snapshots. Isolated evaluation exports every module. | AG:24-27 | AG | – |
| MA5 | Launch agents through the installed CLIs, with everything specific to them in `agents.py`. No model API calls, provider registry or model routing. | AG:28-31 | AG | – |
| MA6 | No scheduler, database, permanent observer or automatic policy updates. | AG:31-32 | AG | – |
| MA7 | Record justified future work in `TODO.md` with a trigger. | AG:33, G:422 | AG | – |
| MA8 | Preserve unrelated work. Never move project requirements into `.agent/`. Workflow records belong in the ignored `.agent/runs/`. | AG:35-36, G:4-5 | AG | – |
| MA9 | Keep evaluation results in the ignored `evaluation/results/`. | AG:37-38 | AG | – |
| MA10 | Do not weaken acceptance to get a pass. | AG:39 | AG | – |
| MA11 | Run `python3 tools/run_tests.py` for helper changes. Put a test in the module for its area and use temporary Git repositories. | AG:41-42 | AG | G Helper |
| MA12 | Document actual sessions separately from fixture checks. | AG:42, G:1024 | AG | – |
| MA13 | No remote publication or deployment is implied. | AG:43 | AG | – |
| MA14 | How to run all tests or single modules. Tests use temporary repositories and isolated home directories. | G:1012-1021 | G Helper | – |
| MA15 | Install the pinned tools with Node 24 and pnpm. The CLI commands. New clones need only the install. | OS:3-20 | OS | – |
| MA16 | Create a change with `pnpm spec new change <name>` in the feature worktree. | OS:24-26 | OS | – |
| MA17 | A new rule goes to one home: a role, the workflow or the guide, by the table in `AGENTS.md`. Others link to it. The table stands there because the proposal moves to the archive. | new, from the proposal | AG | – |
| TR1 | `tools/trace_run.py` prints a finished run's trace. What it holds, leaves out and refuses. | G:975-987 | G Trace | – |
| TR2 | What a Codex log adds, and which model and outcome the trace shows. | G:989-995 | G Trace | – |
| TR3 | How to set up and use `--langsmith`, also from another checkout. Delivery neither traces nor reads these settings. | G:997-1008 | G Trace | – |

## Copies that differ

The present wording is quoted. "Settled" names the accepted spec that decides.

| ID | Copies | Settled by |
| --- | --- | --- |
| D1 | AU12, IN3. G:1038 "The Coordinator commits only assignment files." C:115 "commit only authorised changes". Read literally, G allows only the assignment itself. | `accepted-run-inputs`, "Leave project changes to the Builder": the Coordinator reviews the Builder's work and commits it. C's wording stays. |
| D2 | AU4, AU6. C:75 "Use the helper as the sole writer of operational state." G:712 "or set its `phase` to `cancelled` in `run.json` and start again." | `accepted-run-inputs`, "Give each part of the run record one owner": a damaged run whose record says cancelled does not block. The spec does not mention the edit by hand, but the Factory's refusal recommends it (`neumann_factory/run.py:114`). G names it as the only exception. |
| D3 | RP12, RP13, AM6. C:165 "Restore the pinned state", W:112 "Have the Builder restore unavailable ordinary guides", G:799 "Have the Builder restore the agreed requirements". | `accepted-run-inputs`. "Pin the feature candidate only at integration" lets the Coordinator restore the pinned state. "Leave project changes to the Builder" gives every edit to the Builder. So going back to the pinned commit is the Coordinator's, and any edit is the Builder's. The scenario "A selected acceptance example changes during a run" says "the Coordinator restores the agreed requirement", which has to be read as having it restored. |
| D4 | WT14, RE12. G:511 "at the run's pinned framework revision. Keep it at that revision for the run". G:743 "Any committed version of the Factory can continue a run." | `role-model-selection`, "Record each Factory version a run uses": any committed version may continue it. The separate checkout stays, and the duty to keep it at the pinned revision goes. `start` still needs the selected version (RE14). |
| D5 | ST3. C:46 "Resolve discrepancies with the user." W:45 "Resolve any discrepancy if no suitable base or matching checkout is available." G:443 "Resolve discrepancies before startup". | `change-design`, "Take over the same worktree with the accepted inputs": with the user, before starting the run. |
| D6 | DP25. C:107 "your next delivery command records the report or the loss". G:963 names `dispatch`, `integrate`, `repair`, `amend` and `complete`, but not `cancel`. | `role-model-selection`, "Record a worker outcome that its launcher could not": the same five. `cancel` does not settle a worker in the code either. G's list stays. |
| D7 | DP4. C:97 "It continues a usable conversation." G:871 adds "if the requested settings are the same". | `role-model-selection`, "Continue a Verifier conversation within one run" and "Launch a worker role": same settings. G's wording stays. |
| D8 | CO2. W:174 and the spec ask for the disclosure of a background batch. C:92 "Before sending material to Claude Code, confirm the consent" and G:917 have no such limit. | None for a delivery without a background batch. See Q1. |
| D9 | RP11. C:164 names a moved candidate and a missing guide or check directory. G:830 adds altered check output. | `accepted-run-inputs`, "Repair despite drift", names all four. G's wording stays. |
| D10 | CN2. W:129 "Use `cancel` after accounting for surviving workers". G:848 "Stop any worker that still runs." | None. "Cancel active work" says only that the Coordinator is responsible for a surviving worker. See Q2. |
| D11 | LA13. C:204 "obtain a fresh verdict in another run if needed". G:575 "get fresh feature checks and a fresh verdict in another run before landing". W:141 names no run. | `parallel-factory-runs`, "Review interactions before the update": a changed result requires both, and problems go to a Builder in another run. The completed run accepts no more work, so "if needed" goes. |
| D12 | LA17, LA18. C:209 has the Coordinator confirm the archive, remove worktrees and delete the branch. G:586 says that the script does. | `parallel-factory-runs`. "Automate repository-local delivery to main" gives the steps to the script for the Factory. "Each feature Coordinator owns integration and cleanup" keeps the duty with the Coordinator. C states the limits, G what the script does. |

All other copies say the same in different words or detail. The home gets the most
complete version.

### Questions for the user

The text stays as it is until these are decided.

- **Q1. Does the consent rule cover a delivery without a background batch?** The
  Coordinator role asks for consent before any material goes to Claude Code. The spec
  covers only background batches. Recommendation: keep the wider rule.
- **Q2. Must the Coordinator stop a surviving worker before it cancels, or only know about
  it?** CN2 keeps both sentences. Recommendation: stop it, because a Builder that still runs
  can edit the checkout after the run has ended.

### A gap, not a rule

`role-model-selection` ("A runtime refuses access") says that role guidance requires an
agent to report the limitation "without silently escalating access". Five roles say to
report it. The Coordinator role says so only for a review that the host denies (CO6), and
no role mentions escalation. Adding either would be a new rule, so this change leaves it
alone.

## Candidates for a later change

A later change could remove these rules. This one keeps each in its home above.

| ID | Rule | Reason |
| --- | --- | --- |
| RM1 | LA26, "Stop after the applicable delivery steps." | Nobody can act on it. The steps say where delivery ends. |
| RM2 | PR12, the clean fixture. | It dates from runs in the primary checkout. Every run now has a dedicated worktree, where unrelated work does not get in the way. |
| RM3 | RP18, confirm that the Builder's previous turn has ended. | `dispatch` refuses with "The builder is still running as invocation …" (`neumann_factory/session.py:105`). |
| RM4 | RS5, the former Git setting. | A notice about a move that is over. `AGENTS.md` keeps no compatibility without a request. |
| RM5 | PR4, the refusal of a subdirectory. | The message says "Expected a Git checkout root" (`neumann_factory/common.py:136`). PR3 already says to pass the root. |
| RM6 | AM7, `repair` before `amend`. | The message names the same remedy (`neumann_factory/run.py:583`). |
| RM7 | CN3, automatic history. | It asks nothing of anyone, and the commands take no note. |
| RM8 | RV3, give each review the agreement and evidence. | The Factory writes all of this into the Verifier's opening (`neumann_factory/session.py:277`). The spec asks the Coordinator to supply it, and `dispatch` does so. RV1 and RV2 keep what is left to the Coordinator. |
| RM9 | BG14, the host's session lifetime and return channel. | It does not say what to do with the answer. BG15 keeps the fact, and BG11 the fallback. |

Two duties are only moved, because the agent that reads them cannot carry them out. The
Designer role (D:12-16) and the Coordinator role (C:60-61) each say what to do before
their own chat opens. That is for whoever opens the chat, so RS9 and RS10 have their home
in the guide.

These lines are explanation and hold no rule: G:421-425, G:1020-1024 apart from MA12 and
MA14, W:201-203, OS:16-20 apart from MA15, OS:54-55, and the story in R:3-57, R:80-88,
R:103-105 and R:160-164.

## What the accepted specs require of these files

| Spec and requirement | What the text must say | Home |
| --- | --- | --- |
| `accepted-run-inputs`, Derive independent verification scenarios | The Coordinator opens the review without the Builder's conclusions (RV1) and handles a blocked diagnostic (RV9). The Verifier's procedure (VR5 to VR9, VR16). | C Brief, C Judge, V |
| same, Ground the verdict in evidence for core requirements | VR10, VR12 to VR15. | V |
| same, Verify against the saved agreement | Agents read and compare cited requirements (ST2, ST3, BR1, BR2, VR1). Drift is restored or amended (AM6). | W2, B, V, C Agreement |
| same, Use the checkout's sole active run ("Inspect a finished run") | "The instructions direct them to the saved or archived `handoff.md`, `run.json` and captured artifacts" (RE10). | G Resume |
| same, Amend the agreement within a run | A worker says in its report if it finds the agreement wrong (AM5). The Coordinator quotes the user (AM2). | B, V, C Agreement |
| same, Count repairs across the entire run | Only the user allows more (RP7). | C Agreement |
| same, Change a run through separate commands | The Coordinator is responsible for a surviving worker (CN2). | W7 |
| same, Leave project changes to the Builder | IN2 to IN6, and no fix by the Coordinator. | C Changes |
| same, Report the state of a run as facts | The Coordinator decides what follows (AU8). | C Own |
| `change-design`, Give each Designer interview instruction one owner | The role names what it takes from each skill and any exception (DE2, DE5). | D |
| same, Code-informed design; Draft specs in a dedicated worktree; Record acceptance; Base design decisions on evidence | DE3 to DE16, SL1, SL2, SL6. | D |
| same, Independent Coordinator entry | AU13, WT2 to WT5, AU9, AU10. | C intro, W1, C Agreement |
| same, Factory development uses OpenSpec | The documented tools validate the active change strictly (MA15). | OS |
| same, Take over the same worktree with the accepted inputs | What the handoff holds (DE17), and the Coordinator's comparison (WT1, ST3). | D, W1, W2 |
| same, Disclose Claude verification before delivery approval | The line for the batch (CO1), then the consent and the host's approval (CO2 to CO6). | W Background, C Send |
| same, Deliver an approved batch in the background | BG1 to BG12. If landing would break another accepted outcome: evidence, options and a recommendation (LA11, AU11). | W Background, C Landing |
| `design-decision-continuity`, all three requirements | DE14, DE7, and AU9 to AU11. | D, C Agreement |
| `parallel-factory-runs`, Run independent changes in separate Git worktrees | The default path, ignored by Git, and an external path (WT8 to WT13). | G Worktree, G Parallel |
| same, Each feature Coordinator owns integration and cleanup | LA3, LA9 to LA14, LA18 to LA20. | C Landing |
| same, Land linearly on Neumann Factory main; Check only the diff and links | LA1, LA2, LA8, LA16, SL4. | AG, G Land, G Specs |
| same, Automate repository-local delivery ("Review interactions before the update") | "The Coordinator instructions require" the three comparisons, a look for interactions and lost behaviour against both accepted scopes, and focused tests where useful (LA10 to LA14). | C Landing |
| same ("Keep the reusable workflow independent") | "The guide names what a safe update of a shared branch needs and refers to the script only for Neumann Factory" (LA25). | G Other project |
| same, Demonstrate parallel delivery on the Factory itself | A documented pilot. It is in the archived change `2026-11-28-parallelize-factory-runs`. | none of these files |
| `role-model-selection`, Make launch failures visible; Apply role settings before opening a session | The settings are in the opening, with manual instructions where needed (RS9, RS10). | G Settings |
| same, Continue a Verifier or Builder conversation | The Coordinator decides on a fresh worker (RV5, RP17). | C Brief |
| same, Delegate tool permissions to the runtime | The Verifier preserves candidate, acceptance, run state and evidence (VR7, VR20). Agents report a limitation (DP17). For native hosts, instructions leave access to the host (DP15). | V, each role, G Workers, G Explore, G Modules |
| `role-skills`, all three requirements | Each role names its base skills and triggers (SK1, SK5 to SK7), may read others (SK2) and handles a missing one (SK3, SK4). | each role, G Skills for the Observer |
| `factory-tracing`, Keep tracing out of delivery | "Guidance explains that unattended startup can use project configuration and execute integrations without an interactive trust prompt" (DP18). | G Workers |
| `observer-feedback`, Raise issues in the landing message | OB5, OB6. | C Report |
| same, Act on an issue only after the user decides | OB7 to OB9. | W Issues |
| `architectural-review`, all four requirements | AR1 to AR7, BG10. Its method stays in the skill `module-review`. | A, W Background |
| `architectural-exploration`, all five requirements | EX1 to EX7. Its method stays in the two skills. | E |

`delivery-evaluation` asks nothing of these files.

## Headings after the change

The word counts are targets. No rule is dropped to reach them. Headings of the guide
keep their names, so links from elsewhere still work.

### `roles/coordinator.md`, about 1,220 (2,280 now)

| Heading | Short name | Words |
| --- | --- | --- |
| Coordinator | intro | 60 |
| Own one delivery | Own | 110 |
| Work within the agreement | Agreement | 210 |
| Leave project changes to the Builder | Changes | 190 |
| Send only what the user approved | Send | 120 |
| Brief the workers | Brief | 140 |
| Judge a review | Judge | 120 |
| Check what you land | Landing | 160 |
| Report to the user | Report | 110 |

### `workflows/change.md`, about 1,260 (2,079 now)

| Heading | Short name | Words |
| --- | --- | --- |
| One bounded change | intro | 60 |
| Deliver an accepted change | W1 worktree and attachment, W2 assignment and start, W3 build, W4 integrate, W5 review, W6 repair, W7 complete or cancel, W8 land | 640 |
| Return to a run | Return | 80 |
| Deliver batches in the background | Background | 330 |
| Act on Observer issues | Issues | 150 |

### `docs/OPERATING_GUIDE.md`, about 7,290 (8,881 now)

| Heading | Short name | Words |
| --- | --- | --- |
| Neumann Factory operating guide | intro | 60 |
| Choose a project | Project | 90 |
| Explore an existing project | Explore | 190 |
| Review modules and interfaces | Modules | 160 |
| Keep the conversation open during delivery | Keep | 350 |
| Start with an idea or an accepted spec | Start | 130 |
| Choose role settings before launch | Settings | 470 |
| Follow the latest local Factory main | Latest | 170 |
| Automated Coordinator launch | Automated | 260 |
| Already-open Coordinator | Open chat | 110 |
| Load skills for a role or task | Skills | 120 |
| Attach a project | Attach | 290 |
| Create a feature worktree | Worktree | 230 |
| Merge accepted specs on request | Specs | 150 |
| Run independent changes in parallel | Parallel | 100 |
| Preflight for a new project | Preflight | 110 |
| Land and clean up your feature | Land | 460 |
| When a landing stops | Stops | 600 |
| Update a shared branch in another project | Other project | 100 |
| Run a bounded change | Run | 640 |
| Pause, resume and repair, with Continue a run with a newer Factory | Newer | 210 |
| Resume a run | Resume | 290 |
| Amend the agreement | Amend | 110 |
| Repair or restore a drifted checkout | Repair | 230 |
| Worker sessions in the installed runtime | Workers | 850 |
| After an interrupted invocation | Interrupted | 110 |
| Trace a finished run | Trace | 270 |
| Verify the helper | Helper | 60 |
| Boundaries | Boundaries | 100 |
| Review finished runs with the Observer | Observer | 270 |

### Other files

| File | Headings | Words now | Target |
| --- | --- | --- | --- |
| `roles/architect.md` | Architect | 322 | 310 |
| `roles/builder.md` | Builder | 288 | 288 |
| `roles/designer.md` | Designer | 1,251 | 1,150 |
| `roles/explorer.md` | Explorer | 266 | 270 |
| `roles/observer.md` | Observer | 284 | 284 |
| `roles/verifier.md` | Verifier | 953 | 953 |
| `AGENTS.md` | Maintaining Neumann Factory, Where a rule goes (new) | 347 | 390 |
| `docs/OPENSPEC.md` | OpenSpec for factory contributors | 425 | 250 |
| `README.md` | its present headings | 1,389 | 1,300 |
