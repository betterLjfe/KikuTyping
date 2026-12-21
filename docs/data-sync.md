# Nhiệm vụ: Nâng cấp KikuTyping thành ứng dụng self-hosted và đồng bộ dữ liệu Anki

Hãy đọc toàn bộ source code KikuTyping hiện tại trước khi thực hiện.

## 1. Mục tiêu

KikuTyping hiện đang chạy trên localhost:5173 và sử dụng dữ liệu từ Anki.

Tôi muốn chuyển KikuTyping lên server Ubuntu tại nhà để có thể sử dụng trên PC, iPhone, iPad thông qua Internet, kể cả khi máy tính cá nhân và Anki đã tắt.

Yêu cầu quan trọng nhất:

- Giữ nguyên giao diện hiện tại.
- Giữ nguyên toàn bộ logic bộ gõ tiếng Nhật.
- Giữ nguyên thuật toán kiểm tra đáp án.
- Giữ nguyên cách xử lý câu, từ vựng, audio, hình ảnh và hint.
- Giữ nguyên các chức năng luyện tập hiện có.
- Chỉ thay đổi kiến trúc lưu trữ, truy xuất và đồng bộ dữ liệu khi cần thiết.
- Không tự ý redesign giao diện.
- Không làm mất dữ liệu hoặc tiến độ học hiện tại.

## 2. Hạ tầng hiện có

- Server Ubuntu đặt tại nhà.
- Đã cài Docker và Docker Compose.
- Đã có domain và Cloudflare Tunnel đang phục vụ ứng dụng khác.
- Tôi sẽ tự cấu hình thêm hostname trên Cloudflare Tunnel.
- Tôi triển khai thủ công bằng cách upload file ZIP lên server và giải nén.
- Không sử dụng dịch vụ database cloud trả phí.
- Không phụ thuộc Vercel, Supabase, Firebase.
- Ưu tiên giải pháp đơn giản, nhẹ, dễ backup và bảo trì.

## 3. Phân tích source code trước khi thực hiện

Hãy xác định:

- KikuTyping đang lấy dữ liệu Anki bằng cách nào.
- Những API AnkiConnect đang được sử dụng.
- Cách mapping các field của Anki.
- Cách xử lý HTML, audio, hình ảnh.
- Cách lựa chọn deck và bài luyện tập.
- Cách lưu tiến độ học, lịch sử, thống kê, cài đặt.
- Những phần đang sử dụng localStorage hoặc IndexedDB.
- Những phần phụ thuộc trực tiếp vào localhost.

Sau đó triển khai thay đổi thực tế, không chỉ dừng lại ở việc đề xuất kế hoạch.

## 4. Kiến trúc mong muốn

PC cá nhân:
Anki Desktop → AnkiConnect → KikuSync

Server Ubuntu:
Docker → KikuTyping Frontend + Backend API + SQLite + Media Storage

Thiết bị sử dụng:
PC / iPhone / iPad → HTTPS → Cloudflare Tunnel → KikuTyping

KikuTyping phải có khả năng hoạt động hoàn toàn độc lập với Anki sau khi đã đồng bộ dữ liệu.

Ưu tiên tận dụng framework và ngôn ngữ hiện có của dự án.

Backend có thể sử dụng Node.js hoặc công nghệ phù hợp với source hiện tại.

Sử dụng SQLite làm database chính cho nhu cầu cá nhân.

Frontend và backend nên được phục vụ cùng origin để đơn giản hóa triển khai.

## 5. Cấu trúc dữ liệu Anki thực tế

Tôi sử dụng deck:

- Deck: Video
- Note type: VideoBasic

Các field theo đúng thứ tự:

1. Sentence
2. Word
3. Definition
4. Image
5. Audio
6. Source
7. URL
8. CreatedAt
9. Hint
10. UnknownWords

Tôi có đính kèm file Selected Notes.apkg mẫu.

Hãy đọc trực tiếp file APKG để xác minh cấu trúc trước khi triển khai.

File mẫu sử dụng định dạng Anki hiện đại:

- collection.anki21b
- Zstandard compression
- Media metadata dạng protobuf
- Audio WebM/Opus
- Image JPG

Lưu ý:

- Sentence chứa HTML và các thuộc tính đánh dấu từ đang học.
- Word có thể chứa nhiều từ được phân cách bằng <br>.
- Hint có thể chứa bảng HTML giải thích bằng tiếng Nhật.
- Audio chứa cú pháp [sound:filename.webm] và có thể có HTML bổ sung.
- Image chứa thẻ <img>.
- Source có thể chứa đường dẫn HTML.

Phải bảo toàn dữ liệu gốc của tất cả các field.

Không tự ý strip HTML hoặc thay đổi nội dung gốc trong database.

Tạo lớp xử lý riêng cho dữ liệu hiển thị và luyện gõ.

Sanitize HTML khi render để tránh XSS nhưng vẫn giữ các định dạng và thuộc tính cần thiết.

Không hardcode giới hạn chỉ hỗ trợ duy nhất 10 field. Thiết kế để có thể hỗ trợ các note type và deck khác sau này.

## 6. Thiết kế database

Thiết kế database SQLite phù hợp, tối thiểu hỗ trợ:

- Decks
- Note types
- Notes
- Cards
- Media
- Note-media relationships
- Practice progress
- Practice history
- Statistics
- User settings
- Sync history
- Sync metadata

Mỗi note cần bảo toàn:

- Anki Note ID
- Anki GUID nếu nguồn cung cấp
- Note type
- Original fields dưới dạng JSON
- Tags
- Modification timestamp
- Content hash nếu cần
- Thời gian đồng bộ

Mỗi card cần bảo toàn:

- Anki Card ID
- Note reference
- Deck ID
- Card ordinal
- Các thông tin cần thiết mà ứng dụng hiện tại sử dụng.

Phân biệt note và card vì một note có thể tạo ra nhiều card.

Sử dụng định danh ổn định để chống trùng khi import và đồng bộ lại.

Nếu AnkiConnect không trả GUID qua API tiêu chuẩn, hãy thiết kế phương án mapping phù hợp, không giả định API có những trường không tồn tại.

Tiến độ luyện gõ của KikuTyping phải được lưu riêng với dữ liệu gốc của Anki.

Khi cập nhật note từ Anki tuyệt đối không ghi đè tiến độ luyện tập của KikuTyping.

Sử dụng migration để nâng cấp database trong tương lai.

## 7. Đồng bộ Anki bằng KikuSync

Tạo một công cụ riêng chạy trên máy tính cá nhân tên KikuSync.

Ưu tiên Python với giao diện đơn giản, có thể đóng gói thành EXE trên Windows bằng PyInstaller.

KikuSync kết nối với:

- AnkiConnect tại http://127.0.0.1:8765
- KikuTyping Server thông qua HTTPS và API Token.

Không public AnkiConnect ra Internet.
Không yêu cầu mở port 8765 trên router.
Không yêu cầu server Ubuntu kết nối ngược vào PC.

PC phải chủ động gửi dữ liệu lên server.

### Chức năng KikuSync

- Nhập địa chỉ server.
- Nhập API Token.
- Kiểm tra kết nối server.
- Kiểm tra kết nối AnkiConnect.
- Hiển thị danh sách deck.
- Cho phép chọn một hoặc nhiều deck.
- Sync Now.
- Full Sync.
- Incremental Sync.
- Hiển thị số note mới, note thay đổi, note bỏ qua.
- Hiển thị số lượng audio và ảnh.
- Thanh tiến trình.
- Nhật ký lỗi.
- Retry khi mất mạng.
- Tùy chọn tự động đồng bộ mỗi 10 phút.
- Lưu cấu hình an toàn trên máy.

### Cơ chế đồng bộ

Lần đầu:

- Đọc danh sách note và card từ Anki.
- Đọc toàn bộ field gốc.
- Thu thập file media liên quan.
- Upload theo từng batch.
- Lưu database trên server.
- Kiểm tra tính đầy đủ sau đồng bộ.

Những lần sau:

- Phát hiện note mới.
- Phát hiện note bị chỉnh sửa.
- Phát hiện thay đổi tag, deck và card.
- Chỉ upload nội dung và media cần cập nhật.
- Sử dụng hash để chống upload trùng media.
- Hỗ trợ trường hợp file media thay đổi nhưng giữ nguyên tên.
- Có cơ chế đối soát đầy đủ định kỳ.
- Có thể tiếp tục đồng bộ sau khi gián đoạn.
- Không tạo dữ liệu trùng khi chạy lại.

Note bị xóa ở Anki:

- Mặc định không xóa vĩnh viễn trên server.
- Đánh dấu archived hoặc missing.
- Chỉ xác định note bị thiếu sau một lần đối soát đầy đủ thành công trong phạm vi deck đã chọn.
- Cho phép người dùng quyết định xóa sau.

Đồng bộ một chiều từ Anki sang server.

Không sửa, xóa hoặc thay đổi lịch ôn tập trong Anki.

Ưu tiên sử dụng các API AnkiConnect tiêu chuẩn phù hợp như:

- version
- deckNamesAndIds
- findNotes
- notesInfo
- findCards
- cardsInfo
- retrieveMediaFile

Kiểm tra khả năng hỗ trợ thực tế của API trước khi sử dụng.

Thiết kế để xử lý được hàng chục nghìn note mà không làm treo ứng dụng.

## 8. Import APKG trực tiếp trên server

Ngoài KikuSync, bổ sung chức năng Import Anki Package trong trang quản lý.

Cho phép:

- Upload file .apkg.
- Preview deck, note type và số lượng note.
- Preview số lượng media.
- Import database và media.
- Update note đã tồn tại thay vì tạo trùng.
- Hiển thị báo cáo sau import.
- Báo danh sách media thiếu.
- Không làm mất tiến độ học hiện tại.

Hỗ trợ:

- collection.anki2
- collection.anki21
- collection.anki21b
- Zstandard
- Media mapping JSON và protobuf tùy phiên bản.

Không đọc nhầm database placeholder trong các APKG hiện đại.

Có phương án import file lớn trực tiếp qua thư mục trên server để tránh giới hạn upload của Cloudflare.

Bảo vệ quá trình giải nén khỏi path traversal, zip bomb và file không hợp lệ.

## 9. Media Storage

Lưu audio và hình ảnh trên ổ cứng server.

Không lưu toàn bộ media dưới dạng base64 trong SQLite.

Ví dụ:

data/
├── database/
│   └── kikutyping.sqlite
├── media/
│   ├── audio/
│   └── images/
├── imports/
└── backups/

Yêu cầu:

- Bảo toàn tên file gốc trong metadata.
- Xử lý tên file Unicode và tiếng Nhật.
- Chống trùng file bằng content hash.
- Hỗ trợ audio streaming và HTTP Range Requests.
- Thiết lập MIME type chính xác.
- Kiểm tra tương thích Safari trên iPhone và iPad.
- Có phương án tạo audio AAC/M4A hoặc MP3 dự phòng bằng FFmpeg nếu WebM/Opus không phát được.
- Giữ file audio gốc.
- Không tự ý xóa media đang được tham chiếu.

## 10. Tích hợp vào KikuTyping hiện tại

Tạo data provider hoặc adapter để thay thế việc đọc trực tiếp từ AnkiConnect.

Ví dụ:

AnkiProvider
ServerProvider

ServerProvider phải trả dữ liệu tương thích với cấu trúc mà bộ gõ hiện tại đang sử dụng.

Tận dụng lại toàn bộ logic xử lý dữ liệu và luyện gõ hiện có.

Không viết lại bộ gõ nếu không thật sự cần thiết.

Ứng dụng khi chạy trên server:

- Không gọi localhost:8765 từ trình duyệt người dùng.
- Không yêu cầu Anki đang chạy.
- Không yêu cầu cài Anki trên điện thoại.
- Load dữ liệu từ Backend API.
- Có phân trang hoặc lazy loading nếu database lớn.
- Không tải toàn bộ media ngay khi mở trang.

Giữ chế độ local hiện tại nếu có thể thực hiện mà không gây phức tạp đáng kể.

## 11. Đồng bộ tiến độ giữa thiết bị

Lưu tiến độ học trên server để có thể:

- Học trên PC rồi tiếp tục trên iPad.
- Học trên iPhone rồi tiếp tục trên PC.
- Giữ lịch sử luyện tập.
- Giữ thống kê chính xác.
- Giữ danh sách câu đã học.
- Giữ các chức năng đánh dấu hiện có.

Nếu dữ liệu cũ đang nằm trong localStorage hoặc IndexedDB, cung cấp chức năng export/import hoặc migrate từ trình duyệt cũ lên server.

Không giả định domain mới có thể đọc localStorage của localhost.

Tránh ghi đè dữ liệu mới bằng dữ liệu cũ khi sử dụng nhiều thiết bị.

## 12. Bảo mật

Vì ứng dụng sẽ được public qua Cloudflare Tunnel:

- Bổ sung đăng nhập cho người dùng cá nhân.
- Sử dụng password hashing an toàn.
- Session cookie HttpOnly, Secure và SameSite phù hợp.
- Bảo vệ API và media khỏi truy cập trái phép.
- API Token riêng cho KikuSync.
- Token có thể thu hồi và tạo lại.
- Không hardcode mật khẩu hoặc token.
- Không đưa API Token đồng bộ vào frontend.
- Không commit file .env thật.
- Có .env.example.
- Có giới hạn upload và rate limiting phù hợp.
- Không log thông tin bí mật.
- Không mở CORS toàn bộ.
- Hỗ trợ chạy sau reverse proxy và Cloudflare Tunnel.

Nếu sử dụng Cloudflare Access, hướng dẫn cách thiết lập cho KikuSync bằng Service Token khi cần.

## 13. Docker và triển khai

Tạo Dockerfile và docker-compose.yml hoàn chỉnh.

Yêu cầu:

- Production build.
- Không sử dụng Vite dev server làm production.
- Port mặc định 5174, có thể đổi bằng .env.
- Container tự khởi động lại khi server reboot.
- Có healthcheck.
- Dữ liệu lưu bằng persistent bind mount hoặc volume.
- Không mất dữ liệu khi rebuild container.
- Không phụ thuộc database bên ngoài.
- Không ảnh hưởng các container khác.
- Không thay đổi Cloudflare Tunnel hiện tại.
- Không tự ý sử dụng port 80 hoặc 443 trên host.

Tôi muốn triển khai bằng các lệnh đơn giản:

unzip kikutyping-server.zip
cd kikutyping-server
cp .env.example .env
docker compose up -d --build

Hướng dẫn rõ bước tạo mật khẩu và secret trước khi chạy.

Cung cấp hướng dẫn Cloudflare Tunnel cho cả hai trường hợp:

1. cloudflared chạy trực tiếp trên Ubuntu host.
2. cloudflared chạy trong Docker.

Ưu tiên không expose port ra toàn bộ mạng nếu không cần thiết.

## 14. Backup và Restore

Cung cấp script:

- backup.sh
- restore.sh

Backup bao gồm:

- SQLite database nhất quán.
- Audio.
- Hình ảnh.
- Metadata.
- Tiến độ luyện tập.

Sử dụng SQLite Backup API hoặc phương pháp backup an toàn tương đương.

Không sao chép thiếu dữ liệu WAL khi database đang hoạt động.

Restore cần có bước bảo vệ dữ liệu hiện tại trước khi ghi đè.

## 15. Kiểm thử bắt buộc

Sử dụng file Selected Notes.apkg tôi cung cấp để test thực tế.

Xác minh:

- Import đúng deck Video.
- Import đúng note type VideoBasic.
- Đọc đủ 10 field.
- Giữ nguyên HTML và nội dung tiếng Nhật.
- Đọc đúng ảnh JPG.
- Đọc đúng audio WebM.
- Phát audio được.
- Bộ gõ hoạt động như phiên bản cũ.
- Import hai lần không tạo note trùng.
- Update note không mất tiến độ.
- Đồng bộ bị gián đoạn có thể chạy lại.
- Tắt Anki vẫn luyện tập được.
- Restart container không mất dữ liệu.
- API không cho phép truy cập trái phép.
- Frontend production build thành công.

Viết automated tests cho các phần quan trọng.

Nếu môi trường hiện tại không chạy được Anki Desktop, Docker hoặc thiết bị iOS thật, hãy sử dụng mock phù hợp và ghi rõ phần nào chưa được kiểm thử thực tế.

Không tuyên bố đã test thành công nếu chưa chạy.

## 16. Sản phẩm bàn giao

Tôi cần các sản phẩm sau:

1. Source code KikuTyping đã nâng cấp hoàn chỉnh.

2. kikutyping-server.zip
   - Sẵn sàng upload lên Ubuntu.
   - Dockerfile.
   - docker-compose.yml.
   - Frontend.
   - Backend.
   - Database migrations.
   - Scripts backup/restore.
   - .env.example.

3. KikuSync
   - Source code.
   - requirements.txt nếu sử dụng Python.
   - Script build Windows EXE.
   - File EXE nếu môi trường hỗ trợ build thực tế.
   - Hướng dẫn sử dụng.

4. README_VI.md bằng tiếng Việt, hướng dẫn từng bước:
   - Cài đặt server.
   - Cấu hình .env.
   - Chạy Docker.
   - Cấu hình Cloudflare Tunnel.
   - Kết nối KikuSync.
   - Import APKG.
   - Đồng bộ lần đầu.
   - Đồng bộ những lần tiếp theo.
   - Backup và restore.
   - Cập nhật phiên bản mà không mất dữ liệu.
   - Xử lý các lỗi thường gặp.

5. Báo cáo các file đã thay đổi, kiến trúc mới và kết quả kiểm thử.

## 17. Thứ tự ưu tiên thực hiện

P0:
- Bảo toàn bộ gõ và giao diện hiện tại.
- Database độc lập.
- Import APKG chính xác.
- Backend API.
- Media storage.
- Docker deployment.
- Bảo mật.

P1:
- KikuSync qua AnkiConnect.
- Incremental sync.
- Đồng bộ tiến độ đa thiết bị.
- Backup và restore.

P2:
- Tối ưu hiệu năng.
- Tương thích iPhone/iPad.
- PWA nếu phù hợp và không ảnh hưởng chức năng hiện tại.

Hãy thực hiện trực tiếp trên source code, chủ động giải quyết các vấn đề kỹ thuật, chạy kiểm thử, sửa lỗi và đóng gói sản phẩm.

Không dừng lại ở việc viết tài liệu hoặc đưa ra kế hoạch.

Không tự ý deploy lên server thật của tôi.

Không xóa dữ liệu hiện tại.

Mục tiêu cuối cùng là tôi chỉ cần upload ZIP lên Ubuntu, chạy Docker, cấu hình Cloudflare Tunnel và đồng bộ dữ liệu từ Anki để sử dụng KikuTyping ở bất kỳ đâu.