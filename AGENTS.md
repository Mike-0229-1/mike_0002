# VCStage

The Agent Builder student project template: the left menu, the stage in the middle,
and the student's agent on the right. We develop it in this repo. Students do not use this repo:
they make their project from the public repo `vcstage-template`, with "Use this template" on GitHub.

This file, `CLAUDE.md`, `GLOSSARY.md`, `docs/`, `publish/` and `tests/test_publish_template.py` are for the teacher
and the teacher's agents only. Students do not get them. They get the other files in `tests/`.

## Publish to the students

`publish/student-files.txt` lists the files that students get. A file that is not in the list stays here.
Do not change files in `vcstage-template`: the next publish writes over them.

1. Merge the change into `master` and try it.
2. Run `uv run python -m publish.template`. It lists the files that are new, changed or deleted. It does not publish.
   It makes the copy in a temporary folder and checks it there:
   - The copy has only listed files.
   - `SETUP.md` has no section 「給老師」, and no file has the words "Claude Code".
   - `uv run app` opens.
3. Show the list to the user. An agent stops here.
4. The user runs the command that step 2 printed at the end. It has `--push`, and it publishes the same commit.
   Then it does the checks again on the published copy.

When you add a file or a folder that students need, add it to the list. A new file in a listed folder goes along.

## Agent skills

### Issue tracker

Issues and specs live in Jira, in the default project of your `jira init`, used through
the `jira` CLI, with the label `vcstage`. Code and pull requests stay on GitHub.
When you start or finish a ticket, move its status as in **Ticket lifecycle**.
See `docs/agents/issue-tracker.md`.

### Triage labels

Five canonical labels, each string equal to its role name. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one root `GLOSSARY.md` and `docs/adr/`. See `docs/agents/domain.md`.

## The vcstage skill

The vcstage skill tells the Remote Agent and the Coding Agent the rules of this project.
This repo holds its source code. The skill is not in `vanscoding-skills` any more.

- The skill has one copy: `.agents/skills/vcstage/`. Do not add a copy in `.claude/skills/`.
- `SKILL.md` has only what an agent needs each time. Keep in it what the agent must not do, and what it must
  ask the user first. The other steps are in `references/`. The table in section 2 of `SKILL.md` says when
  to read each file.
- `tools/README.md` and `agents/README.md` are for the student. Put rules for the Coding Agent in the skill.
- Students get the skill in `vcstage-template`. Keep `.agents/skills/` in `publish/student-files.txt`.
- When a change in this repo changes a rule in the skill, change the skill in the same PR.
  Then increase `version` and set `updated` in the front matter of `SKILL.md`.
- The Agent Builder platform uses the skill for the Remote Agent. To update it there, package
  the whole folder `.agents/skills/vcstage/` from `origin/master`, with `references/`, and upload it again.

## The Matt Pocock skills

The other folders in `.agents/skills/` are skills from `mattpocock/skills` (MIT). The Coding Agent of
the student uses them to develop the stage. Students get them in `vcstage-template`,
without the four skills for JavaScript projects that `publish/student-files.txt` takes out. These are the rules:

- The source is commit `d65391149dbb5fe76478e76fa8d5122b2aa5a70e`. The license is
  `.agents/skills/LICENSE-mattpocock-skills.txt`.
- Do not change the text of these skills. Keep them only in `.agents/skills/`, not in `.claude/skills/`.
- `claude-handoff` and `git-guardrails-claude-code` are not here, because each works with only one tool.

To update these skills:

1. Read the list and the commit in `skills-lock.json` of the Home Repo. The Home Repo also has skills from
   other sources. Do not copy those.
2. Copy each folder in the list from the Home Repo's `.agents/skills/`, without the two skills above.
3. Change the commit in this section.
