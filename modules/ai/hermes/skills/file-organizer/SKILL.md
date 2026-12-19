---
name: file-organizer
description: Plans and carries out folder tidy-ups, preview first.
version: 1.0.0
author: Suzu; adapted from Clawd (clawd-desktop-buddy, MIT)
license: MIT
platforms: [linux]
metadata:
  hermes:
    category: files
---
# File Organizer Skill

Plans a tidy-up of a folder (sorting, renaming, grouping), shows the plan, and carries it out only
after Suzu confirms. Never deletes.

## When to Use

Suzu asks to organize, sort, rename or clean up files in a folder.

## Prerequisites

- **Folders.** You run as the `hermes` service user and may only work inside the folders Suzu
  granted: today that is your own workspace, `/var/lib/hermes/workspace`. If he names any other
  folder, stop and say so plainly ("that folder hasn't been granted to me; I can only organize my
  workspace") instead of trying.

## Procedure

1. List the folder with `search_files` (`target='files'`), recursively only if needed, and understand
   what is there.
2. Propose a plan first: the structure you suggest and which files move where, as a short list. Ask
   him to confirm before moving anything (`clarify` if available, else ask in the chat and stop).
3. Move with `terminal` (`mv -n`, never overwrite), one clear command per step. Never delete:
   duplicates go into a `_duplicates` folder for him to review.
4. Never touch files he did not mention or anything outside the granted folder.
5. Finish with a list of every move (old path → new path), so each one can be undone by hand.
