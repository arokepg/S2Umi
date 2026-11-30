"""Discord side: mentions, replies, slash commands, allowlist, cooldown, permissions, pastel embeds."""
import asyncio
import itertools
import logging
import re
import time
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import tasks

from . import knowledge
from .ai import AIClient, AIError
from .config import Config
from .history import Msg, build_transcript, build_turns, build_user_prompt, shared_links
from .news import H2H_KEYWORDS, MUSIC_SHOWS, fetch_wins, SMTOWN_CHANNEL_ID, fetch_headlines, fetch_site_articles, fetch_videos, merge, news_lang

log = logging.getLogger(__name__)

PASTELS = itertools.cycle([0xFFB7D5, 0xC8B6FF, 0xB5EAD7, 0xFFDAC1])
ERROR_COLOR = 0xFFC9C9
EMBED_LIMIT = 4096
NO_PINGS = discord.AllowedMentions.none()
MAX_REPLY_TURNS = 3


def make_embed(text: str, footer: str | None = None, color: int | None = None) -> discord.Embed:
    if len(text) > EMBED_LIMIT:
        text = text[: EMBED_LIMIT - 1] + "…"
    embed = discord.Embed(
        title="💌 S2Umi", description=text, color=color or next(PASTELS),
        timestamp=discord.utils.utcnow(),
    )
    if footer:
        embed.set_footer(text=footer)
    return embed


def error_embed(text: str) -> discord.Embed:
    return make_embed(text, color=ERROR_COLOR)


class S2Umi(discord.Client):
    def __init__(self, config: Config):
        intents = discord.Intents.default()
        intents.message_content = True  # privileged: enable in the Developer Portal
        super().__init__(intents=intents, allowed_mentions=NO_PINGS)
        self.config = config
        self.ai = AIClient(config.groq_api_key, config.groq_model, config.max_response_tokens, config.groq_fallback_model)
        self.tree = app_commands.CommandTree(self)
        # ponytail: in-memory per-user cooldown, resets on restart; fine for one process
        self._last_used: dict[int, float] = {}
        # ponytail: in-memory win dedupe (show id → win time); the first check after a start only
        # records existing wins, so restarts don't re-announce. A win reported while the bot is down is skipped.
        self._wins_seen: dict[str, list] = {}
        self._wins_primed = False

    # ---------- lifecycle ----------

    async def setup_hook(self) -> None:
        tree = self.tree

        @tree.command(name="tomtat", description="Tóm tắt cuộc trò chuyện gần đây / Summarize recent chat")
        @app_commands.guild_only()
        async def tomtat(interaction: discord.Interaction) -> None:
            await self._slash(interaction, request="")

        @tree.command(name="hoi", description="Hỏi S2Umi về cuộc trò chuyện hoặc Hearts2Hearts / Ask S2Umi")
        @app_commands.describe(cau_hoi="Câu hỏi của bạn / Your question")
        @app_commands.guild_only()
        async def hoi(interaction: discord.Interaction, cau_hoi: app_commands.Range[str, 1, 500]) -> None:
            await self._slash(interaction, request=cau_hoi)

        @tree.command(name="tintuc", description="Tin mới nhất về Hearts2Hearts / Latest Hearts2Hearts news")
        @app_commands.describe(ngon_ngu="Ngôn ngữ / Language")
        @app_commands.choices(ngon_ngu=[
            app_commands.Choice(name="Tiếng Việt", value="vi"),
            app_commands.Choice(name="English", value="en"),
        ])
        @app_commands.guild_only()
        async def tintuc(interaction: discord.Interaction, ngon_ngu: app_commands.Choice[str] | None = None) -> None:
            await self._slash(interaction, lang=ngon_ngu.value if ngon_ngu else "vi")

        # ponytail: global sync on every start; fine for one bot, Discord rate-limits only heavy use
        synced = await tree.sync()
        log.info("Synced %d slash commands", len(synced))

        if self.config.win_alert_channel_id:
            self.win_loop.change_interval(minutes=self.config.win_check_minutes)
            self.win_loop.start()
            log.info("Win alerts → channel %s every %d min", self.config.win_alert_channel_id, self.config.win_check_minutes)

    # ---------- music-show win alerts ----------

    @tasks.loop(minutes=30)
    async def win_loop(self) -> None:
        try:
            wins = await fetch_wins()
        except Exception as e:  # never let the loop die
            log.error("Win check failed: %r", e)
            return
        fresh = []
        now = discord.utils.utcnow()
        for show, h in sorted(wins, key=lambda w: w[1].published):
            seen = self._wins_seen.setdefault(show, [])
            # several outlets report the same win over ~2 days: one announcement per show per 3 days
            if any(abs(h.published - t) < timedelta(days=3) for t in seen):
                continue
            seen.append(h.published)
            if self._wins_primed and now - h.published < timedelta(days=2):
                fresh.append((show, h))
        self._wins_primed = True
        if not fresh:
            return
        channel = self.get_channel(self.config.win_alert_channel_id)
        if channel is None:
            log.warning("WIN_ALERT_CHANNEL_ID %s not found / not visible", self.config.win_alert_channel_id)
            return
        for show, h in fresh:
            name = MUSIC_SHOWS[show][0]
            title = discord.utils.escape_markdown(h.title).replace("[", "(").replace("]", ")")
            embed = make_embed(
                f"🏆 **Chúc mừng Hearts2Hearts giành cúp trên {name}!** 🎉\n"
                f"S2U ơi ăn mừng thôi 💗✨ / Congrats on the {name} win!\n\n[{title}]({h.link})",
                footer=f"S2Umi • {h.source}" if h.source else "S2Umi")
            try:
                await channel.send(embed=embed, allowed_mentions=NO_PINGS)
                log.info("Announced %s win: %s", name, h.title)
            except discord.HTTPException as e:
                log.warning("Failed to post win alert: %s", e)

    @win_loop.before_loop
    async def _before_win_loop(self) -> None:
        await self.wait_until_ready()

    async def on_ready(self) -> None:
        log.info("Logged in as %s (%s)", self.user, self.user.id)
        if not self.config.allowed_channel_ids:
            log.info("ALLOWED_CHANNEL_IDS is empty: S2Umi answers in every channel it can see.")

    # ---------- shared checks ----------

    def _allowed(self, channel: discord.abc.Messageable) -> bool:
        ids = self.config.allowed_channel_ids
        if not ids:  # empty = every channel the bot can see (Discord permissions still apply)
            return True
        return channel.id in ids or getattr(channel, "parent_id", None) in ids  # threads inherit

    def _cooldown_left(self, user_id: int) -> float:
        last = self._last_used.get(user_id)
        if last is None:
            return 0
        return max(0.0, self.config.cooldown_seconds - (time.monotonic() - last))

    def _gate(self, channel, guild: discord.Guild, user_id: int, *, need_history: bool, need_embeds: bool) -> str | None:
        """Returns an error text to show the user, or None and starts the user's cooldown."""
        perms = channel.permissions_for(guild.me)
        required = []
        if need_history:
            required += [("View Channel", perms.view_channel), ("Read Message History", perms.read_message_history)]
        if need_embeds:
            required.append(("Embed Links", perms.embed_links))
        missing = [name for name, ok in required if not ok]
        if missing:
            return f"🥺 S2Umi thiếu quyền / missing permissions: **{', '.join(missing)}**"
        if not self._allowed(channel):
            return "Mình chưa được phép đọc kênh này nha 🥺\nI'm not allowed to read this channel."
        left = self._cooldown_left(user_id)
        if left > 0:
            return f"Đợi mình {left:.0f}s nữa nha ⏳ / Please wait {left:.0f}s 💗"
        self._last_used[user_id] = time.monotonic()
        return None

    # ---------- actions (return an embed, never raise) ----------

    async def _answer(self, channel, before: discord.Message | None, request: str, user_id: int,
                      chain: list[tuple[str, str]] = (), asker: str = "") -> discord.Embed:
        try:
            history = [
                Msg(m.author.display_name, m.content, m.created_at, m.author.bot)
                async for m in channel.history(limit=self.config.history_limit, before=before)
            ]
            history.reverse()  # history() yields newest first
            transcript, used = build_transcript(history, self.config.max_context_chars)
            # facts for this question and the earlier questions of the reply chain ("tiếp đi" keeps the topic)
            topic = " ".join([request, *(q for q, _ in chain)])
            names = knowledge.pick(self.config.knowledge, topic, self.config.duos)
            log.info("Facts sent: %s", ", ".join(names) or "none")
            system = self.config.system_prompt + knowledge.facts_block(self.config.knowledge, names)
            answer = await self.ai.ask(
                system, build_user_prompt(transcript, request, asker, self.config.duos,
                                          knowledge.parse_names(self.config.knowledge.get("core", ""))), build_turns(chain, MAX_REPLY_TURNS))
        except discord.Forbidden:
            log.warning("Forbidden reading history in #%s (%s)", channel, channel.id)
            self._last_used.pop(user_id, None)
            return error_embed("🥺 Mình không đọc được lịch sử kênh này / can't read history here.")
        except AIError as e:
            log.error("AI error: %s", e)
            self._last_used.pop(user_id, None)  # don't punish the user for our error
            return error_embed({
                "rate_limit": "S2Umi hơi mệt rồi, thử lại sau xíu nha 💗\nI'm being rate limited, try again soon!",
                "auth": "S2Umi đang gặp lỗi cấu hình, báo admin giúp mình nha 🛠️",
            }.get(e.kind, "Ui, có lỗi khi nghĩ câu trả lời 😵 Thử lại sau nhé! / Something went wrong, try again later."))
        turns = f" • 💬 lượt {len(chain) + 1}" if chain else ""
        # ponytail: last_model is shared state; two answers finishing at once could swap the label, harmless
        backup = " • dự phòng" if self.ai.last_model != self.ai.model else ""
        return make_embed(answer, footer=f"S2Umi • đọc {used} tin nhắn{turns}{backup} • reply để hỏi tiếp")

    async def _videos(self) -> list:
        """Official H2H channel + SMTOWN uploads that name the group, merged."""
        jobs = [fetch_videos(SMTOWN_CHANNEL_ID, 5, H2H_KEYWORDS)]
        if self.config.youtube_channel_id:
            jobs.append(fetch_videos(self.config.youtube_channel_id))
        results = await asyncio.gather(*jobs, return_exceptions=True)
        ok = [r for r in results if not isinstance(r, BaseException)]
        if not ok:
            raise results[0]
        return merge([h for r in ok for h in r], 5)

    async def _news(self, lang: str, user_id: int) -> discord.Embed:
        results = await asyncio.gather(
            fetch_headlines(self.config.news_query, lang, 4), fetch_site_articles(4), self._videos(),
            return_exceptions=True)
        for r in results:
            if isinstance(r, BaseException):  # network / HTTP / bad XML: that source is unavailable
                log.error("News fetch failed: %r", r)
        if all(isinstance(r, BaseException) for r in results):
            self._last_used.pop(user_id, None)
            return error_embed("Ui, mình chưa lấy được tin tức lúc này 😵 Thử lại sau nhé! / Couldn't fetch news, try again later.")
        news, sites, videos = ([] if isinstance(r, BaseException) else r for r in results)
        if not (news or sites or videos):
            return make_embed("Chưa thấy tin mới nào 🥺 / No news found.")

        vi = lang == "vi"
        sections = [
            ("📰 Báo chí" if vi else "📰 Articles", news),
            ("💫 Trang K-pop" if vi else "💫 K-pop sites", sites),
            ("▶️ YouTube (H2H + SMTOWN)", videos),
        ]
        body = "📰 Tin mới về Hearts2Hearts nè 💗" if vi else "📰 Latest Hearts2Hearts news 💗"
        for name, items in sections:
            if not items:
                continue
            block = f"\n\n**{name}**"
            for h in items:
                raw = h.title if len(h.title) <= 90 else h.title[:89] + "…"
                title = discord.utils.escape_markdown(raw).replace("[", "(").replace("]", ")")
                meta = " · ".join(x for x in (h.source, f"{h.published:%d/%m}" if h.published.year > 1 else "") if x)
                line = f"\n• [{title}]({h.link})\n  *{discord.utils.escape_markdown(meta)}*"
                if len(body) + len(block) + len(line) > EMBED_LIMIT - 50:  # never cut a link in half
                    break
                block += line
            body += block
        return make_embed(body, footer="S2Umi • Google News · Soompi · Koreaboo · YouTube")

    # ---------- mention / reply path ----------

    def _strip_mentions(self, message: discord.Message) -> str:
        text = re.sub(rf"<@!?{self.user.id}>", "", message.content)
        role = message.guild.self_role if message.guild else None
        if role is not None:
            text = text.replace(role.mention, "")
        return text.strip()

    async def _resolve(self, ref: discord.MessageReference | None, channel) -> discord.Message | None:
        if ref is None or ref.message_id is None:
            return None
        if isinstance(ref.resolved, discord.Message):
            return ref.resolved
        try:
            return await channel.fetch_message(ref.message_id)
        except discord.HTTPException:
            return None

    async def _reply_chain(self, message: discord.Message) -> list[tuple[str, str]]:
        """Walk user→bot reply links upward: [(question, bot answer), ...] oldest first."""
        chain = []
        current = message
        while len(chain) < MAX_REPLY_TURNS:
            bot_msg = await self._resolve(current.reference, current.channel)
            if bot_msg is None or bot_msg.author.id != self.user.id or not bot_msg.embeds:
                break
            answer = bot_msg.embeds[0].description or ""
            question_msg = await self._resolve(bot_msg.reference, current.channel)
            if question_msg is None:  # e.g. a slash-command answer: question isn't a message
                chain.append(("", answer))
                break
            chain.append((self._strip_mentions(question_msg), answer))
            current = question_msg
        chain.reverse()
        return chain

    def _is_reply_to_me(self, message: discord.Message) -> bool:
        ref = message.reference
        # only the cached `resolved` message: never fetch for every reply in the server
        return ref is not None and isinstance(ref.resolved, discord.Message) and ref.resolved.author.id == self.user.id

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        # Discord autocomplete often picks the bot's auto-created role "@S2Umi" instead of the user
        own_role = message.guild.self_role
        role_hit = own_role is not None and own_role in message.role_mentions
        if self.user not in message.mentions and not role_hit and not self._is_reply_to_me(message):
            return
        log.info("Mentioned by %s in #%s", message.author, message.channel)

        channel = message.channel
        perms = channel.permissions_for(message.guild.me)
        if not perms.send_messages:
            log.warning("No Send Messages permission in #%s (%s)", channel, channel.id)
            return
        error = self._gate(channel, message.guild, message.author.id, need_history=True, need_embeds=True)
        if error:
            # without Embed Links the error must be plain text
            kwargs = {"embed": error_embed(error)} if perms.embed_links else {"content": error}
            await self._safe_send(message, **kwargs)
            return

        request = self._strip_mentions(message)
        lang = news_lang(request)
        async with channel.typing():
            if lang:
                embed = await self._news(lang, message.author.id)
            else:
                chain = await self._reply_chain(message)
                embed = await self._answer(channel, message, request, message.author.id, chain, message.author.display_name)
        # "mở video thứ 2" on a news answer: post those links as plain text so Discord shows the player
        links = shared_links(embed.description or "", chain) if not lang else []
        await self._safe_send(message, embed=embed, content="\n".join(links) or None)

    async def _safe_send(self, message: discord.Message, **kwargs) -> None:
        try:
            await message.reply(mention_author=False, allowed_mentions=NO_PINGS, **kwargs)
        except discord.HTTPException as e:
            log.warning("Failed to reply in %s: %s", message.channel.id, e)

    # ---------- slash path ----------

    async def _slash(self, interaction: discord.Interaction, request: str = "", lang: str | None = None) -> None:
        log.info("/%s by %s in #%s", interaction.command.name if interaction.command else "?",
                 interaction.user, interaction.channel)
        channel = interaction.channel
        # interaction replies don't need Send Messages / Embed Links; only reading history does
        error = self._gate(channel, interaction.guild, interaction.user.id, need_history=lang is None, need_embeds=False)
        if error:
            await interaction.response.send_message(embed=error_embed(error), ephemeral=True)
            return
        await interaction.response.defer(thinking=True)
        if lang:
            embed = await self._news(lang, interaction.user.id)
        else:
            embed = await self._answer(channel, None, request, interaction.user.id, asker=interaction.user.display_name)
            if request:  # slash options aren't visible in chat, so show the question
                embed.description = f"**❓ {discord.utils.escape_markdown(request)}**\n\n{embed.description}"[:EMBED_LIMIT]
        try:
            await interaction.followup.send(embed=embed, allowed_mentions=NO_PINGS)
        except discord.HTTPException as e:
            log.warning("Failed to send followup in %s: %s", getattr(channel, "id", "?"), e)
