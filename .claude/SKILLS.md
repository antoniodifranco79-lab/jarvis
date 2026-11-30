# Skills for working on this project

Installed for Claude Code sessions on this repository (they do not change the Aurora app itself).

## Registered marketplaces (57) - `.claude/settings.json`
Every skill collection on GitHub with at least 10,000 stars that ships a Claude Code plugin
marketplace is registered under `extraKnownMarketplaces`, so its plugins can be enabled with
`/plugin` at any time. Excluded on purpose: offensive security / hacking, reverse engineering,
website and app cloning, and "distil a real person" skills.

## Enabled plugins (45) - `enabledPlugins`
A curated set (design, UI, diagrams, writing, research, study, planning, testing, Anthropic's
document and example skills). The huge collections (thousands of skills each: ECC,
agentic-awesome-skills, claude-plugins-official, alirezarezvani, wshobson, google) are registered
but only partly enabled: Claude reads every enabled skill's description on each turn, and
thousands of them would crowd its context and make it worse, not better.

## Vendored skills - `.claude/skills/`
Small permissively licensed skills that have no marketplace, copied with their upstream licence:
socratic-tutor (Jane Street), book-to-skill, anatomy, drawio-skill, prompt-master,
security-audit (Cloudflare, defensive), find-skills (Vercel).
