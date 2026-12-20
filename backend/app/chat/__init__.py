"""Chatbot hỏi đáp về đơn hàng và tiền của một shop.

sources.py  dữ liệu chatbot được đọc, bật/tắt bằng biến môi trường CHAT_DATA
tools.py    hàm tra cứu tương ứng: backend tính, AI chỉ chọn hàm và viết lại thành câu
checks.py   kiểm câu trả lời trước khi hiện
service.py  một lượt hỏi đáp: hạn mức, gọi AI, kiểm, lưu
"""
