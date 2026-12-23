"""Sinh ma trận truy vết FR/NFR -> hiện trạng -> giai đoạn. Chạy: python build_matrix.py"""
import json, openpyxl
from openpyxl.styles import PatternFill, Font, Alignment
from pathlib import Path
ROOT = Path(__file__).resolve().parent
d = json.loads((ROOT / 'req.json').read_text(encoding='utf-8'))
for group, count in [('fr', 184), ('nfr', 58)]:
    codes = [r['code'] for r in d[group]]
    if codes != [f'{group.upper()}-{i:03d}' for i in range(1, count + 1)]:
        raise ValueError(f'Mã {group} bị trùng, thiếu hoặc sai thứ tự')
R = lambda a, b: set(range(a, b + 1))
# ---- FR: hiện trạng (D=Đã có, P=Một phần, N=Chưa) -----
FR_D = {1,2,4,7,8,9,11,13,14,15,16,19,20,21,22,25,26,29,32,33,36,38,39,43,44,45,46,47,49,50,51,53,55,56,57,58,60,62,63,64,65,66,67,68,69,70,71,72,73,75,76,77,78,79,81,82,85,86,87,90,91,92,93,95,97,98,99,103,104,105,106,107,108,109,110,111,114,115,117,118,120,121,122,123,127,128,129,130,131,132,133,134,138,139,146,147,149,150,151,152,153,154,155,158,159,160,161,162,163,168,174,181,183}
FR_P = {3,5,6,10,12,17,23,27,28,30,31,34,35,37,40,41,45,52,54,59,61,74,80,83,84,88,96,100,101,102,112,113,116,119,126,135,136,140,141,143,156,164,165,166,169,170,171,172,175,176,178,184}
FR_P -= FR_D
# ---- giai đoạn ----
def phase_fr(n):
    if n in {175,176,177,178,179,180,182,183,184,181,174,156,6}: return "G1 Nền tảng, bảo mật, đa khách hàng"
    if n in {17,18,23,24,41,83,126,142,148,124,125,135,136,137,143,145,144,132,140,141,120,121,122,123,127,128,129,130,131,133,134,138,139,146,147,42,88,89}: return "G2 Vận hành, GPS, giờ lái xe"
    if 28<=n<=49 and n not in {42} or 71<=n<=96 or 50<=n<=70: return "G3 Tối ưu thuật toán"
    if 97<=n<=119 or 149<=n<=173: return "G4 Kinh tế, dashboard, báo cáo"
    return "G5 Đơn hàng, danh mục, nhập liệu"
NOTE_D = "Có trong MVP; chưa có kiểm thử riêng theo từng FR"
NOTE = {
 3:"Chưa có trường yêu cầu đặc biệt trên form đơn", 5:"Có ghi chú; chưa đính kèm tài liệu", 6:"Có khóa/mở khách hàng; kiểm tra chặn tạo đơn cần rà lại",
 10:"Chưa có sửa đơn kèm lịch sử thay đổi", 12:"Có danh sách; chưa phân trang, sắp xếp", 17:"Chưa có lịch làm việc, ngày nghỉ", 18:"Chưa có bảo dưỡng", 23:"Mới xét trùng chuyến; chưa xét lịch nghỉ",
 24:"Chưa có", 27:"Có; chưa xét lịch nghỉ, bảo dưỡng", 35:"Nhập tọa độ thủ công; chưa tự đổi địa chỉ sang tọa độ", 37:"Chọn tay; chưa gợi ý tự động",
 40:"Chỉ sắp thứ tự điểm dừng trong tập đơn đã chọn; chưa tự phân bổ", 41:"Chưa kiểm tra giờ làm việc tài xế", 42:"Chưa có điều chỉnh phương án sau khi lập", 48:"Chưa có (cần tự phân bổ)",
 83:"Có cửa sổ thời gian; chưa có giới hạn giờ lái xe", 84:"Vét cạn tối đa 3 đơn; chưa có bộ giải cho quy mô lớn", 88:"Chưa xử lý sự kiện thay đổi", 89:"Chưa có phương án dự phòng",
 96:"Có lý do loại đơn; chưa giải thích xếp hạng", 100:"Có tham số trong CSDL; chưa có màn hình", 101:"Chưa có màn hình nhập chi phí thực tế", 112:"Chưa ghi nguyên nhân chênh lệch",
 113:"Có tính tăng thêm; chưa tách chi phí phải chịu dù không ghép", 116:"Chỉ tổng; chưa theo khoản mục", 119:"Chưa so sánh A và B đầy đủ", 124:"Chưa có ảnh, chữ ký giao nhận", 125:"Chưa có",
 126:"Chưa nhận GPS", 135:"Chưa", 136:"Chưa", 137:"Chưa", 140:"Có tạm dừng và tiếp tục", 141:"Có hủy chuyến; chưa xác thực lại bước hai", 142:"Chưa", 143:"Có danh sách; chưa tiến độ và bản đồ trực tiếp", 144:"Chưa có danh sách sự cố riêng",
 145:"Chưa", 148:"Chưa", 156:"Chưa có bộ lọc đầy đủ", 157:"Chưa có quản lý mẫu báo cáo", 164:"Chưa so sánh kỳ", 165:"Dashboard cơ bản", 166:"Lọc cơ bản", 167:"Chưa có mẫu báo cáo", 169:"Có bảng, chưa truy cập sâu", 170:"Chưa", 171:"Chưa có báo cáo theo ngày, tuần, tháng", 172:"Chưa",
 173:"Chưa xuất Excel, PDF", 175:"Có tạo, khóa, đặt lại mật khẩu; chưa gán phạm vi dữ liệu, cấu hình chính sách mật khẩu", 176:"Có xe, tài xế, khách hàng, địa điểm; chưa loại hàng, tương thích, năng lực", 177:"Chưa có nhãn nguồn dữ liệu", 178:"Có bảng tham số; chưa màn hình",
 179:"Chưa có MFA", 180:"Chưa có xác thực lại", 182:"Chưa có sao lưu, khôi phục", 184:"Chưa có lịch sử sao lưu", 183:"Có xem; chưa lọc chi tiết",
 28:"Nhập thủ công qua form lập chuyến", 30:"Nhập thủ công", 31:"OSRM và Haversine; chưa bản đồ mạng lưới", 34:"Kiểm tra cơ bản", 52:"Điểm kết thúc cố định là điểm xuất phát chiều đi", 54:"Qua OSRM", 59:"Theo năng lực xe; chưa kiểm hàng dễ vỡ", 61:"Có kiểm tra cơ bản", 74:"Dùng giá cước; chưa phụ thu",
 80:"Giới hạn 3 đơn", 102:"Có dữ liệu thực tế cơ bản", 164:"Chưa", 171:"Chưa", 128:"Có",
}
FR_P.add(177)
NOTE.update({
    80: 'Lập thủ công tối đa 8 đơn; cần kiểm chứng giới hạn của từng chế độ tối ưu',
    96: 'Đã giải thích sàng lọc, xếp hạng và lợi nhuận; cần đối chiếu các trường hợp đồng hạng',
    143: 'Có theo dõi vị trí theo chuyến; cần nghiệm thu bản đồ và tiến độ thực địa',
    177: 'Kịch bản cục bộ độc lập, nhãn giả lập trên giao diện, API và báo cáo (tests/test_scenario.py). Thiếu nhãn thực tế/tham khảo từng dòng.',
})
rows=[]
for x in d['fr']:
    n=int(x['code'][3:]); st = "Đã có" if n in FR_D else "Một phần" if n in FR_P else "Chưa"
    rows.append([x['code'], x['sys'].replace('HỆ CHỨC NĂNG ',''), x['prio'], (x['desc'] or '')[:200], st, NOTE.get(n, NOTE_D if st=="Đã có" else ""), "Đã xong" if st=="Đã có" else phase_fr(n)])
# ---- NFR ----
NFR_D = {16,17,20,22,23,24,25,28,29,31,33,34,35,37,43,44,45,47,48,49,50,52}
NFR_P = {1,2,3,5,7,8,9,11,15,30,38,39,41,46,51,56,58}
NFR_P -= NFR_D
NN = {1:"Cần đo bằng kiểm thử tải",2:"Cần đo",3:"Cần đo",4:"Cần bộ giải và đo",5:"Cần đo",7:"Cần đo",8:"Có ràng buộc CSDL; thiếu khóa lạc quan",9:"Cần chạy dài hạn",11:"Giao dịch nguyên tử; cần kiểm tra phục hồi",
 15:"Có cấu trúc mô-đun; cần rà",30:"Có theo vai trò; chưa theo phạm vi dữ liệu",38:"Có; cần tách quyền xuất báo cáo",39:"Chưa có xuất báo cáo",41:"Có nhật ký; chưa ghi điều chỉnh phương án",46:"Có",51:"Có cho hủy; chưa cho điều chỉnh",56:"Có cột phiên bản; chưa kiểm tra khi lưu",58:"Chưa ghi chú trên giao diện",
 32:"Chưa", 36:"Chưa", 40:"Một phần", 42:"Chưa", 53:"Chưa", 54:"Chưa", 55:"Chưa mã hóa cột; chưa HTTPS", 57:"Chưa", 10:"Cần đo khi chạy thật", 12:"Chưa", 13:"Cần hạ tầng", 14:"Cần kiểm chứng trên Windows và Linux", 18:"Chưa", 19:"Chưa", 21:"Chưa có tác vụ nền", 26:"Chưa", 27:"Chưa", 6:"Cần đo", 13:"Cần hạ tầng"}
NFR_P.add(27)
NN.update({
    6: 'Đã đo đọc 10.000 đơn; chưa thử tăng đồng thời cả đội xe, tài xế và chuyến',
    14: 'Đã thử Windows và PostgreSQL nhúng; còn Linux, TLS và PostgreSQL riêng',
    27: 'Đo đồng thời đọc API và ghi GPS theo lô (tests/gps_report.json). Chưa nghiệm thu dài hạn, nhiều thiết bị trên hạ tầng triển khai.',
    38: 'Có quyền xuất riêng; cần kiểm tra phạm vi và vai trò trên toàn bộ báo cáo',
    40: 'Có RLS và phân quyền; chưa nghiệm thu đầy đủ bảo vệ dữ liệu đầu cuối',
    57: 'Chưa chốt chính sách lưu trữ, lưu trữ dài hạn và ngoại lệ pháp lý',
    58: 'Có cảnh báo trên giao diện lập kế hoạch và báo cáo; cần kiểm tra mọi định dạng xuất',
})
def phase_nfr(n):
    if n in {1,2,3,4,5,6,7,8,9,10,11,13,14,27}: return "G6 Bằng chứng đo và hạ tầng"
    if n in {12,26,57,13}: return "G1 Nền tảng, bảo mật, đa khách hàng"
    if n in {18,19,21,15,56,58}: return "G5 Đơn hàng, danh mục, nhập liệu" if n in {18,19} else "G1 Nền tảng, bảo mật, đa khách hàng"
    if n==39 or n==41: return "G4 Kinh tế, dashboard, báo cáo" if n==39 else "G2 Vận hành, GPS, giờ lái xe"
    return "G1 Nền tảng, bảo mật, đa khách hàng"
nrows=[]
for x in d['nfr']:
    n=int(x['code'][4:]); st="Đã có" if n in NFR_D else "Một phần" if n in NFR_P else "Chưa"
    nrows.append([x['code'], x['sec'], x['prio'], (x['desc'] or '')[:200], st, NN.get(n, NOTE_D if st=="Đã có" else ""), "Đã xong" if st=="Đã có" else phase_nfr(n)])
report = ROOT.parents[1] / 'tests' / 'last_run.json'
res = json.loads(report.read_text(encoding='utf-8')) if report.is_file() else {}
from evidence import EV
def apply_ev(data):
    for r in data:
        ev = EV.get(r[0]); r.append("")
        if not ev: continue
        needles, st, note = ev
        r[7] = "; ".join(needles)
        matches = [[v for k, v in res.items() if n in k] for n in needles]
        if matches and all(group and all(v is True for v in group) for group in matches):
            r[4], r[5] = st, note + " [đã kiểm thử tự động]"
            r[6] = "Đã xong" if st == "Đã có" else r[6]
        else:
            if r[4] == 'Đã có': r[4] = 'Một phần'
            r[6] = 'Cần kiểm chứng lại'
            r[5] = "KIỂM THỬ CHƯA ĐẠT/THIẾU: " + note
apply_ev(rows); apply_ev(nrows)
for data, source in ((rows, d['fr']), (nrows, d['nfr'])):
    for row, req in zip(data, source):
        row[3] = req['desc']
        if not row[7] and row[4] == 'Đã có':
            row[6] = 'Cần bổ sung bằng chứng'
        elif row[4] != 'Đã có' and row[6] == 'Đã xong':
            row[6] = 'Cần nghiệm thu bổ sung'
(ROOT / 'matrix.json').write_text(json.dumps(dict(fr=rows,nfr=nrows),ensure_ascii=False,indent=1), encoding='utf-8')
wb=openpyxl.Workbook(); col={"Đã có":"C6EFCE","Một phần":"FFEB9C","Chưa":"FFC7CE"}
for name,data,hd in [("FR",rows,["Mã","Hệ chức năng","Ưu tiên","Yêu cầu","Hiện trạng","Ghi chú","Giai đoạn","Bằng chứng kiểm thử (tests/e2e.py)"]),("NFR",nrows,["Mã","Nhóm","Ưu tiên","Yêu cầu","Hiện trạng","Ghi chú","Giai đoạn","Bằng chứng kiểm thử (tests/e2e.py)"])]:
    ws=wb.create_sheet(name); ws.append(hd)
    for c in ws[1]: c.font=Font(bold=True,color="FFFFFF"); c.fill=PatternFill("solid",fgColor="3452D9")
    for r in data:
        ws.append(r); ws.cell(ws.max_row,5).fill=PatternFill("solid",fgColor=col[r[4]])
    for i,w in enumerate([9,30,9,80,11,50,34,60],1): ws.column_dimensions[chr(64+i)].width=w
    for row in ws.iter_rows(min_row=2): 
        for c in row: c.alignment=Alignment(wrap_text=True,vertical="top")
    ws.freeze_panes="A2"; ws.auto_filter.ref=ws.dimensions
del wb["Sheet"]; wb.save(ROOT / 'Ma_tran_truy_vet_FR_NFR.xlsx')
from collections import Counter
for nm,data in [("FR",rows),("NFR",nrows)]:
    c=Counter(r[4] for r in data); print(nm,len(data),dict(c))
    print(' ',dict(Counter(r[6] for r in data if r[4]!="Đã có")))
