# VCStage

The Agent Builder student project template: the left menu, the stage in the middle,
and the student's agent on the right. Students download this repo.

This file, `CLAUDE.md` and `docs/` are for the teacher and the teacher's agents only.
`.gitattributes` keeps them out of the download zip.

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

- The skill has two copies: `.claude/skills/vcstage/SKILL.md` and `.agents/skills/vcstage/SKILL.md`.
  Keep the two copies identical.
- Students get the skill in the download zip. Do not add these folders to `.gitattributes`.
- When a change in this repo changes a rule in the skill, change the skill in the same PR.
  Then increase `version` and set `updated` in the front matter of both copies.
- The Agent Builder platform uses the skill for the Remote Agent. To update it there, package
  `.claude/skills/vcstage/` from `origin/master` and upload it again.
