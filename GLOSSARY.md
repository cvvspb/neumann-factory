# Neumann Factory

Neumann Factory coordinates agents delivering a software change. Its shared vocabulary makes clear what the user agreed, who owns the work and what counts as evidence that it is complete.

## Language

### What the user agrees

**Target project**:
The project receiving the change and the source of the requirements that govern it. The Factory itself can be the **Target project**.

**Accepted change**:
The outcome, scope and conditions for success that the user has agreed for the **Target project**. One **Accepted change** can span several **Runs**.

**Binding decision**:
A choice the user has settled as part of the **Accepted change**. Revisiting it requires agreement with the user.

**Delegated choice**:
A choice the user has left to delivery. For example, if the user requires a way to identify a failed check and delegates the interface, the **Coordinator** can choose a command-line view.

**Accepted project revision**:
The commit of the **Target project** that identifies the agreed versions of the selected change documents. The **Candidate** can advance while that agreement still holds.
_Avoid_: starting commit, candidate commit when referring to the agreement.

**Design handoff**:
The **Designer**’s transfer of the existing feature worktree to a fresh **Coordinator**, who takes over edits and starts the **Run** there. The brief identifies the absolute worktree path, feature and target branches, base commit, bounded outcome, **Accepted project revision**, primary change and exact additional binding paths. It includes any delivery guidance and spec landing revision.

**Batch**:
Related decisions that form one independently testable outcome that can land on its own. In **Background delivery**, a one-line recap identifies the ready batch and local target. The user's explicit “go” for that recap authorises one handoff through local landing.

### Who owns the work

**Role**:
A defined set of responsibilities and limits on an agent’s authority. Two agents using the same model can hold different **Roles**.

**Explorer**:
The **Role** an engineer opens directly to understand an existing system and predict the effects of a change. Exploration stays in conversation unless the engineer requests an artefact. It requires neither an **Accepted change** nor a **Run**.

**Architect**:
The read-only **Role** that reviews modules and interfaces and advises whether a refactoring would make a likely change easier. It can hand an agreed **Batch** to a **Coordinator** in **Background delivery**.

**Designer**:
The optional **Role** that helps the user resolve an open design question. When a change is needed, the **Designer** drafts it in a dedicated feature worktree and records the user's acceptance on that branch before handoff.

**Coordinator**:
The **Role** accountable to the user for a **Run**. It gives the **Builder** an **Assignment**, integrates the result and owns the record of what happened and what comes next. When delivery uses a feature worktree, the **Coordinator** owns its delivery integration and cleanup.
_Avoid_: scheduler.

**Builder**:
The **Role** responsible for implementing one **Assignment** and reporting the changes, checks and unresolved issues to the **Coordinator**.

**Verifier**:
The **Role** that assesses the **Candidate** in a fresh session against the **Accepted change** and **Captured checks**. It forms its assessment without inheriting the **Builder**’s conversation.

**Advisory observer**:
The on-demand **Role** that investigates a specific discrepancy, such as repeated repairs or conflicting evidence. Its recommendation goes to the **Coordinator**, who decides how to proceed.
_Avoid_: monitor.

### How delivery is bounded

**Background delivery**:
An interactive **Architect** or **Designer** conversation continues while a fresh **Coordinator** delivers an approved **Batch** in a dedicated feature worktree. The **Coordinator** owns the worktree and **Run** through verification, local landing and cleanup. The original conversation relays observed progress and decisions when the host supports it.

**Run**:
One bounded delivery effort owned by a **Coordinator** in the **Target project**. A fresh **Coordinator** session can resume the same **Run**.
_Avoid_: chat, session when referring to the whole delivery effort.

**Assignment**:
A brief for the work within a **Run**. The original assignment is the saved agreement for the run, including its outcome and any authoritative requirement references. An **Amendment** can add to it. A later assignment gives revised execution instructions within that agreement.

**Amendment**:
A change to a **Run**'s agreement in the user's words. The original assignment stays as it is, and the **Candidate** is judged against both. Only the **Coordinator** can record one.

**Run handoff**:
The current account of a **Run** for a returning **Coordinator**. It identifies the observed checkout, any pinned **Candidate**, completed work, outstanding checks and delivery constraints.

**Repair cycle**:
A further attempt within a **Run**, whether or not an earlier one failed.
A new run allows ten repair cycles across all assignments, and more only when
the user approves them. Starting a revised **Assignment** at attempt one uses
one repair.

### What counts for completion

**Candidate**:
The clean committed version of the **Target project** pinned by integration and assessed by the **Verifier**.

**Accepted inputs**:
The saved agreement, project guides, configuration and Factory definitions against which a **Run** is verified. If any of them changes, an earlier passing check cannot establish that the **Candidate** meets the revised requirement.

**Claim**:
An agent’s account of what it did or observed. A **Builder** saying that the tests passed is a **Claim**.

**Required check**:
A check defined by the project configuration that a **Run** last adopted, at its start or at integration. The **Run** needs **Eligible evidence** for every configured check before it can complete.

**Captured check**:
The Factory’s record of one execution of a project check, including its outcome, output and the observed checkout before and after execution. A failed execution still produces a **Captured check**.

**Eligible evidence**:
A passing **Captured check** that still counts towards completion. Its recorded output must be intact, and its clean checkout, **Accepted inputs**, **Required checks** and assignment attempt must match the integrated **Candidate** and **Run**.

**Verifier verdict**:
The **Verifier**’s judgement of pass, fail or inconclusive for a specific **Candidate** and its **Accepted inputs**. Completion requires a pass with no blocking omissions, and the latest result for every **Required check** must be cited and count as **Eligible evidence**.

### How delivery approaches are compared

**Evaluation runner**:
The procedure that gives each **Solver** the same case, times its attempt, saves its submission and invokes the **Grader** to produce the comparison.

**Solver**:
The delivery approach being evaluated on an **Accepted change**, such as a standalone coding agent or a particular Factory revision with its configured agents.

**Driver**:
The program responsible for launching a **Solver** for one attempt and reporting its execution details to the **Evaluation runner**.

**Trusted driver**:
A **Driver** that the **Evaluation runner** relies on to enforce the **Solver**’s access limits and accurately report whether a person steered or repaired the delivery during the attempt.

**Grader**:
An assessment procedure independent of the agent or Factory version being evaluated. It judges the delivered result against criteria fixed for the **Accepted change** before the attempt and records the evidence for its judgement.

## Observer feedback

**Feedback inbox** — Private observations, suggestions and decisions shared by
linked worktrees of one opted-in local Git repository.

**Feedback finding** — An advisory observation with evidence references,
uncertainty, bounded Factory scope and an expected effect. A suggestion has a
stable OBS ID and requires an explicit decision for the scope presented.

**Feedback follow-up** — Assessment of new comparable evidence after the origin
project uses a Factory revision containing the confirmed local landing.
