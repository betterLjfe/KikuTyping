# KikuTyping trên Ubuntu

Bản này dành cho một người, một bộ sưu tập Anki. PC đẩy dữ liệu qua HTTPS, còn giao diện React và API FastAPI chạy chung origin. Sau khi đồng bộ, có thể tắt Anki và PC. Điện thoại vẫn cần Internet và server đang chạy.

## 1. Cài lần đầu

Cần Docker Compose v2, Python 3, unzip và quyền chạy Docker. Dùng tài khoản Ubuntu sở hữu thư mục triển khai. Không chạy script bằng sudo nếu tài khoản thông thường đã chạy được Docker.

```sh
unzip kikutyping-server.zip
cd kikutyping-server
cp .env.example .env
python3 scripts/credentials.py
```

Nhập hai lần mật khẩu riêng dài ít nhất 14 ký tự. Lưu token KikuSync hiện đúng một lần vào trình quản lý mật khẩu. Script ghi hash scrypt có salt và SHA-256 của token ngẫu nhiên vào .env, đặt UID/GID theo tài khoản hiện tại và tạo data. Không chia sẻ .env. Đổi PORT trong .env nếu 5174 bận.

**Nếu có lịch sử cũ, thực hiện bước 2 trước lần khởi động đầu tiên.** Sau đó chạy trong thư mục kikutyping-server.

```sh
docker compose up -d --build
docker compose ps
curl -f http://127.0.0.1:5174/healthz
```

Docker dùng frontend production đã build trong apps/web/dist. Dữ liệu được gắn từ ./data. Container tự khởi động lại theo unless-stopped. Cổng chỉ bind loopback. Dùng HTTPS qua tunnel để đăng nhập vì cookie có Secure, HttpOnly và SameSite=Lax. Phiên hết hạn sau 7 ngày. Đăng xuất tại /admin.

## 2. Giữ lịch sử từ bản localhost

Bản gốc lưu practice_sessions và practice_answers trong apps/server/practice.db, hoặc DB do DATABASE_URL trỏ đến. Không có lịch sử trong localStorage/IndexedDB. Tắt backend cũ, dùng SQLite Backup API trên PC để tạo bản sao mới. Ví dụ chạy từ thư mục gốc dự án bằng PowerShell khi chưa có file practice-copy.db.

```powershell
python -c "import sqlite3,pathlib; p=pathlib.Path('practice-copy.db'); p.touch(exist_ok=False); sqlite3.connect('file:apps/server/practice.db?mode=ro',uri=True).backup(sqlite3.connect(p))"
```

Chuyển riêng bản sao qua kênh tin cậy vào thư mục triển khai. Chạy lệnh sau trước khi tạo DB server.

```sh
python3 scripts/legacy.py practice-copy.db
```

Script kiểm tra SQLite, in số phiên và đáp án, từ chối ghi đè DB đã có. Bản cũ không lưu thứ tự thẻ hoặc bản nháp nên chỉ các phiên mới có nút tiếp tục. Nếu đã khởi tạo DB server, đừng xóa DB để chạy bước này. Chưa có chức năng gộp hai DB đã có dữ liệu. Giữ lại bản gốc.

## 3. Cloudflare Tunnel

Trong tunnel hiện có, thêm hostname riêng, ví dụ kiku.example.com, trỏ tới HTTP nội bộ. Không đổi route ứng dụng khác. Tắt cache cho hostname này, đặc biệt /api/*. Không mở 8765, 80, 443 hay 5174 trên router.

- cloudflared chạy trên host Ubuntu dùng http://127.0.0.1:5174. Nếu đổi PORT hãy sửa số tương ứng.
- cloudflared chạy trong Docker dùng mạng chung và http://kikutyping:5174. Ví dụ tạo mạng một lần với `docker network create kiku-edge`, kết nối container tunnel bằng `docker network connect kiku-edge TEN_CONTAINER_TUNNEL`. Khai báo mạng external này trong Compose của tunnel để giữ kết nối khi tạo lại container. Tạo compose.override.yaml sau bên cạnh docker-compose.yml của KikuTyping rồi chạy lại docker compose up -d.

```yaml
services:
  kikutyping:
    networks: [edge]
networks:
  edge:
    external: true
    name: kiku-edge
```

Nếu dùng Cloudflare Access, cho phép email cá nhân vào app và tạo policy Service Auth cho service token trên đường dẫn /api/sync/* của hostname. Đặt CF_ACCESS_CLIENT_ID và CF_ACCESS_CLIENT_SECRET trong môi trường tiến trình KikuSync trước khi mở EXE. Công cụ gửi hai header Access riêng cùng Bearer token của KikuTyping. Không đưa secret vào mã nguồn hoặc cấu hình frontend. Nếu Access trả trang HTML thay cho JSON, kiểm tra path và policy.

## 4. Xuất APKG

Đồng bộ từ Anki bằng KikuSync trước. Dùng tài khoản quản trị mở /admin, chọn tất cả bộ thẻ hoặc một bộ thẻ (gồm các bộ con), nhấn Xuất APKG và đợi trình duyệt tải tệp xuống. Gói lấy các thẻ đang hoạt động trong SQLite và media được tham chiếu. Thẻ trong thùng rác và thẻ đã đánh dấu thiếu không được xuất. Nếu thiếu media, hãy chạy lại KikuSync.

Gói chứa dữ liệu trường gốc, tag, ảnh và âm thanh. Do KikuSync không lấy mẫu thẻ và lịch ôn từ Anki, gói dùng mẫu cơ bản và không mang theo lịch ôn hay lịch sử luyện tập. Khi nguồn không có GUID, ứng dụng tạo GUID ổn định theo ID note. Nếu nhập lại vào bộ sưu tập gốc có thể phát sinh thẻ trùng. Nên kiểm tra trong profile riêng. Dùng backup.sh để sao lưu đầy đủ dữ liệu KikuTyping.

## 5. KikuSync trên Windows

Dùng release/KikuSync.exe được bàn giao riêng hoặc mở scripts/build-exe.cmd từ cây mã nguồn (Python 3.13 có Tk). EXE tự build chưa ký số. Chạy từ source bằng `python -m pip install -r apps/kikusync/requirements.txt` rồi `python apps/kikusync/KikuSync.py`. Giữ apps/server/common.py cùng dự án.

1. Mở Anki Desktop, chọn đúng profile và bật AnkiConnect v6 tại http://127.0.0.1:8765 với cấu hình mặc định không yêu cầu API key cục bộ.
2. Nhập https://kiku.example.com, không có đường dẫn. Dán API token và nhấn Test Server / Save. Token lưu qua keyring của Windows. File ~/.kikusync.json chỉ giữ URL, lựa chọn deck và mốc đối soát.
3. Nhấn Test Anki / Decks. Chọn một hoặc nhiều deck, ví dụ Video. Chọn Full Sync rồi Sync Now. Đợi dòng OK có số note mới, cập nhật, bỏ qua, số ảnh và audio. Kiểm tra trên web trước khi tắt Anki.
4. Lần sau chọn Incremental Sync. Tùy chọn Auto chạy mỗi 10 phút khi cửa sổ mở. Lần đầu, sau khi đổi phạm vi hoặc sau 24 giờ sẽ đối soát đầy đủ. Không sửa deck trong lúc chạy. Nếu mất mạng, công cụ thử lại, sau đó có thể nhấn Sync Now để tiếp tục theo hash đã nhận.
5. Để thu hồi token chạy `python3 scripts/credentials.py --token-only` rồi `docker compose up -d --force-recreate`. Nhập token mới trên PC. Chạy lại không có --token-only để đổi cả mật khẩu và vô hiệu hóa phiên đăng nhập cũ.

Công cụ đọc version, deckNamesAndIds, modelNamesAndIds, findCards, cardsInfo, notesInfo và retrieveMediaFile. Không ghi vào Anki. Phân lô 100 card hoặc note, quét lại cả media cục bộ để nhận biết đổi nội dung giữ nguyên tên. Chỉ đẩy dữ liệu đổi lên server. Mỗi lần full kiểm tra lại tập card trước khi đánh dấu missing trong các deck đã quét. Note không còn card hoạt động nằm trong view archived. Không có thao tác xóa vĩnh viễn tự động. Nếu xóa cả deck khỏi Anki thì deck không còn trong phạm vi chọn, dữ liệu server vẫn giữ nguyên.

## 6. Luyện tập

Mở /learning, chọn deck, cách chọn câu và giới hạn 5, 10, 15 hoặc 20 câu rồi nhấn Start session. Nếu có ít câu phù hợp hơn, phiên chỉ dùng số câu hiện có. Mặc định chọn ngẫu nhiên. Mới nhất và cũ nhất dựa theo ID thời gian tạo note Anki. Chỉ câu chưa học, Sai ở lần gần nhất và Lâu chưa ôn nhất dựa trên lịch sử nộp đáp án KikuTyping. Lâu chưa ôn nhất chỉ lấy các câu đã học, ưu tiên lần nộp cách đây lâu nhất. Trên thiết bị khác tải lại trang và chọn Tiếp tục cho phiên chưa hoàn thành mới nhất. Câu đã nộp được lưu, bản nháp chưa nộp chỉ ở thiết bị hiện tại. Nếu gặp 409, tải lại trước khi tiếp tục. Tốc độ và chế độ Hiragana/Kanji được lưu trên server. Trong Quản lý, chọn Lịch sử để xem từng phiên tại /history hoặc Câu đã học để mở kho câu hỏi đã lọc.

WebM gốc được giữ lại. Nếu trình duyệt báo không hỗ trợ hoặc phát lỗi, ứng dụng yêu cầu MP3 tạo bằng FFmpeg và lưu đệm. Trên iOS hãy nhấn Replay nếu trình duyệt chặn tự phát.

### Kho câu hỏi và quyền truy cập

Truy cập /questions để tìm câu theo nội dung và bộ thẻ. Mở từng câu để xem ảnh, âm thanh, từ vựng và gợi ý. Mới nhất và cũ nhất dựa trên ID Anki. Chưa học, sai lần gần nhất và lâu chưa ôn dựa trên lịch sử KikuTyping của chủ kho.

Mật khẩu hiện có là mật khẩu quản trị. Trong /admin, mục Quyền chỉ xem cho phép đặt một mật khẩu khác dài 14–256 ký tự. Người dùng đăng nhập bằng mật khẩu này chỉ được xem kho và media liên quan. Họ không thể luyện tập, thay đổi tiến độ, xuất APKG hoặc xóa câu. Đổi hoặc tắt mật khẩu chỉ xem sẽ thu hồi các phiên chỉ xem hiện tại.

Chỉ quản trị viên có thể chuyển câu vào Thùng rác và khôi phục. Câu bị ẩn khỏi kho và các phiên luyện tập mới, kể cả sau khi đồng bộ lại. Các phiên đã tạo giữ bản chụp gốc. Không xóa dữ liệu Anki, media hay lịch sử. Thao tác áp dụng cho toàn bộ note, kể cả khi có nhiều card.

## 7. Sao lưu, phục hồi, nâng cấp

```sh
sh scripts/backup.sh
sh scripts/restore.sh data/backups/backup-XXXXXXXX
```

Thay đường dẫn ví dụ bằng thư mục được in ra. Backup dùng SQLite Backup API kể cả WAL, kiểm tra integrity và sao chép media. Chép cả thư mục có dấu complete ra ổ khác. Giữ .env riêng an toàn. Tệp APKG tải về nằm ngoài backup. Dành đủ đĩa cho nhiều bản dữ liệu. Restore chỉ nhận bản sao do bạn tin cậy, kiểm tra DB và media, dừng dịch vụ, tạo backup mới, giữ thư mục gốc trong data/backups/original-*, thay DB và media rồi bật lại. Đăng nhập lại sau restore. Nếu lỗi khi đổi thư mục hãy giữ nguyên các bản trong backups để phục hồi.

Khi cập nhật, chạy backup, giải nén ZIP mới ở thư mục khác, chép mã ứng dụng và dist mới vào đúng thư mục triển khai cũ, giữ nguyên data, .env và compose.override.yaml. Chạy `docker compose up -d --build`. Migration đánh số chạy lúc khởi động. Không chạy scripts/credentials.py cho mỗi lần cập nhật.

## 8. Chẩn đoán và báo cáo kỹ thuật

- 401 hoặc lặp đăng nhập thường do sai token, cookie Secure trên HTTP, hay Access. 413 cần kiểm tra giới hạn media. 429 hãy đợi một phút. 422 hãy kiểm tra trường, APKG, phiên bản hoặc note cũ hơn server. 409 khi sync có thể do GUID xung đột hay dữ liệu nguồn cũ.
- Nếu container không healthy, xem `docker compose logs --tail 80 kikutyping`, kiểm tra UID/GID có quyền ghi data, .env và dung lượng đĩa. Trên Windows, chạy scripts/local.cmd serve và mở http://127.0.0.1:5174/learning. Khi luyện tập chỉ dùng SQLite và media trên server.
- apps/server/main.py giữ ánh xạ alias, xử lý Sentence, Hint, audio, Image, cách lấy 40 note mỗi lượt và API lịch sử. video_display.py giữ nguyên parser ruby, trạng thái từ và UnknownWords. React render text, không chèn HTML gốc. App.tsx giữ IME, so sánh NFC và thuật toán diff, bổ sung adapter cùng origin, tiếp tục phiên và audio dự phòng.
- storage.py, common.py, apkg_export.py, migrations/ lưu dữ liệu nguồn riêng với buổi học. Note và card dùng ID Anki, GUID nhận từ APKG được giữ khi sync không trả GUID. Không tự ghép note giữa các profile hoặc các bản export đã đổi ID. Nội dung trường JSON nguyên bản, tệp ngoài SQLite theo SHA-256. hosted.py và panel.* phụ trách API, xác thực, media, quản lý. apps/kikusync/ là client PC. Dockerfile, docker-compose.yml, scripts/credentials.py, scripts/legacy.py, scripts/backup.sh, scripts/restore.sh và scripts/release.py phục vụ triển khai.
- Đã chạy 11 unit test cũ, npm run lint và npm run build. tests/verify.py dùng APKG thật Video / VideoBasic có 1 note, đủ 10 trường, JPG và WebM, kiểm tra raw HTML, Range, MP3, trùng lặp, xác thực, xung đột, lịch sử, giả lập AnkiConnect mất kết nối và đổi media, hai gói legacy tổng hợp. tests/browser_test.py chạy Chrome headless ở khung 390×844, đăng nhập, nhập mẫu, phát audio, hiển thị ảnh, tiếp tục phiên ở context khác, gõ sai rồi sửa đúng. FFmpeg cảnh báo một gói Opus trong bản gốc, giải mã khoảng 9,35 giây. Đã build EXE và chạy --self-test. Backup và restore thử trên bản sao với Docker giả lập.
- Chưa chạy Docker thật, Cloudflare, Anki Desktop thật, Safari iOS, thử tải hàng chục nghìn note hoặc toàn quy trình GUI EXE trên PC khác. Không có PWA hay đồng bộ hai chiều. Lịch sử dùng đáp án mới nhất mỗi câu như bản cũ.
- Để chạy lại kiểm thử, cài requirements của backend và KikuSync trên Windows, FFmpeg, Chrome và Playwright. Đặt mẫu tại docs/Selected Notes.apkg (không kèm ZIP). Chạy python tests/verify.py và python tests/browser_test.py từ gốc. Với test local chạy python -m unittest discover -s tests từ gốc khi không có KIKU_DATA và DATABASE_URL=sqlite://. Nếu sửa React, chạy npm ci, npm run lint và npm run build trong apps/web rồi python scripts/release.py tại gốc.
