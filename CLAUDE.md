# S2Umi

Discord AI bot for the S2U (Hearts2Hearts fan) community. Tag `@S2Umi` → bot reads recent channel messages → Groq LLM → pastel embed reply (summary or answer). VI + EN.

## Commands
- Run: `.venv/bin/python -m s2umi` (needs `.env`, copy from `.env.example`)
- Self-check: `.venv/bin/python test_history.py && .venv/bin/python test_news.py` (no tokens needed; each prints `ok`)
- Install: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
- List Groq models on the account: `.venv/bin/python -c "import os,groq;from dotenv import load_dotenv;load_dotenv();print([m.id for m in groq.Groq(api_key=os.environ['GROQ_API_KEY']).models.list().data])"`

## Layout
- `s2umi/config.py`: all settings from env (`Config.from_env()`), default persona `DEFAULT_SYSTEM_PROMPT`. New setting → add field here + `.env.example` + README table.
- `s2umi/ai.py`: `AIClient.ask()`; maps Groq errors to `AIError(kind)` with kind `rate_limit | auth | api`.
- `s2umi/history.py`: pure functions (no Discord/Groq imports): sanitize, `build_transcript`, `build_user_prompt`. Keep it pure so `test_history.py` covers it.
- `s2umi/news.py`: Google News RSS headlines; `news_lang()` routes "tin tức / tin mới / tin gì / bản tin" → vi, "news" → en. No Groq call. Keep bare "tin" out of the regex ("tóm tắt tin nhắn" must stay a summary). `parse_feed` is pure, covered by `test_news.py`.
- `s2umi/bot.py`: `discord.Client` subclass; `on_message` flow: mention check (user OR bot's managed role) → perms → allowlist → cooldown → news? (`_send_news`) : history → AI → embed.

## Rules
- AI is called only when the bot is mentioned (Groq free tier: ~1000 req/day, 8000 tokens/min).
- Never hardcode or log tokens/keys. `.env` is gitignored; repo is public.
- Prompt-injection guard: chat log and request go inside `<chat_log>` / `<request>` tags; `sanitize()` strips those tags from user text. Don't remove it.
- Replies always use `AllowedMentions.none()`.
- User-facing bot messages are bilingual VI/EN, cute tone.
- Empty `ALLOWED_CHANNEL_IDS` = all channels (Discord perms still apply).

## Gotchas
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
