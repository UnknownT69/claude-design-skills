# watch-reels

Send Claude an Instagram reel. It watches it, tells you what's in it and why it holds attention, and can plan your own version on the same format.

It works for any subject: cooking, fitness, small business, travel, gaming, comedy, teaching. TikToks, YouTube Shorts and video files work too.

## What's new in this version

This is built on [watch-instagram](https://github.com/farzaliyevramil/watch-instagram) by Ramil Farzaliyev. He wrote the original: downloading a reel, finding the cuts, picking the frames and writing the report. watch-reels keeps that and adds:

| | watch-instagram | watch-reels |
|---|---|---|
| Plan your own version of a reel | No | Yes, with "steal the format" |
| Frames per reel, by default | Up to 16 | Up to 40, so quick cuts aren't missed |
| Pacing figures | Number of cuts | Shot length, cuts in the first 3 seconds, talking speed |
| Speech and frames | Two separate lists | One timeline |
| Subtitles file | No | Yes |
| Several reels at once | No | Yes |
| Reading a reel through Chrome, with no download | No | Yes, picture only |
| Setup | Homebrew, a setup script and a model download | Installs itself on the first run |
| Default speech model | About 1 GB | About 200 MB |

In a test clip with 30 quick shots, the original limit of 16 frames missed nearly half of them. This version caught all 30.

His is still the better pick for difficult audio, because its default speech model is bigger. Here, `--quality small` gets a larger model than the default.

## What you can ask

Paste a link or attach a video, then say what you want:

- "What's this about?"
- "Steal the format of this for my bakery."
- "Why does this one work?"
- "Here's my clip. Where does it drag?"
- "What do these three reels have in common?"
- "Is this true?"
- "Make subtitles for this."

If you send a reel with no question, you get a short summary.

## Steal the format

You get three things back:

1. **Why it works.** The hook, pacing, text on screen, sound and ending, with timestamps.
2. **The skeleton.** The reel beat by beat with the topic taken out, so you can reuse it for anything.
3. **Your script.** A shot-by-shot plan about your subject, two more opening lines to test, and a caption.

It takes the structure and leaves the other creator's words and footage alone.

## Install

### Claude Code (Mac, Windows, Linux)

You need Python 3.10 or newer from [python.org](https://www.python.org/downloads/). Copy the `watch-reels` folder into `.claude/skills` in your home folder. On Mac or Linux:

    mkdir -p ~/.claude/skills
    cp -r watch-reels ~/.claude/skills/

Start a new session and paste a link. The first run installs what it needs, including a speech model of about 200 MB. There are no API keys. Downloading and transcribing happen on your computer, and Claude then reads the frames and transcript.

### The Claude app (iPhone, Android, desktop, web)

Zip the `watch-reels` folder and upload it to Claude as a skill. Attached videos then work, with picture and speech. For links, choose one:

- **Through Chrome.** Keep Chrome open on a computer with the Claude extension. Claude plays the reel there and reads the frames. You can send the link from your phone. It takes seconds, but there's no sound.
- **Without a computer.** On claude.ai in a web browser, open Settings, then Capabilities, and allow `*.instagram.com`, `*.cdninstagram.com` and `*.fbcdn.net`. Then start a new chat. This needs a paid plan, and on Team and Enterprise an admin does it. Instagram may still refuse the download.

## What works where

| | Picture | Speech |
|---|---|---|
| Attached video, any device | Yes | Yes |
| Link in Claude Code | Yes | Yes |
| Link through Chrome | Yes | No |
| Link in the Claude app, sites allowed | If Instagram allows it | If Instagram allows it |

## What it can't do

- Hear tone of voice or name a song. It gets the words, plus rough labels such as "(Music)".
- Promise views. It can't see watch time, so the breakdown is Claude's opinion of what's in the reel.
- Open private posts by itself. It never reads your browser's login cookies.
- Always get the download. Instagram blocks some, and automated downloading may be against its terms.

## Tested so far

- On Linux: video files with speech, music, fast cuts and no sound, and a plain video link.
- In Chrome on Windows: one real Instagram reel, 36 seconds long, read in about 3 seconds without logging in. The Chrome script has been tidied since then and retested only on sample videos.
- Not tested yet: downloading from Instagram, and running the script on macOS or Windows.

If something breaks, open an issue and say which device you used.

## Credit and licence

Original work by Ramil Farzaliyev: [watch-instagram](https://github.com/farzaliyevramil/watch-instagram). MIT licence. See [LICENSE](LICENSE), which keeps his notice.
