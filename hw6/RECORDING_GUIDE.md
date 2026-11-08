# Record once, under five minutes

Who did what:

- **OpenAI Codex** (ChatGPT Work mode) built the committed `app.py` and
  `test_app.py` and wrote the replay prompt.
- **Claude Code** does the on-camera replay in the empty `hw6/replay/`
  folder. Its output is new and may differ from the Codex files.

Do not say Claude Code built the original. Do not say the earlier
preparation was an on-camera replay.

## Before recording (off camera)

1. Log in to the Claude Code CLI: run `claude`, then `/login`, then `/exit`.
2. Check `hw6/replay/` is empty (`dir` shows nothing).
3. Put the replay prompt (from `prompts.txt`) where you can copy it.
4. Use only fake examples. Close other windows. Turn on mic and webcam.
5. Make the terminal font large so screenshots are readable.

## 0:00-0:25 - Intro and repo

Say: "I'm Dwain Nicholson. OpenAI Codex built this offline Python password
checker. Now I will replay the build with Claude Code from the same prompt."

```powershell
cd "D:\school\COT 4930\gensec-code"
git pull
git log --oneline -3
cd hw6
```

## 0:25-0:50 - Show prompts

```powershell
Get-Content prompts.txt
```

Say: the first two lines are my real messages to Codex. The longer replay
prompt is a spec Codex wrote from the approved design. Point at the
security rules.

## 0:50-2:50 - Claude Code replay

```powershell
cd replay
dir
claude --setting-sources project,local
```

`dir` shows the folder is empty. `--setting-sources project,local` skips
your personal hooks, so the session stays on topic. Paste the replay
prompt. Approve each file write. Let Claude Code create `app.py` and
`test_app.py` and run its checks. Talk over the wait. When it finishes,
type `/exit`.

Do not run the committed Codex app and call it the replay. If the replay
runs too long, record a new take.

## 2:50-3:45 - Run the replay output

```powershell
dir
python -m unittest -v
python app.py --demo
python app.py
```

Show the Weak samples, the long candidate, and the overlength rejection.
At the hidden prompt, type a fake value (example: `PurpleTiger!Lamp42`).
Say why it does not show on screen. If Claude Code used a different run
command, use its command.

## 3:45-4:40 - Security and limits

Say in your own words: "It runs offline and doesn't save or print the input.
It doesn't take passwords as command-line arguments and never runs what is
typed. It rejects control characters and bad lengths. The rating is a simple
heuristic. The common-password list is small, there is no breach database,
and it can miss predictable long phrases. Python can't promise to clear
strings from memory. A stronger label doesn't mean a password is safe."

## 4:40-4:55 - Close

Say: "Codex built the original. Claude Code rebuilt it from the same prompt
on camera. Tests pass and the demo runs. Thanks."

## Finish after recording

1. Upload to YouTube as Unlisted. Check playback in an incognito window.
   Keep it no longer than five minutes.
2. Put the actual URL alone in `hw6/screencast_url.txt`.
3. Add the screenshots and URL to the Word draft (or required course
   template). Export PDF.
4. Commit and push `replay/`, the screenshots, and the URL.
5. Upload the PDF to the Homework Canvas page before its deadline.

Check the real due date on Canvas.
