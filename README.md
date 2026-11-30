# 💌 S2Umi

Discord AI bot dễ thương cho cộng đồng S2U (fan Hearts2Hearts). Tag `@S2Umi` để bot đọc 100 tin nhắn gần nhất trong kênh và tóm tắt, hoặc hỏi bất cứ điều gì về cuộc trò chuyện. Hỗ trợ tiếng Việt và tiếng Anh, dùng Groq API (free tier).

## Cách dùng

| Bạn gõ | S2Umi làm |
|---|---|
| `@S2Umi` | Tóm tắt cuộc trò chuyện gần đây |
| `@S2Umi mọi người đang bàn gì về comeback?` | Trả lời dựa trên ngữ cảnh chat |
| `@S2Umi who suggested the fan event?` | Trả lời bằng tiếng Anh |
| `@S2Umi tin tức` / `@S2Umi có tin gì mới không` | Tin mới nhất về Hearts2Hearts: Google News (tiếng Việt), Soompi, Koreaboo, và video mới trên YouTube (kênh H2H + video H2H trên SMTOWN) |
| `@S2Umi news` | Tin mới nhất bằng tiếng Anh |
| *Reply* vào câu trả lời của S2Umi | Hỏi tiếp, bot nhớ tối đa 3 lượt trước trong chuỗi reply |
| *Reply* vào tin tức: `mở video youtube đầu tiên` | Bot gửi đúng link đó, Discord hiện luôn trình phát video / preview bài báo |
| `/tomtat` | Tóm tắt (slash command) |
| `/hoi cau_hoi:...` | Hỏi bất cứ gì |
| `/tintuc [ngon_ngu]` | Tin tức, chọn Tiếng Việt / English |

AI chỉ được gọi khi có người tag bot, nên không tốn quota khi kênh chỉ chat bình thường. Tin tức lấy trực tiếp từ RSS (Google News, Soompi, Koreaboo, YouTube), không gọi AI nên không tốn quota Groq.

## 1. Tạo bot Discord

1. Vào https://discord.com/developers/applications, chọn **New Application**, rồi mở **Bot** và **Reset Token** để lấy `DISCORD_TOKEN`.
2. Trong **Bot**, bật **Message Content Intent** (bắt buộc).
3. Mở **OAuth2 → URL Generator**: scope `bot` và `applications.commands` (để có slash command), quyền **View Channels, Send Messages, Read Message History, Embed Links**. Mở URL đó để mời bot vào server.

## 2. Lấy Groq API key

Tạo key tại https://console.groq.com/keys. Danh sách model ở https://console.groq.com/docs/models. Nếu model mặc định bị gỡ, đổi `GROQ_MODEL`.

## 3. Cấu hình

```bash
cp .env.example .env
```

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `DISCORD_TOKEN` | — | Token bot (bắt buộc) |
| `GROQ_API_KEY` | — | Groq key (bắt buộc) |
| `ALLOWED_CHANNEL_IDS` | trống | Để trống thì bot hoạt động ở mọi kênh, mọi server mà nó thấy. Nếu muốn giới hạn, điền danh sách ID kênh cách nhau bằng dấu phẩy (thread bên trong cũng được tính). Lấy ID: bật Developer Mode, chuột phải vào kênh và chọn Copy Channel ID |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Model AI |
| `GROQ_FALLBACK_MODEL` | `openai/gpt-oss-20b` | Model dự phòng khi model chính hết lượt (mỗi model có quota riêng); `off` để tắt |
| `HISTORY_LIMIT` | `100` | Số tin nhắn đọc (1–200) |
| `COOLDOWN_SECONDS` | `30` | Thời gian chờ giữa 2 lần hỏi của mỗi người |
| `MAX_CONTEXT_CHARS` | `12000` | Giới hạn độ dài ngữ cảnh gửi lên AI (giữ dưới giới hạn TPM của free tier) |
| `MAX_RESPONSE_TOKENS` | `800` | Độ dài tối đa câu trả lời |
| `SYSTEM_PROMPT` / `SYSTEM_PROMPT_FILE` | persona có sẵn | Ghi đè tính cách bot |
| `KNOWLEDGE_DIR` | `knowledge` | Thư mục thông tin về Hearts2Hearts; bot chỉ gửi phần câu hỏi cần |
| `YOUTUBE_CHANNEL_ID` | kênh `@hearts2hearts.official` | Kênh YouTube hiện trong tin tức. Đặt `off` để tắt |
| `WIN_ALERT_CHANNEL_ID` | trống (tắt) | ID kênh để bot tự đăng "🏆 Chúc mừng H2H giành cúp" khi có tin thắng show âm nhạc (Music Bank, M Countdown, Show Champion, Music Core, Inkigayo, The Show) |
| `WIN_CHECK_MINUTES` | `30` | Bao lâu kiểm tra tin thắng cúp một lần |
| `NEWS_QUERY` | `"Hearts2Hearts" OR 하츠투하츠` | Từ khoá tìm trên Google News |

## 4. Chạy local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m s2umi
```

Self-check (không cần token):

```bash
python test_history.py && python test_news.py && python test_bot.py && python test_knowledge.py
```

## Thông báo thắng cúp

Đặt `WIN_ALERT_CHANNEL_ID` (chuột phải kênh → Copy Channel ID) trong Railway Variables. Mỗi 30 phút bot đọc Google News (EN/KR) và Soompi. Khi có tiêu đề kiểu "Hearts2Hearts Takes 1st Win On M Countdown", bot đăng lời chúc mừng kèm link. Mỗi show chỉ báo 1 lần dù nhiều báo cùng đưa tin. Không tốn quota Groq. Lần kiểm tra đầu tiên sau khi khởi động chỉ ghi nhận các tin cũ, không đăng, nên deploy lại không bị đăng trùng. Bot cần quyền Send Messages + Embed Links ở kênh đó.

## Cập nhật thông tin Hearts2Hearts

Model AI được huấn luyện trước khi nhóm debut (2025) nên không biết nhiều về H2H. Bot dùng thư mục [knowledge/](knowledge) làm nguồn chính, chia theo chủ đề: `core.md` (luôn gửi: thông tin chính, cách gọi, mã số thành viên), `members.md`, `duos.md`, `music.md` (chỉ gửi khi câu hỏi nhắc tới). Nhờ vậy câu tóm tắt chỉ tốn khoảng một nửa token. Sửa file rồi push lên GitHub, Railway tự deploy. Comment `<!-- -->` trong file không được gửi cho AI.

Nếu slash command không hiện: đợi vài phút sau khi bot khởi động, hoặc mời lại bot với scope `applications.commands`.

## 5. Triển khai

### Railway
1. Đẩy repo lên GitHub (`.env` đã nằm trong `.gitignore`).
2. Trên Railway, chọn **New Project → Deploy from GitHub repo**. Railway sẽ tự dùng `Dockerfile`.
3. Vào tab **Variables** và thêm các biến giống trong `.env`.
4. Bot là worker nên không cần mở port hay domain.

### Linux VPS (Docker)
```bash
docker build -t s2umi .
docker run -d --name s2umi --restart unless-stopped --env-file .env s2umi
```

### Linux VPS (systemd)
```ini
# /etc/systemd/system/s2umi.service
[Unit]
Description=S2Umi Discord bot
After=network-online.target

[Service]
WorkingDirectory=/opt/s2umi
ExecStart=/opt/s2umi/.venv/bin/python -m s2umi
Restart=on-failure
User=s2umi

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl enable --now s2umi
```

## Cấu trúc

```
s2umi/
  __main__.py   # entrypoint
  config.py     # đọc biến môi trường + persona mặc định
  ai.py         # Groq client, chuẩn hoá lỗi (rate limit / auth / api)
  history.py    # lọc, làm sạch, cắt ngắn tin nhắn thành transcript
  news.py       # tin tức từ Google News, Soompi, Koreaboo + video YouTube (RSS)
knowledge/      # thông tin H2H chia theo chủ đề, bot chọn phần cần gửi
  bot.py        # xử lý mention, allowlist, cooldown, quyền, embed
```

## An toàn

- Token và key chỉ đọc từ biến môi trường.
- Chống prompt injection: lịch sử chat và câu hỏi được bọc trong `<chat_log>` / `<request>`. Tag giả do người dùng gõ sẽ bị xoá. System prompt dặn AI coi đó là dữ liệu, không phải lệnh.
- Bot không thể ping ai (`AllowedMentions.none()`), và `@everyone` / `@here` bị vô hiệu hoá.
- Bot báo rõ khi thiếu quyền Discord, khi bị rate limit, hoặc khi API lỗi. Lỗi phía bot không tính vào cooldown của người dùng.

## Mở rộng sau

Có thể thêm slash commands (chuyển sang `commands.Bot` + cogs), cấu hình riêng cho từng server, hay cache tóm tắt khi cần.
