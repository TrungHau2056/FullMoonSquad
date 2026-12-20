"""Cổng nhận dữ liệu từ đối tác (ngân hàng, cổng thanh toán, hãng giao, sàn).

- sepay.py, vnpay.py, ghn.py, shopee.py: phần NHẬN. Kiểm chữ ký và đổi định dạng của đối tác sang cột dữ liệu nguồn.
  Giữ nguyên khi có kết nối thật.
- simulator.py: phần ĐÓNG VAI đối tác, dựng dữ liệu đúng định dạng của họ từ bộ dữ liệu đang dùng. Bỏ khi có kết nối thật.

Trường nào lấy từ tài liệu nào, trường nào đối tác không có: docs/data/partner-apis.md.
"""
