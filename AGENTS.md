# Quy tắc làm việc với KikuTyping

- Đọc README.md và kiểm tra git status trước khi sửa. Nếu thiếu metadata Git, kiểm kê tệp thực tế. Không tạo kho hoặc bản sao nguồn để bù.
- apps/web chứa giao diện React và logic gõ, apps/server chứa FastAPI, SQLite, migration và parser Anki. apps/kikusync chứa client Windows và spec PyInstaller. Client dùng lại apps/server/common.py. Không sao chép source giữa các ứng dụng hoặc tạo package rỗng.
- Đặt mỗi tệp mới đúng chức năng. Script phát triển, đóng gói và vận hành nằm ở scripts/. Test ở tests/ hoặc cạnh module tương ứng. Tài liệu ở docs/. Chỉ thêm dependency khi thực sự cần.
- Không tạo script tạm, log, cache hay thư mục build ở gốc. Dùng thư mục tạm hệ điều hành cho thử nghiệm, cache và log tạm. Giữ dependency ở môi trường riêng hoặc node_modules của ứng dụng. Không tạo phiên bản backup, old, final, copy của source.
- Git phải bỏ qua build output, cache, log, dữ liệu cá nhân và release/. Giữ spec trong source. Frontend build tại apps/web/dist, PyInstaller dùng apps/kikusync/build. Chỉ xuất ZIP và EXE phát hành ở release/. Không xóa bản phát hành duy nhất khi chưa có bản thay thế đã kiểm tra.
- Không ghi secret vào mã nguồn, log, terminal kiểm thử hoặc báo cáo. Không đóng gói .env, DB, media cá nhân hay APKG. Không dọn apps/server/practice.db, data/, cấu hình riêng hoặc runtime chỉ dựa trên tên thư mục.
- Dùng DB tạm khi test. Sau khi đổi đường dẫn, kiểm tra cả Docker, script backup/restore, release, EXE và tài liệu. Không thay giao diện, bộ gõ, chấm điểm hay schema trong công việc dọn mã.
