# An Coffee · Bán hàng

Máy tính tiền chạy trên máy tính của quán, không cần Internet. Cần Python 3.8 trở lên và Google Chrome.

**Windows 10, 11:** tải Python ở https://www.python.org/downloads/, khi cài nhớ tick **Add python.exe to PATH**.

**Windows 7** (phải có Service Pack 1): chỉ cài được Python 3.8.10, đừng tải bản mới hơn. Khi cài nhớ tick **Add Python 3.8 to PATH**.

- Máy 64-bit: https://www.python.org/ftp/python/3.8.10/python-3.8.10-amd64.exe
- Máy 32-bit: https://www.python.org/ftp/python/3.8.10/python-3.8.10.exe
- Xem máy 32 hay 64-bit, có Service Pack 1 chưa: chuột phải *Computer* → *Properties*.
- Bộ cài báo thiếu bản cập nhật: cài KB2533623 hoặc KB3063858 của Microsoft rồi cài lại Python.
- Dùng Chrome, bản cuối cho Windows 7 là 109. Không dùng Internet Explorer.

## Mở phần mềm

Bấm đúp **Chay.bat**. Trình duyệt tự mở http://localhost:8090. Giữ cửa sổ đen mở trong lúc bán.

**Tự mở khi bật máy:** vào *Cài đặt*, tick *Tự mở phần mềm khi bật máy*. Cửa sổ đen sẽ thu nhỏ dưới thanh tác vụ, đừng đóng nó. Nếu dời thư mục phần mềm đi chỗ khác thì phải tick lại.

## Làm lần đầu

1. **Phòng bàn** → *Thêm nhiều bàn*: ví dụ bàn 1 đến 14 khu Nhà, rồi 15 đến 35 khu Sân.
2. **Thực đơn** → *Nhập từ Excel*: ở phần mềm cũ, xuất danh sách hàng hóa ra file. Mở file, bôi đen cả bảng kèm dòng tiêu đề, Ctrl+C rồi dán vào. Chọn nhóm nào báo về Pha chế, nhóm nào về Bếp.
3. **Cài đặt**: địa chỉ, điện thoại, khổ giấy 80 hoặc 58 mm, thông tin chuyển khoản.
4. **Ca & két** → *Mở ca*: nhập tiền có sẵn trong két.

## Bán hàng

Bấm vào bàn (hoặc *+ Mang về*) → chọn món → *Báo chế biến* → *Thanh toán*.

| Phím | Việc |
|---|---|
| F1 | Tìm món, gõ không dấu cũng được, Enter để thêm |
| F9 | Báo chế biến, chỉ gửi món mới |
| F3 | In phiếu tạm tính |
| F4 | Thanh toán |

- Nút **⋯** trên món: chọn topping, ghi chú, số lượng.
- **Chuyển/Gộp**, **Tách đơn**, **Giảm giá** nằm dưới đơn.
- Hủy món đã báo chế biến phải ghi lý do, phần mềm in phiếu hủy và đưa vào báo cáo.
- Thanh toán được bằng tiền mặt, chuyển khoản, thẻ, hoặc kết hợp.

## Cuối ca

**Ca & két** → *Chốt ca*: đếm tiền trong két rồi nhập vào. Phiếu chốt ca có đủ số để điền phần Két tiền bên phần mềm quản lý quán. Hóa đơn chỉ hủy được khi ca của nó chưa chốt.

## Máy in

Vào **Cài đặt → In ấn**. Chọn máy in cho hóa đơn và cho từng khu chế biến, rồi bấm *In thử* và *Lưu cài đặt*.

- **Máy in đã cài trong Windows** (USB hoặc LAN): chọn theo tên trong danh sách.
- **Máy in LAN chưa cài**: chọn *Máy in LAN, nhập IP…*. Máy tính và máy in phải chung mạng. Xem IP bằng cách tắt máy in, giữ nút FEED rồi bật lại, máy sẽ in ra tờ thông số. Nên đặt IP cố định.
- Khu chế biến để trống thì in chung máy in hóa đơn.
- In bị tràn hoặc thiếu mép phải: đổi khổ giấy sang *80 mm, máy 180 dpi* hoặc *58 mm*.

Dùng cho máy in nhiệt hóa đơn chuẩn ESC/POS. Chưa in được máy in tem nhãn và máy A4.

## Dữ liệu

Nằm trong `du-lieu/pos.db`. Mỗi ngày mở phần mềm, máy tự sao lưu một bản vào `du-lieu/sao-luu/`, giữ 30 bản. Nên chép thư mục `du-lieu` ra USB mỗi tuần.

## Chuyển dữ liệu sang máy khác

Gói cài chỉ có sẵn thực đơn và bàn. Muốn mang cả hóa đơn cũ: tắt phần mềm ở cả hai máy, chép thư mục `du-lieu` sang cùng chỗ với `Chay.bat` ở máy mới. Chỉ bán trên một máy, vì hai máy không tự đồng bộ với nhau.

## Cập nhật phần mềm

**Cài đặt → Cập nhật phần mềm** (nút chỉ hiện khi đã có nơi lấy bản mới). Phần mềm tự sao lưu, chạy thử bản mới trên bản sao dữ liệu, đạt mới cài rồi mở lại. Bản trước được giữ trong `du-lieu/ban-cu/`: muốn quay lại thì tắt phần mềm, chép các tệp trong đó đè ra cạnh `Chay.bat`.

Cập nhật bằng tay: tắt phần mềm, giải nén đè lên thư mục cũ. Thư mục `du-lieu` vẫn giữ nguyên.
