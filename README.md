# ✺ Claude Code Recap

A "Wrapped" for your year with Claude Code: active hours, messages, tokens, favorite tools, golden hour,
best streak, signature words, a **filler-word counter** ("please", "thanks", "can you...", "just"...)
and a personality profile.

Everything is computed **locally** from your Claude Code transcripts (CLI, IDE extensions and the
desktop app's Code tab, all stored in `~/.claude/projects/**/*.jsonl`). Nothing is sent anywhere,
and running it uses no tokens. Conversations from claude.ai chat are not included.

## Usage

```bash
python recap.py --name "Your name" --anonymize          # generates docs/index.html
python recap.py --year 2027 --name "Your name"          # force the year
python recap.py --demo                                  # preview with fake data
```

Useful options: `--no-words` (hide your most-used words), `--anonymize` (hide project names),
`--out folder` (output folder, `docs` by default). Python 3.8+, no dependencies.

### Several computers

On **each** PC, export the aggregates (timestamps and counters, never the text of your prompts):

```bash
python recap.py --year 2027 --dump pc-home.json
```

Copy the other PC's file to the first one and merge:

```bash
python recap.py --year 2027 --name "Your name" --anonymize --merge pc-work.json
```

The PC you run this on is counted automatically, just add the files from the others.

## Shareable image

The last card has **Story image** (1080×1920) and **Square** (1080×1080) buttons that download a PNG
of your profile and key numbers, ready to post. On phones that support it, a **Share** button opens
the native share sheet. The image is drawn in your browser, nothing is uploaded.

## Filler words

The recap counts polite or padding phrases in your prompts, in English and French: thanks, please,
"can you / could you", "I was wondering...", hello/hi, sorry, and softeners like "just" or "actually".
It shows the total, the share of your words, and the tokens you could have saved. The list lives in
`FILLERS` at the top of `recap.py`, so you can add your own.

## Publish on GitHub Pages

1. Generate your page with `--anonymize` (and `--no-words` if you want), open `docs/index.html` to check it.
2. Create a repo, push the folder, then *Settings → Pages → Deploy from a branch → `main` / `/docs`*.
3. Your page is live at `https://<username>.github.io/<repo>/`.

## Privacy

The published page only contains **aggregate counters** (never the text of your prompts or files).
Review `docs/stats.json` before publishing: it is exactly what's visible. Project names and signature
words are the only slightly personal data, hence the options above. Don't publish `--dump` files.
