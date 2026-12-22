# Update and restore only the 範本檔案 of a student project

Status: proposed (VC-450). Vans agreed to the decisions on 2026-12-22, and added 恢復原本的 on the same day. The code is in `shell/update_vcstage/`.

A student makes a project from `vcstage-template` with "Use this template". Such a project has no common git history with `vcstage-template`, so a later correction does not reach it. With this decision the student says 「幫我更新 VCStage」 to the Coding Agent. The project then gets the new 範本檔案, and the work of the student stays.

Students change the project with AI, and such a change can break the program. Then the student says 「VCStage 壞了，幫我恢復原本的」, and the project gets the published 範本檔案 back.

## The decision

### Which files

- **Each file has one owner.** 更新 VCStage and 恢復原本的 change only the 範本檔案:

  | 範本檔案 | Files of the student |
  |---|---|
  | The files in `shell/` that we publish | `README.md`, `.env`, `agents.json`, and files that the student added in `shell/` |
  | The skills in `.agents/skills/` that we publish, and their license file | Skills that the student added |
  | `stage/db.js` and `stage/agent.js` | All other files in `stage/`, with the example pages and the database |
  | `SETUP.md`, `tools/README.md`, `agents/README.md` | All other files in `tools/` and `agents/` |
  | `pyproject.toml`, `uv.lock`, `.mcp.json`, `.gitignore`, `.gitattributes`, `.env.example`, and the version file `vcstage-version.json` | Each file that this table does not name |

- **`stage/db.js` and `stage/agent.js` are 範本檔案, although they are in `stage/`.** They call the web addresses of `shell/`. A new `shell/` with an old `db.js` could stop the pages of the student.

### Which version

- **Each publication puts a version file into the student copy.** It holds the date and the vcstage commit. From it, the update finds the old files in the history of `vcstage-template`. After an update, it names the new VCStage 版本. It also works for a project from a ZIP file, which has no git history.
- **When the version file is missing or nobody can read it, the program looks for it in the git history of the project.** If there is no version file at all, the project counts as the first publication, `ddbaa84` of 2026-12-22. That is the only publication without a version file. The next publication must have one. So the workflow that publishes comes to `master` together with VC-450, and nothing is published before that. If the project still has a version file that nobody can read, and the git history has no readable one, the program stops, and the student asks the teacher.
- **A new version file alone is no reason to publish.** After each push to `master` that passes the tests, the publish workflow runs (`AGENTS.md`). When no other file of the students changed, nothing is published, and the students see no empty update.
- **When the version file names a version that `vcstage-template` does not have, nothing changes.** The student hears that they must ask the teacher.

### What happens to each file

- **The update compares three versions of each 範本檔案:** the old one, the one of the student and the new one.
  - Only we changed it: the project gets the new file.
  - Only the student changed it: the file stays, and the student hears this at the end. When the new version has `uv.lock` and no folder of the student has its name, `uv.lock` stays only when the student changed `pyproject.toml` and we changed neither of the two files. In all other such cases the program replaces it, or uv makes it again, because nobody writes it by hand.
  - Both changed it: the Coding Agent combines the two sides without a question, and tells the student at the end what it combined. It asks only when both changes cannot stay, for example when the student made the title blue and the new version makes it green. Then it says in plain words what each side changed, and the student chooses 用新版的 or 留著我的. The update waits for this answer.
- **The student also chooses when nobody can combine the two sides:** we delete a file that the student changed, the student deleted a file that we changed, we add a file whose name the student already uses for their own file, or both changed a file that is not text. `uv.lock` is an exception when the new version has this file and no folder of the student has its name: then there is no question.
- **Python packages of the student need no question, except when two version limits of one package cannot both be true, when the program cannot tell, or when the sources differ.** Then the student chooses. The project gets the new `pyproject.toml` with the packages of the student added again, and uv makes `uv.lock` again when these packages need it. For any other change of the student in `pyproject.toml`, the rule for both sides applies.
- **The vcstage skill is the exception.** The project always gets the new one, without a question, and the student hears it at the end if the skill was changed. This skill has the rules that protect the data of the student, and an old or changed copy can miss one. The old text stays in the commit before the update.

### 恢復原本的

- **It puts the published 範本檔案 back, also over the changes of the student.** This is the difference from 更新 VCStage, which keeps these changes or asks, except in the vcstage skill.
- **The files come from `vcstage-template`, not from the git history of the student.** So it also works when the student committed the broken program.
- **The project keeps its VCStage 版本.** The files come from the version that the project has, not from the newest one. So the student gets no new things in the middle of a problem. If the error is ours, the student updates after that.
- **All 範本檔案 go back together.** The student does not choose files, because it is hard to see which one is broken. Two things stay: the Python packages that the student added, and the files that the student added in `shell/`. The student hears about these files. If nobody can read `pyproject.toml`, the program cannot keep the packages. It lists the ones from the last readable version in the git history. If uv cannot make `uv.lock` again, 恢復原本的 continues. It keeps the `uv.lock` of the student if that file still fits. If not, the published one goes back, and the program says what to do.
- **The student agrees first.** The program lists the files that go back, and changes nothing in the project. It also names the files that only the `.gitignore` of the student kept out of git, because a later commit can take them. For a generated folder, such as `node_modules` or `venv`, it gives only the folder, the number of files and the line of `.gitignore`. An update gives the same warning. The Coding Agent says in plain words which changes of the student go away. After the student agrees, the program commits the work of the student and then replaces the files. It needs a code from the list, and it stops if one of these files changed after the list, except `uv.lock` when uv makes it again.
- **The work of the student stays:** the pages, the tools, the agents, `.env` and the database.
- **`README.md` can say something that is no longer true,** in the section 「和範本不一樣的地方」. The Coding Agent shows these sentences, and changes them only when the student agrees.
- **If the app still does not open, the published files stay and are committed.** The broken program would not help. The Coding Agent then looks for the cause in the things of the student that stayed, for example a Python package. It changes them only when the student agrees.

### Who does the work

- **A tested Python program compares, replaces and restores. The Coding Agent combines the files that both sides changed, and talks with the student.** The steps for the Coding Agent are in `references/` of the vcstage skill.
- **Each update and each 恢復原本的 runs the newest program from `vcstage-template`,** not the one in the project. So an error in an old program does not block that project forever, and a broken `shell/` does not stop 恢復原本的.
- **The app is closed during an update and during 恢復原本的.** The work of the student is committed first. After an update, `uv run app` must open. If it opens, a second commit holds the update, and nothing is pushed. If it does not open, all files of this update go back to the state before it, also the combined ones. Before that, the program saves a copy of each combined result and each later edit in the git folder of the project, and tells the student where. It does not save `uv.lock`. The other files do not change. The program tries the app in a copy of the project without the files whose name starts with `.env`, except examples such as `.env.example`, so the data of the student does not change.
- **The program needs git, uv, a network and Python 3.11 or newer.** It refuses a clone of `vcstage-template` that is not complete.

### The database

- **An update never changes the database or adds a Migration.** So a new publication must work with the old tables, the old pages and the old `agents.json` of the students. A change that cannot do this needs its own ticket.

## Considered options

- **Merge `vcstage-template` with git.** Rejected: the two histories have no common commit, so git cannot see who changed a file. A merge also touches the files of the student, and its conflicts are hard to read for a student who does not write code.
- **Compare with the first commit of the project, without a version file.** Rejected: a project from a ZIP file has no such commit, and after one update the first commit is no longer the right version.
- **Only written git steps for the Coding Agent.** Rejected: each Coding Agent could do them in a different way, and we could not test them.
- **Replace all 範本檔案 without a question.** Rejected: students can change `shell/` and `db.js` freely, and they would lose that work.
- **Give the tests to the students, so that they can see what a change broke.** Rejected: Vans chose 恢復原本的 in place of this on 2026-12-22. `tests/` stays in vcstage.
- **Restore the program from the git history of the student.** Rejected: the student may have committed the broken program, and nobody knows which commit still works.
- **Stop for each project without a version file.** Rejected: the first publication has none, so no project from it could get an update.
- **Restore the newest version.** Rejected: it changes more than the broken files, as above.
- **Leave all of `stage/` alone.** Rejected because of `db.js` and `agent.js`, as above.
- **Add new Migrations of the template to the project.** Rejected: the student can have Migrations with the same numbers, and two Migrations with one number stop the database (ADR 0004).

## Consequences

- A correction in an example page or in `tools/add_note.py` does not reach a project that exists already.
- When we publish a new file that the table does not cover, somebody must decide who owns it. Without a decision it belongs to the student, and no update brings it.
- A project that did not come from `ddbaa84` and has no version file is compared with the wrong version. An update then combines or asks more than necessary, and 恢復原本的 can put back an old program.
- If a file name differs only in upper and lower case from an earlier publication, nothing is published until we change the name, because on Windows an update can delete the file.
- The version file and the history of `vcstage-template` must stay readable. If somebody rewrites that history, the update cannot find the old files.
- A combined file can have an error, and 「留著我的」 can leave an old file next to new ones. The update checks only that the app opens, not that each function works.
- The Coding Agent tells the student what is new from the differences between the two versions. We write no list of changes, so the text can miss something.
