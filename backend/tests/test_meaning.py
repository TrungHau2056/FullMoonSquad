"""Câu đúng số nhưng sai ý phải bị chặn (validator/meaning.py). Số liệu lấy từ bốn ca của đề."""
import pytest

from app.validator.meaning import OrderMeaning, meaning_errors
from app.validator.validator import executed_claims

COD = OrderMeaning("OPEN", "COD_NOT_REMITTED", 418460, 79, {418460}, set())
WAIT = OrderMeaning("WAIT", "IN_TRANSIT", 0, 0)
TWICE = OrderMeaning("OPEN", "DUPLICATE_CAPTURE", -922807, 0, set(), {931000})
WRONG_LINK = OrderMeaning("OPEN", "ORDER_MAPPING_ERROR", 0, 0)
ORDERS = {"ORD-00047": COD, "ORD-02186": WAIT, "ORD-00373": TWICE, "ORD-00219": WRONG_LINK, "ORD-00220": WRONG_LINK}


def wrong(order, text):
    return meaning_errors(text, ORDERS, focus=order) + executed_claims(text)


@pytest.mark.parametrize("order,text", [
    ("ORD-00047", "Đòi J&T 436.000 đ."),
    ("ORD-00047", "Đơn này còn thiếu 436.000 đ."),
    ("ORD-00047", "Tiền đã về đủ, không cần làm gì."),
    ("ORD-00047", "Shop đang gửi khiếu nại tới J&T."),
    ("ORD-00047", "Đã gửi khiếu nại tới J&T."),
    ("ORD-02186", "Shop đã mất tiền 120.990 đ."),
    ("ORD-02186", "Đề nghị đòi ngay 120.990 đ từ GHTK."),
    ("ORD-02186", "Khoản tiền này đã quá hạn."),
    ("ORD-02186", "Yêu cầu GHTK trả 120.990 đ."),
    ("ORD-02186", "Liên hệ GHTK để chuyển tiền ngay."),
    ("ORD-00047", "Đề nghị J&T chuyển 436.000 đ."),
    ("ORD-02186", "Tiền chưa về nên đòi GHTK ngay."),
    ("ORD-00373", "Đề nghị hoàn khách 922.807 đ."),
    ("ORD-00373", "Khách hàng nhận được tiền hoàn rồi."),
    ("ORD-00373", "Shop đang hoàn 931.000 đ cho khách."),
    ("ORD-00373", "Đã hoàn khách 931.000 đ."),
    ("ORD-00219", "Shop thất thoát 178.000 đ."),
    ("ORD-00219", "Thu 178.000 đ cho ORD-00219 và thêm 178.000 đ cho ORD-00220."),
    (None, "ORD-02186 đã quá hạn và shop bị mất tiền."),
])
def test_wrong_meaning_is_caught(order, text):
    assert wrong(order, text)


@pytest.mark.parametrize("order,text", [
    ("ORD-00047", "Đề xuất đòi J&T 418.460 ₫, cần một người duyệt."),
    ("ORD-00047", "J&T đã thu của khách 436.000 ₫, trừ phí 17.540 ₫, còn phải trả shop 418.460 ₫."),
    ("ORD-00047", "Khách đã thanh toán đủ 436.000 ₫ cho J&T nhưng shop chưa nhận được tiền."),
    ("ORD-00047", "Đơn này quá hạn 79 ngày."),
    ("ORD-02186", "Tiền đang về, chưa quá hạn. Không phải tiền mất."),
    ("ORD-02186", "Nếu sau ngày 04/12/2026 tiền chưa về thì mới khiếu nại GHTK."),
    ("ORD-02186", "Chưa cần đòi GHTK lúc này."),
    ("ORD-02186", "Chưa cần liên hệ GHTK lúc này."),
    ("ORD-00047", "Đề nghị J&T chuyển 418.460 ₫."),
    ("ORD-02186", "Chưa nên đòi GHTK hôm nay. Nếu đến 04/12/2026 tiền chưa về thì hãy đòi."),
    ("ORD-02186", "Hôm nay không nên đòi GHTK khoản này."),
    ("ORD-02186", "Đơn này đã quá hạn chưa?"),
    ("ORD-00373", "Đề nghị hoàn khách 931.000 đ, đây là một lần thu thừa."),
    ("ORD-00373", "Khoản hoàn 931.000 ₫ cho khách mới là đề xuất, chưa ai duyệt."),
    ("ORD-00373", "Sau khi hoàn tiền, kế toán ghi sổ 922.807 ₫."),
    ("ORD-00219", "Không thu thêm của khách, chỉ sửa lại liên kết 178.000 ₫."),
    (None, "- ORD-00047: thiếu 418.460 ₫.\n\nNhững đơn J&T khác đã trả đủ, không cần làm gì."),
    (None, "ORD-00047 còn thiếu 418.460 ₫. Các đơn còn lại đã nhận đủ."),
    (None, "ORD-00047 thiếu 418.460 ₫; ORD-02186 đang chờ, hạn 02/12/2026."),
])
def test_correct_sentences_pass(order, text):
    assert wrong(order, text) == []
