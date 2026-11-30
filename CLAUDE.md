# S2Umi

Discord AI bot for the S2U (Hearts2Hearts fan) community. Tag `@S2Umi` → bot reads recent channel messages → Groq LLM → pastel embed reply (summary or answer). VI + EN.

## Commands
- Run: `.venv/bin/python -m s2umi` (needs `.env`, copy from `.env.example`)
- Self-check: `for t in test_history.py test_news.py test_bot.py; do .venv/bin/python $t || break; done` (no tokens needed; each prints `ok`)
- Install: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
- List Groq models on the account: `.venv/bin/python -c "import os,groq;from dotenv import load_dotenv;load_dotenv();print([m.id for m in groq.Groq(api_key=os.environ['GROQ_API_KEY']).models.list().data])"`

## Layout
- `s2umi/config.py`: all settings from env (`Config.from_env()`), default persona `DEFAULT_SYSTEM_PROMPT`; appends `knowledge.md` (HTML comments stripped) as `<facts>`. New setting → add field here + `.env.example` + README table.
- `s2umi/ai.py`: `AIClient.ask(system, user, turns)` (turns = earlier Q/A pairs as user/assistant messages); maps Groq errors to `AIError(kind)` with kind `rate_limit | auth | api`.
- `s2umi/history.py`: pure functions (no Discord/Groq imports): sanitize, `build_transcript`, `build_user_prompt`, `build_turns`. Keep it pure so `test_history.py` covers it.
- `s2umi/news.py`: three source groups, all RSS, no keys: Google News (`fetch_headlines`), H2H-only site feeds in `SITE_FEEDS` (Soompi, Koreaboo; equal share per site; allkpop returns 403 to bots), YouTube (official channel + SMTOWN filtered by `H2H_KEYWORDS`). `bot._news()` fetches all concurrently and shows whatever succeeded; `news_lang()` routes "tin tức / tin mới / tin gì / bản tin" → vi, "news" → en. No Groq call. Keep bare "tin" out of the regex ("tóm tắt tin nhắn" must stay a summary). `parse_feed` is pure, covered by `test_news.py`.
- `s2umi/bot.py`: `discord.Client` + `app_commands.CommandTree`. Three entry points share `_gate()` (perms → allowlist → cooldown) and the actions `_answer()` / `_news()` (return an embed, never raise; refund cooldown on our errors):
  - `on_message`: mention (user OR bot's managed role) or reply to a bot message (cached `resolved` only, never fetch per reply) → `_reply_chain()` walks up to 3 Q/A turns.
  - Slash `/tomtat`, `/hoi`, `/tintuc` in `setup_hook` (synced globally on start) → `_slash()` (ephemeral errors, `defer` then followup).
- Win alerts: `news.win_show(title)` (pure, H2H must be the winner: name before "win", before any "; Performances By"; KO needs 하츠투하츠 + 1위/트로피 + show name) → `bot.win_loop` (`tasks.loop`, only if `WIN_ALERT_CHANNEL_ID`): first run primes, then 1 post per show per 3 days, wins older than 2 days ignored. In-memory state.
- Link follow-ups: on a reply, `history.shared_links()` posts URLs from the answer as plain content (Discord unfurls YouTube) but ONLY URLs that appeared in earlier bot answers of the chain, never model-invented ones.
- Reddit is not used: unauthenticated RSS returns 429, and no H2H subreddit was found.
- `knowledge.md`: verified H2H facts; edit this, not the prompt, when the group's info changes. Copied into the Docker image.
  - Duo lines must keep the shape `- A & B: Name1 / Name2 (note). facts...`: `history.parse_duos()` reads them so a duo name typed in any case ("hanaz") gets a lookup hint in `<request>` (the model misses lowercase names). Fan-sourced (Namuwiki 멤버 간 케미, fandom wiki).
- `ai.py` sends `reasoning_effort=low` to gpt-oss: on the default effort hidden reasoning can eat all of `max_tokens` → empty answer. Prompt is ~4k tokens with facts; Groq free TPM is 8k.

## Rules
- AI is called only when the bot is mentioned (Groq free tier: ~1000 req/day, 8000 tokens/min).
- Never hardcode or log tokens/keys. `.env` is gitignored; repo is public.
- Prompt-injection guard: chat log and request go inside `<chat_log>` / `<request>` tags; `sanitize()` strips those tags from user text. Don't remove it.
- Replies always use `AllowedMentions.none()`.
- User-facing bot messages are bilingual VI/EN, cute tone.
- Empty `ALLOWED_CHANNEL_IDS` = all channels (Discord perms still apply).

## Gotchas
- The LLM's training predates H2H's 2025 debut: facts about the group must come from `knowledge.md`.
- Groq retires models: a 404 `model_not_found` means change `GROQ_MODEL`. Current default `openai/gpt-oss-120b`.
- Bot gets no events from channels it can't View → silent "no response" is a Discord permission problem, not code.
- Only run one instance per token, or every mention gets answered twice.
- Message Content Intent must be enabled in the Discord Developer Portal.
- Deploy: Railway (Dockerfile, env vars in Variables) or VPS (Docker / systemd). See README.

## Git workflow (do this automatically, no need to ask)
After finishing any change that passes the self-checks:
1. Work on a branch, never directly on `main` (Railway auto-deploys `main`). Name it `feat/…`, `fix/…`, `docs/…` or `chore/…`.
2. Commit with a clear message (small, focused commits).
3. Push the branch to `origin`.
4. Open a PR into `main` with `gh pr create` (summary + how it was tested).
5. Do NOT merge the PR: the user reviews and merges, and merging deploys to Railway.
Never commit `.env`, `.env.*` (except `.env.example`), or any token/key; scan staged files before committing.
