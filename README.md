# Claude Design Skills Pack — 66 skills

Curated from the repos behind novitckii.com's "42 Claude Design Skills" list,
plus Anthropic's official design skills. Sources: anthropics/skills,
pbakaus/impeccable, Leonxlnx/taste-skill, delphi-ai/animate-skill,
Owl-Listener/ai-design-skills.

## Install (Mac, Terminal)

Unzip, then copy the core set into Claude Code's global skills folder:

    mkdir -p ~/.claude/skills
    cp -r core/* ~/.claude/skills/

That's it. New Claude Code sessions will pick them up. Check with /skills
inside Claude Code.

## What's in core/ (install all six)

- frontend-design — Anthropic's base taste layer. Stops purple gradients
  and Inter-font sameness.
- animate — Emil Kowalski's motion principles. Durations, easing, what
  not to animate.
- theme-factory — design tokens. Colours and spacing come from a system,
  not one-off hex values.
- canvas-design — posters, og-images, visual assets.
- web-artifacts-builder — multi-component web app structure.
- webapp-testing — Claude tests its own UI output.

## What's in extras/ (do NOT bulk-copy these)

Every installed skill's description loads into every session, so 65 at
once wastes context and the taste layers contradict each other.

- taste-alternatives/ — 13 competing style layers (impeccable,
  taste-skill, minimalist, brutalist, soft, brandkit, etc). Run ONE at a
  time alongside core, or swap it in for frontend-design. To try one:
      cp -r extras/taste-alternatives/impeccable ~/.claude/skills/
  To remove: delete its folder from ~/.claude/skills.
- ai-product-design/ — the 42-skill set for designing AI products
  (guardrails, conversation patterns, prompt architecture, evaluation).
  Relevant to Jarvis-type projects, not websites. Copy individual
  folders in when a project needs them.
- anthropic-creative/ — brand-guidelines and algorithmic-art.
- video/ — watch-reels, which lets Claude watch Instagram reels and other
  short videos. Based on farzaliyevramil/watch-instagram (MIT).

## Per-project instead of global

To scope skills to one project (e.g. the Coffee Afrique repo), copy into
<project>/.claude/skills/ instead of ~/.claude/skills/.

## One thing this zip can't do

The screenshot feedback loop needs the Playwright MCP server, which is a
separate install. In Terminal:

    claude mcp add playwright -s user -- npx @playwright/mcp@latest
