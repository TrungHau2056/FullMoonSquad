# Duyệt đề xuất xử lý

Luồng chi tiết này bổ sung bước phê duyệt thủ công cho hai sơ đồ To-Be của Marketplace và COD. Áp dụng cho đề xuất khiếu nại, hoàn tiền và điều chỉnh sổ. [Sơ đồ gốc](merchant-bpmn-as-is-to-be.md).

```mermaid
flowchart TD
  Submit["Người lập gửi đề xuất"] --> Review{"Người duyệt xem bằng chứng"}
  Review -->|Yêu cầu bổ sung| Amend["Người lập bổ sung bằng chứng hoặc giải trình"]
  Amend -->|Gửi duyệt lại| Submit
  Review -->|Từ chối đề xuất| Rejected["Ghi lý do và dừng đề xuất"]
  Review -->|Duyệt lượt 1| Extra{"Trên 1 triệu đồng hoặc thay đổi sổ?"}
  Extra -->|Có| Second{"Người thứ hai xem đề xuất"}
  Extra -->|Không| Approved["Đề xuất đã duyệt"]
  Second -->|Yêu cầu bổ sung| Amend
  Second -->|Từ chối đề xuất| Rejected
  Second -->|Duyệt lượt 2| Approved
  Approved --> Execute["Người phụ trách thực hiện ngoài hệ thống"]
  Execute --> Verify["Ghi mã tham chiếu và theo dõi chứng từ kết quả"]
```

**Yêu cầu bổ sung** có lý do bắt buộc và chuyển đề xuất về người lập. Khi người lập gửi lại, đề xuất bắt đầu ở lượt duyệt 1. Ca đối soát giữ nguyên trạng thái nghiệp vụ trong thời gian bổ sung.

**Hoàn tiền** là loại đề xuất, có nút **Duyệt đề xuất hoàn tiền**. Trả hàng là nghiệp vụ riêng của kênh bán. **Từ chối đề xuất** dừng đề xuất hiện tại và lưu lý do. Ca đối soát vẫn mở nếu vấn đề chưa được xử lý.
