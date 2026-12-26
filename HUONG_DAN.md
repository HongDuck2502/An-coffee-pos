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

**Tự mở khi bật máy:** từ bản 1.5.0, mở POS một lần bằng Chay.bat là máy tự đặt sẵn: hôm sau bật máy, đăng nhập Windows là POS tự chạy. Không muốn thì vào *Cài đặt*, bỏ tick *Tự mở phần mềm khi bật máy*. Cửa sổ đen sẽ thu nhỏ dưới thanh tác vụ, đừng đóng nó. Nếu dời thư mục phần mềm đi chỗ khác thì mở lại bằng Chay.bat ở chỗ mới một lần, máy tự đặt lại (trừ khi đã bỏ tick).

## Làm lần đầu

1. **Phòng bàn** → *Thêm nhiều bàn*: ví dụ bàn 1 đến 35.
2. **Thực đơn** → *Nhập từ Excel*: ở phần mềm cũ, xuất danh sách hàng hóa ra file. Mở file, bôi đen cả bảng kèm dòng tiêu đề, Ctrl+C rồi dán vào. Chọn nhóm nào báo về Pha chế, nhóm nào về Bếp.
3. **Cài đặt**: địa chỉ, điện thoại, khổ giấy 80 hoặc 58 mm, thông tin chuyển khoản.
4. **Ca & két** → *Mở ca*: đếm tiền có sẵn trong két, nhập số tờ từng loại (bấm + − hoặc gõ số), phần mềm tự cộng.

## Sửa thực đơn và ảnh món

Vào **Thực đơn**. Sửa tên, giá, nhóm, nơi làm ngay trên bảng: rời ô là tự lưu. Tick nhiều món để đổi nhóm, đổi nơi làm hoặc xóa một lượt. Bấm ô ảnh để chọn ảnh món. Món lỡ xóa khôi phục được ở *Món đã bỏ*.

Mang thực đơn sang máy khác: *Chuyển máy / Nhập* → *Xuất thực đơn*, chép tệp sang máy kia rồi bấm *Nhận tệp thực đơn*. Ảnh món nằm trong `du-lieu/anh/`, bản sao lưu hằng ngày không gồm ảnh.

**Nhóm món:** bấm tên nhóm bên trái để đưa nhóm lên trước hoặc xuống sau khi bán hàng, đổi tên nhóm (trùng tên thì gộp lại), chọn nhóm có in tem.

**Tùy chọn món:** mỗi bộ là một câu hỏi khi gọi món, ví dụ *Cấp độ cay* cho mì cay. *Phải chọn ít nhất* từ 1 trở lên thì bấm món là hiện bảng chọn ngay. Để 0 thì chỉ hiện khi bấm nút **⋯** trên món. Lúc thêm hoặc sửa món có mục *Khi gọi món này thì hỏi* để chọn bộ cho món đó; món mới tự chọn sẵn theo các món cùng nhóm.

## Bán hàng

Bấm vào bàn (hoặc *+ Mang về*) → chọn món → *Báo chế biến* → *Thanh toán*.

Có sẵn 8 ô mang về, *MV 1* đến *MV 8*. Bấm thẳng vào ô, hoặc bấm *+ Mang về* để phần mềm lấy ô trống kế tiếp, xoay vòng đủ 8 số mới dùng lại. Đầy cả 8 thì tự thêm số 9. Đổi số ô ở trang **Phòng bàn**.

| Phím | Việc |
|---|---|
| F1 | Tìm món, gõ không dấu cũng được, Enter để thêm |
| F9 | Báo chế biến, chỉ gửi món mới |
| F3 | In phiếu tạm tính |
| F4 | Thanh toán |

- **Sửa đơn:** nút − + để đổi số lượng, dấu **✕** cuối dòng để xóa, chạm thẳng vào món để sửa đường, đá, cấp độ, topping, ghi chú. Cùng một món thì gom lại, bên dưới ghi từng kiểu. Đơn càng dài chữ càng nhỏ lại để xem được hết.
- Bấm *Thanh toán* thì hiện danh sách món của bàn ở bên trái, đọc lại cho khách kiểm tra rồi mới thu tiền.
- **Khách cùng bàn trả riêng:** trong bảng thanh toán bấm *Thanh toán từng phần*, bấm vào món của khách đó (nút − + nếu chỉ lấy vài phần), thu tiền rồi *Hoàn tất*. Món còn lại vẫn nằm ở bàn, thu tiếp người sau. Giảm giá được chia theo tỉ lệ.
- **Gọi nhiều phần mỗi phần một khác**, ví dụ 6 mì cay 6 cấp độ: nhập số lượng thì hiện ô cho từng phần, chọn cấp cho phần nào xong tự sang phần kế tiếp. Muốn giống hết thì bấm *Giống nhau*. Món nước: chạm món đủ số cốc, chạm vào món đó trong đơn rồi bấm *Mỗi phần một khác*.
- Nút **⋯** trên món: chọn đá, đường, topping, ghi chú, số lượng.
- **Khách gọi thêm topping**: chạm vào món trong đơn. Món nhiều phần thì chọn áp dụng cho mấy phần. Món chưa báo chế biến còn đổi được cỡ, đường, đá, ghi chú. Món đã báo thì thêm được topping và đổi mức đường, đá. Phần mềm in phiếu *THÊM TOPPING* cho nơi làm, đơn mang về có thêm tem *GỌI THÊM* chỉ ghi phần thêm để dán chồng lên tem cũ.
- Hóa đơn cho khách ghi mỗi topping có tiền thành một dòng riêng. Cấp độ, mức đường, đá và ghi chú chỉ có trên phiếu chế biến và tem.
- **Chuyển/Gộp**, **Tách đơn**, **Giảm giá** nằm dưới đơn. Khách ngồi bàn đổi ý mang về: *Chuyển/Gộp → Chuyển thành Mang về*.
- Món chưa báo chế biến thì bớt, xóa thoải mái (khách đổi ý, bấm nhầm), nhưng mỗi lần bớt đều được ghi lại: giờ, bàn, món, số lượng, tiền, người làm. Chủ quán xem ở *Báo cáo*, mục *Món xóa khi chưa báo chế biến*.
- Hủy món đã báo chế biến phải ghi lý do, phần mềm in phiếu hủy và đưa vào báo cáo. Đã nối app quản lý quán thì nhân viên hủy được ngay, không cần mã PIN chủ quán: món hủy tự gửi về app quản lý, điện thoại chủ quán nhận thông báo, chủ quán xem ở trang *Két tiền* và bấm *Đồng ý* hoặc *Không đồng ý*. Laptop đang tắt thì gửi sau khi bật lại (trong 7 ngày). Chủ quán có mặt thì nhập mã PIN để hủy, khi đó không gửi duyệt.
- Thanh toán bằng tiền mặt, chuyển khoản, hoặc kết hợp cả hai.

## Đơn ship

Đơn mang về có thêm nút **Ship** cạnh *Giảm giá*. Bấm vào, nhập tiền ship khách trả (hoặc chạm mức có sẵn) và chạm tên **người đi giao**, rồi *Lưu*. Tiền ship cộng vào tổng khách phải trả và in thành dòng riêng trên hóa đơn; giảm giá chỉ tính trên tiền hàng, không trừ vào tiền ship. Nhập lúc nào cũng được trước khi thanh toán; sửa hoặc bỏ thì bấm lại nút Ship.

Danh sách người đi giao lấy từ app quản lý quán. Đã nối app quản lý thì mỗi hóa đơn được gửi sang đó (món đã bán để trừ kho theo công thức, tiền ship để cộng vào lương người đi giao); laptop tắt thì gửi bù khi bật lại (trong 7 ngày), hủy hóa đơn thì gửi lại để hoàn. Báo cáo và phiếu chốt ca có dòng *Tiền ship* (đã nằm trong doanh thu); file Excel báo cáo có tiền ship theo từng người.

## Gửi ảnh hóa đơn cho khách

Lúc thanh toán tick **Chép ảnh hóa đơn** (cạnh *In hóa đơn*; máy nhớ lựa chọn cho lần sau), rồi *Hoàn tất*. Ở **máy quầy**, ảnh hóa đơn được chép sẵn: mở Zalo, vào cuộc trò chuyện với khách, bấm **Ctrl+V** rồi gửi. Trên **điện thoại** (ô tick tên là *Gửi ảnh hóa đơn*), ảnh hiện lên kèm nút **Gửi qua Zalo…**: chạm vào, chọn Zalo, chọn khách. Ảnh không lưu vào máy nào. Muốn gửi lại hóa đơn cũ: *Hóa đơn* → chạm vào hóa đơn → **Chép ảnh** (điện thoại: **Gửi ảnh**). Ảnh giống hệt hóa đơn in.

Nút *Gửi qua Zalo…* chỉ có khi điện thoại mở POS bằng **địa chỉ https** (iPhone chặn việc này với địa chỉ `http://192.168...`). Làm một lần trên **laptop quán** (đã chạy `cau-noi-laptop.bat`): chép file `https-laptop.bat` vào laptop, bấm đúp. Nếu hiện một đường link thì mở link, đăng nhập Tailscale, bấm bật HTTPS, rồi quay lại cửa sổ. Cuối cùng cửa sổ in ra địa chỉ dạng `https://ten-laptop.tailxxxx.ts.net`. Trên iPhone: bật **Tailscale**, mở địa chỉ đó bằng **Safari**, đăng nhập như thường, *Thêm vào Màn hình chính*. Laptop và Tailscale trên điện thoại phải đang bật thì mới vào được địa chỉ này; địa chỉ cũ vẫn dùng được, chỉ không có nút Gửi.

## Khách ghi nợ

Khách quen uống trước trả sau: khi thanh toán chọn **Ghi nợ**, chạm tên khách (gõ vài chữ để tìm, hoặc *+ Khách mới*), rồi *Hoàn tất*. Hóa đơn vẫn in như thường, có thêm dòng *Ghi nợ (tên khách)*.

Mục **Khách hàng** hiện mỗi khách đang nợ bao nhiêu và tổng tiền khách đang nợ. Chạm vào một khách để xem từng lần ghi nợ, từng lần trả và số còn nợ sau mỗi lần. Khi khách trả: bấm **Khách trả nợ**, chọn *Tiền mặt* hoặc *Chuyển khoản*, số tiền điền sẵn là trả hết (trả bớt thì sửa lại số). **In bảng kê** in các hóa đơn chưa trả để đưa khách xem, kèm mã QR nếu đã bật.

Hóa đơn ghi nợ tính vào doanh thu ngày bán nhưng không vào két. Tiền khách trả nợ bằng tiền mặt cộng vào *Tiền mặt phải có* của ca đang thu. Phiếu chốt ca và Báo cáo có dòng *Ghi nợ* và *Khách trả nợ*. Báo cáo két gửi sang app quản lý quán tính theo tiền thật đã thu: trừ phần ghi nợ, cộng phần thu nợ. Hủy hóa đơn ghi nợ thì nợ của khách tự giảm; nếu khách đã trả hoặc được giảm phần nợ đó thì phải hủy lần trả hoặc lần giảm nợ trước. Hủy một lần trả nợ (trong ca đang mở) và xóa khách cần mã PIN chủ quán; khách còn nợ thì không xóa được.

**Điều chỉnh nợ (chỉ chủ quán):** chạm vào khách, bấm **Điều chỉnh nợ**, chọn *Tăng nợ* (ví dụ nhập nợ cũ trong sổ) hoặc *Giảm nợ* (bớt cho khách, *Xóa hết nợ*), nhập số tiền và lý do. Cần mã PIN chủ quán; chưa đặt PIN thì phải đặt trước ở *Cài đặt*. Trên điện thoại chỉ tài khoản chủ quán làm được. Điều chỉnh không tính vào két hay doanh thu. Lần điều chỉnh hiện trong lịch sử của khách, bấm *Hủy* cạnh nó để bỏ.

## Tự tặng món theo ngày

Ví dụ thứ 4 gọi mì cay tặng trà chanh. Đúng ngày, mỗi phần mì cay thêm vào đơn thì phần mềm **tự thêm một trà chanh tặng giá 0** và báo trên màn hình, gọi ở máy quầy hay điện thoại đều vậy. Món tặng đi theo phiếu chế biến và hóa đơn như món thường.

- Bớt mì cay thì món tặng chưa báo chế biến tự bớt theo. Món tặng đã báo thì phần mềm nhắc để tự hủy.
- Khách không lấy thì xóa món tặng khỏi đơn như món thường.
- Không bấm tay thêm món tặng quá số mì cay trong đơn được, nên không bị tặng hai lần.
- Món tặng đang báo hết thì không thêm được, màn hình bán hàng hiện chữ đỏ để nhân viên biết mà báo khách.

Đổi ngày, nhóm món, món tặng hoặc tắt: *Cài đặt → Tự tặng món theo ngày*. Món tặng phải là món giá 0 trong thực đơn.

## Mức đường, mức đá

Khi gọi món, đường và đá nằm chung khối *Topping*, bấm mốc 0, 30, 50 hoặc 70%. Không bấm nghĩa là bình thường. Mốc đã chọn in đậm trên tem và có trên phiếu pha chế. Muốn 2 cốc cùng món khác mức: chạm vào món trong đơn rồi bấm *Mỗi phần một khác*.

Bật, tắt hoặc thêm mốc ở **Cài đặt → Mức đường, mức đá**, kèm nhóm món được áp dụng.

## Mã QR chuyển khoản

Vào **Cài đặt → Mã QR chuyển khoản**: chọn ngân hàng, nhập số tài khoản, bấm *Xem thử mã QR* rồi dùng app ngân hàng quét thử. Đúng tên chủ tài khoản thì tick *Dùng mã QR* và *Lưu cài đặt*. Mã có sẵn số tiền và tên bàn, hiện lúc thanh toán chuyển khoản và in trên phiếu tạm tính. Phần mềm không tự biết tiền đã về, thu ngân phải xem tài khoản trước khi bấm *Hoàn tất*.

Khách muốn quét mã trên giấy thì lúc thanh toán chọn *Chuyển khoản* (hoặc *Kết hợp*), tick **In kèm mã QR** cạnh *In hóa đơn*: hóa đơn in ra có mã QR đúng số tiền chuyển khoản. Máy nhớ lựa chọn này cho lần sau.

## Thông báo về điện thoại

Máy bán hàng báo về điện thoại của bạn khi **khách vào** (bàn trống được thêm món đầu tiên), khi **khách thanh toán** (bàn, số tiền, cách trả, thu ngân) và khi **hủy món** đã báo chế biến (món, tiền, lý do, người hủy). Mục *Chốt ca, chi tiền từ két* báo khi chốt ca (doanh thu, thừa thiếu, tiền lấy ra, tiền còn lại), khi chi tiền từ két, khi tiền đầu ca lệch với ca trước để lại và khi sao lưu ra USB bị lỗi.

1. Cài app **ntfy** trên điện thoại (App Store hoặc CH Play).
2. Ở máy bán hàng vào **Cài đặt → Thông báo về điện thoại**: bấm *Tạo tên mới* (hoặc nhập tên kênh đang dùng cho app quản lý quán để mọi tin về một chỗ), tick các mục muốn báo rồi *Lưu cài đặt*.
3. Trên điện thoại mở ntfy, bấm **+**, nhập đúng tên kênh đó. Quay lại máy bán hàng bấm *Gửi thử*.

Ai biết tên kênh cũng đọc được tin, nên đừng đặt tên dễ đoán và đừng chia sẻ. Máy bán hàng cần Internet; mất mạng thì vẫn bán bình thường, tin sẽ gửi bù khi có mạng lại (tin cũ quá 2 giờ thì bỏ). Hủy món vẫn gửi sang app quản lý để bạn duyệt như trước.

## Điện thoại vào POS

Chủ quán và nhân viên dùng được POS trên điện thoại. **Chủ quán** đăng nhập bằng mã PIN chủ quán, làm được mọi việc như ở quầy. **Nhân viên** đăng nhập bằng tên + mã PIN chấm công (lấy từ app quản lý quán), chỉ order, báo chế biến, chuyển/tách đơn, ghi tiền ship; không thu tiền, không giảm giá, không xem báo cáo. Phiếu chế biến, tem, hóa đơn bấm từ điện thoại đều do **máy quầy in ra**, nên máy quầy phải đang mở POS (phiếu chờ quá 30 phút thì bỏ). Đơn order ở điện thoại hiện ngay ở quầy và ngược lại (vài giây).

**Bật ở máy quầy:** *Cài đặt → Điện thoại vào POS*, tick *Cho điện thoại, máy tính bảng vào POS*, *Lưu cài đặt*. Lần đầu Windows hỏi có cho Python dùng mạng không: bấm **Allow access** (tick cả hai ô mạng). Ngay dưới ô vừa tick hiện địa chỉ để mở trên điện thoại, dạng `http://192.168.1.x:8099`. Nên đặt IP cố định cho máy quầy trong modem để địa chỉ không đổi.

**Ở quán:** điện thoại bắt Wi-Fi quán, mở Safari/Chrome vào địa chỉ trên, chọn tên, nhập PIN. Muốn mở nhanh thì *Thêm vào Màn hình chính*. Mỗi lần đăng nhập dùng được 12 giờ; bấm *Thoát* khi đưa máy cho người khác.

**Ở xa (qua Tailscale):** máy quầy Windows 7 không cài được Tailscale, nên **laptop quán** (đang có Tailscale cho app quản lý) chuyển tiếp cổng 8099 sang máy quầy. Làm một lần trên laptop quán: chép file `cau-noi-laptop.bat` vào laptop, bấm chuột phải → *Run as administrator*, nhập IP máy quầy (xem ở *Cài đặt → Điện thoại vào POS*). File tự đặt chuyển tiếp cổng và mở tường lửa chỉ cho máy trong Tailscale của bạn, cuối cùng in ra địa chỉ dạng `http://100.x.x.x:8099`.

Sau đó trên điện thoại bật Tailscale, mở địa chỉ đó (địa chỉ Tailscale của laptop, cổng 8099) ở đâu cũng được. Laptop quán phải bật và có mạng thì mới vào từ xa được. Máy quầy phải giữ **IP cố định** (đặt trong modem); đổi IP thì chạy lại file với IP mới.

**Chuông báo chế biến trên laptop:** laptop có loa kêu "ting ting" mỗi khi **điện thoại** báo chế biến (món báo ở máy quầy thì không kêu, máy quầy cũng không kêu). Máy quầy phải bật *Điện thoại vào POS* như trên. Chép file `Chuong-laptop.bat` vào laptop, bấm đúp, lần đầu nhập IP máy quầy (nhớ cho các lần sau). Một cửa sổ nhỏ *Chuông báo chế biến* mở ra, hiện **● Đang nghe** và danh sách bàn vừa báo; thu nhỏ được nhưng đừng đóng. Bấm *Thử chuông* để chỉnh âm lượng loa. Không cần đăng nhập; máy quầy tắt rồi bật lại thì cửa sổ tự nối lại. Lần chạy đầu file hỏi *Tự mở cửa sổ chuông mỗi khi bật laptop?*, bấm **C** là xong: laptop bật lên tự mở cửa sổ, máy quầy chưa bật thì cửa sổ chờ và tự nối khi máy quầy lên. Muốn bỏ tự mở: bấm Windows + R, gõ `shell:startup`, xóa lối tắt *An Coffee Chuong*. Chỉ để một cửa sổ chuông, mở hai cửa sổ thì kêu hai lần. Cửa sổ chuông gần như không tốn gì: trong lúc chờ không chạy gì cả, mỗi lần hỏi máy quầy chỉ vài trăm byte. Mở bằng trình duyệt thường (`http://IP-máy-quầy:8099/#/chuong`) cũng được, nhưng phải bấm *Bật chuông* một lần mỗi khi mở trang.

**Gọi quán từ điện thoại:** chủ quán đăng nhập POS trên điện thoại, bấm **🔔 Gọi quán** ở góc trên bên trái, chọn lời gọi có sẵn hoặc gõ lời khác. Laptop có cửa sổ chuông ở trên reo to và hiện lời gọi cả màn hình cửa sổ, đồng thời màn hình POS ở máy quầy hiện thanh đỏ (không kêu). Nhân viên bấm **Đã nghe** ở máy nào cũng được, máy kia tắt theo; lúc đó điện thoại báo *Nhân viên đã nghe*. Sau 1 phút không ai bấm thì thôi reo và ghi cuộc gọi nhỡ. Ở đâu cũng gọi được, miễn laptop và máy quầy đang bật, cửa sổ chuông đang mở. Laptop chưa mở cửa sổ chuông thì điện thoại báo ngay, lời gọi chỉ hiện ở máy quầy.

**Phím tắt Gọi quán trên màn hình iPhone:** mở POS bằng Safari (địa chỉ Tailscale để ở đâu cũng gọi được), bấm *Gọi quán → Đưa phím tắt ra màn hình điện thoại*. Ở trang hiện ra, bấm nút *Chia sẻ → Thêm vào MH chính → Thêm*. Chạm biểu tượng chuông là gọi được, không phải đăng nhập. Phím tắt chỉ gọi được, không xem hay sửa được gì trong POS; đừng gửi địa chỉ của nó cho người khác vì ai có cũng gọi được.

## Nhân viên mở ca

Mở ca phải đếm và nhập tiền có sẵn trong két; két trống thì nhập 0 vào ô *Tiền lẻ*. Bỏ trống thì không mở được, vì tiền lẻ có sẵn sẽ thành tiền thừa lúc chốt ca. Nhập nhầm thì chủ quán bấm *Ca & két → Sửa tiền đầu ca*, cần mã PIN.

Lúc mở ca, phần mềm hiện *Ca trước để lại* bao nhiêu và báo ngay nếu đếm thừa hoặc thiếu. Vẫn mở ca được khi lệch; số lệch hiện ở *Ca & két*, in trên phiếu chốt ca và báo về điện thoại.

Đã nối app quản lý quán (xem *Cách nối* bên dưới) thì nhân viên mở ca bằng tên và **mã PIN chấm công** của mình: *Ca & két → Mở ca*, chạm vào tên, nhập PIN, nhập tiền trong két. Danh sách nhân viên và PIN lấy từ app quản lý, không phải nhập lại ở đây. Ai chưa có PIN thì đặt ở app quản lý.

- **Đổi người giữa ca:** chạm vào *Ca: tên* ở góc trên bên phải, người mới chạm tên mình và nhập PIN. Từ đó hóa đơn và món hủy ghi tên người mới.
- Mỗi hóa đơn ghi người thu tiền (xem ở trang *Hóa đơn*), món hủy ghi người hủy (xem ở *Báo cáo*).
- **Laptop tắt hoặc mất Wi-Fi:** ai đã mở ca được ở máy này một lần thì vẫn vào được bằng PIN cũ. Người chưa vào lần nào thì phải chờ nối lại, hoặc chủ quán bấm *Chủ quán mở ca* rồi nhập mã PIN chủ quán.
- Đổi PIN hoặc cho nghỉ ở app quản lý thì lần nối được kế tiếp máy bán hàng tự cập nhật.
- Các việc cần mã PIN chủ quán vẫn như cũ (xem mục *Mã PIN chủ quán*).

Chưa nối app quản lý thì mở ca như trước, gõ tên người thu ngân.

## Cuối ca

**Ca & két** → *Chốt ca*: đếm tiền trong két, nhập số tờ từng loại 500.000, 200.000… đến 1.000, tiền xu hoặc số lẻ ghi vào ô *Tiền lẻ*. Phần mềm tự cộng tổng. Ô *Tiền lấy ra khỏi két* tự điền phần vượt quá tiền đầu ca, sửa được nếu lấy số khác; ngay dưới là số *Còn lại trong két* để bàn giao ca sau. Hai số này in trên phiếu chốt ca và hiện ở bảng *Các ca đã chốt*. Phiếu in khi chủ quán đã nhập PIN có đủ số để điền phần Két tiền bên phần mềm quản lý quán. Hóa đơn chỉ hủy được khi ca của nó chưa chốt.

**Két thừa hoặc thiếu chỉ chủ quán xem được.** Nhân viên chỉ đếm rồi chốt, màn hình và phiếu chốt ca của nhân viên không có số tiền phải có, để đếm thật chứ không gõ cho khớp. Chủ quán có ba cách xem: thông báo *Chốt ca* trên điện thoại; bảng *Các ca đã chốt* (bấm **Quản lý**, nhập PIN); hoặc xem ngay lúc chốt bằng nút *Chủ quán xem thừa thiếu*. Chưa đặt mã PIN chủ quán thì ai cũng xem được.

**Tìm lý do lệch:** chủ quán đã nhập PIN mà bấm *Chốt ca* khi còn lệch thì phần mềm hiện các chỗ có thể là lý do: tiền đầu ca nhập sai, hóa đơn ghi chuyển khoản nhưng khách đưa tiền mặt, đơn chưa bấm thanh toán, quên thối tiền, tiền chi đã ghi mà chưa lấy ra… Chỗ nào ghi *Trùng đúng số tiền* thì xem trước. Đây là gợi ý, phải hỏi lại người đứng quầy hoặc xem app ngân hàng rồi mới sửa. Tìm ra thì bấm nút sửa ngay tại đó; không tìm ra thì ghi vào *Ghi chú* rồi bấm *Vẫn chốt ca*. Ca đã chốt thì chủ quán bấm *Vì sao?* ở bảng *Các ca đã chốt*.

**Bấm nhầm cách trả:** vào *Hóa đơn*, chạm hóa đơn, bấm *Sửa cách trả*. Chỉ sửa được khi ca chưa chốt. Đổi sang chuyển khoản cần mã PIN chủ quán, đổi sang tiền mặt thì không. Lần sửa được ghi lại trên hóa đơn.

Đã nối app quản lý quán thì ca vừa chốt **tự gửi** sang đó, không phải bấm gì: thừa thiếu két hiện ở Tổng quan và Rà soát tuần, tiền chi từ két vào *Tài chính → Chi phí khác* để chủ quán phân loại. Laptop đang tắt thì gửi bù khi bật lại, trong vòng 7 ngày.

**Cách nối:** *Cài đặt → Nối app quản lý quán*, nhập địa chỉ hiện ở cửa sổ app quản lý trên laptop, ví dụ `192.168.1.20:8080`, bấm *Kiểm tra* rồi *Lưu cài đặt*. Nên đặt IP cố định cho laptop.

**Thực đơn sang app quản lý:** đã nối thì cứ 3 phút máy bán hàng gửi thực đơn sang để chủ quán soạn công thức trừ kho (menu *Công thức* bên app quản lý). Món mới chủ quán tạo ở app quản lý (bấm *+ Thêm món mới*) tự vào thực đơn máy bán hàng trong vài phút, với đúng nhóm, size, giá; ảnh món thì thêm ở trang **Thực đơn** như thường. Món trùng tên với món đang bán thì không thêm. Muốn đổi tên hay giá món thì sửa ở máy bán hàng.

## Mã PIN chủ quán

Đặt ở **Cài đặt**. Có mã PIN thì thanh trên chỉ hiện các mục nhân viên cần; bấm **Quản lý** rồi nhập PIN để hiện thêm *Báo cáo*, *Phòng bàn*, *Cài đặt* và sửa *Thực đơn* (lúc khóa trang này tên là *Báo hết món*). Các việc này cần PIN mới làm được: hủy hóa đơn, xem báo cáo và hóa đơn ca cũ, sửa thực đơn, bàn, cài đặt, giảm giá, hủy món đã báo chế biến (khi chưa nối app quản lý quán). Bán hàng, thu tiền, chốt ca và báo hết món không cần mã.

Ở màn bán hàng, mỗi lần nhập mã chỉ làm được một việc. Ở các trang khác, phần mềm khóa lại khi bấm *Khóa lại*, khi về trang Bán hàng, hoặc sau 10 phút không dùng.

## Máy in

Vào **Cài đặt → In ấn**. Chọn máy in cho hóa đơn và cho từng khu chế biến, rồi bấm *In thử* và *Lưu cài đặt*.

- **Máy in đã cài trong Windows** (USB hoặc LAN): chọn theo tên trong danh sách.
- **Máy in LAN chưa cài**: chọn *Máy in LAN, nhập IP…*. Máy tính và máy in phải chung mạng. Xem IP bằng cách tắt máy in, giữ nút FEED rồi bật lại, máy sẽ in ra tờ thông số. Nên đặt IP cố định.
- Khu chế biến để trống thì in chung máy in hóa đơn.
- Phiếu chế biến chừa trống 14 mm ở đầu để kẹp vào thanh giữ bill mà không che số bàn. Thanh kẹp sâu hơn hoặc nông hơn thì đổi số mm ở *Cài đặt → In ấn → Chừa trống đầu phiếu chế biến*.
- In bị tràn hoặc thiếu mép phải: đổi khổ giấy sang *80 mm, máy 180 dpi* hoặc *58 mm*.

**Tem dán cốc qua mạng LAN:** máy in tem cắm dây mạng thì vào *Cài đặt → Tem dán cốc*, chọn *Máy in tem LAN, nhập IP…*, gõ IP máy in tem (ví dụ 192.168.1.200), bấm *In thử* rồi *Lưu cài đặt*. Không cần cài driver. Cỡ giấy lấy theo ô *Cỡ tem*.

**Tem dán cốc qua USB:** cài máy in tem vào Windows trước, chọn đúng cỡ giấy tem trong driver. Đặt tên máy in trong Windows là **MAYTEM** thì phần mềm tự dùng, tên khác thì chọn ở *Cài đặt → Tem dán cốc*. Cỡ tem có sẵn là 50 x 30 mm. Bấm *In thử* để xem. Tem in lúc báo chế biến, chỉ cho đơn mang về, mỗi cốc một tem.

Hóa đơn, phiếu tạm tính và ảnh hóa đơn gửi khách có logo quán ở trên cùng. Phiếu chế biến và tem không có logo cho gọn.

Hóa đơn và phiếu chế biến dùng máy in nhiệt chuẩn ESC/POS, không in được ra máy A4.

## Dữ liệu

Nằm trong `du-lieu/pos.db`. Mỗi ngày phần mềm tự sao lưu một bản vào `du-lieu/sao-luu/`, giữ 30 bản. 

**Sao lưu sang laptop:** khi đã nối app quản lý quán, máy quầy tự gửi dữ liệu và ảnh món sang laptop mỗi ngày và sau mỗi lần chốt ca, laptop giữ 30 ngày gần nhất. Laptop tắt thì 10 phút thử lại một lần. Xem lần gửi gần nhất ở *Cài đặt → Sao lưu sang laptop*; quá 3 ngày không gửi được thì trang *Ca & két* hiện chữ đỏ.

**Sao lưu ra USB (nên bật):** cắm một USB để luôn ở máy quầy, vào *Cài đặt → Sao lưu ra USB → Chọn USB*, chạm vào USB rồi bấm *Dùng nơi này*. Phần mềm tự chép dữ liệu và ảnh món mỗi ngày và sau mỗi lần chốt ca, giữ 30 ngày gần nhất. USB bị rút hoặc hỏng thì trang *Ca & két* hiện chữ đỏ, điện thoại cũng nhận tin (nếu đã bật mục chốt ca). USB có toàn bộ hóa đơn và công nợ nên đừng cho mượn.

**Lấy lại dữ liệu từ laptop:** trong app quản lý quán, *Cài đặt → Truy cập & sao lưu* có ghi thư mục chứa bản sao. Chép tệp `pos_nămthángngày.db` mới nhất và thư mục `anh` trong đó vào USB, rồi làm như với USB dưới đây.

**Lấy lại dữ liệu từ USB:** tắt phần mềm, chép tệp `pos_nămthángngày.db` mới nhất trong USB vào thư mục `du-lieu`, đổi tên thành `pos.db`; chép thư mục `anh` trong USB vào `du-lieu`.

## Chuyển dữ liệu sang máy khác

Gói cài chỉ có sẵn thực đơn và bàn. Muốn mang cả hóa đơn cũ: tắt phần mềm ở cả hai máy, chép thư mục `du-lieu` sang cùng chỗ với `Chay.bat` ở máy mới. Chỉ bán trên một máy, vì hai máy không tự đồng bộ với nhau.

## Cập nhật phần mềm

**Cài đặt → Cập nhật phần mềm** (nút chỉ hiện khi đã có nơi lấy bản mới). Phần mềm tự sao lưu, chạy thử bản mới trên bản sao dữ liệu, đạt mới cài rồi mở lại. Bản trước được giữ trong `du-lieu/ban-cu/`: muốn quay lại thì tắt phần mềm, chép các tệp trong đó đè ra cạnh `Chay.bat`.

**Cập nhật khi ở nhà:** đăng nhập POS trên điện thoại hoặc máy tính bằng mã PIN chủ quán (xem phần *Dùng POS trên điện thoại*), vào **Cài đặt → Cập nhật phần mềm**. Máy quầy tự tải, chạy thử, cài rồi mở lại; màn hình ở quầy tự tải lại trang, điện thoại phải đăng nhập lại. Máy quầy phải đang mở POS bằng `Chay.bat` (để tự mở lại được). Nhân viên không cập nhật được. Nên bấm lúc quán vắng: trong khoảng 1 phút máy quầy không bán được.

Cập nhật bằng tay: tắt phần mềm, giải nén đè lên thư mục cũ. Thư mục `du-lieu` vẫn giữ nguyên.
