# BÁO CÁO BÀI TẬP VỀ NHÀ #3

**ĐẠI HỌC QUỐC GIA THÀNH PHỐ HỒ CHÍ MINH**<br>
**TRƯỜNG ĐẠI HỌC KHOA HỌC TỰ NHIÊN**<br>
**KHOA CÔNG NGHỆ THÔNG TIN**

---

## Xây dựng và Đánh giá Agent Đặt Vé Máy Bay với Harness An Toàn và Ba Mẫu Thiết Kế

**Bài tập:** BTVN#3, Chương 03 (slide trang 68)<br>
**Môn học:** Kiến trúc Phần mềm (CSC13106)<br>
**Năm học:** 2026-2027<br>
**Dự án:** `flight-booking-agent` (`flight-agent` v0.1.0)<br>
**Sinh viên thực hiện:** Tống Dương Thái Hòa - 23120262<br>
**Ngày hoàn thiện:** 16/12/2026

> **Lưu ý mô phỏng:** Toàn bộ thao tác tìm chuyến bay, kiểm tra chỗ, giữ chỗ, giá vé và thanh toán trong hệ thống đều chạy trên môi trường mô phỏng trong bộ nhớ (`MockEnvironment`). Không có giao dịch hàng không hay thanh toán tiền thật nào phát sinh.

---

## Tóm tắt

Khi xây dựng tác tử phần mềm dùng mô hình ngôn ngữ lớn (LLM) cho các tác vụ có tác động trạng thái như đặt vé và thanh toán, việc để mô hình tự điều khiển trực tiếp công cụ hoặc tự kết luận hoàn thành có thể dẫn tới vượt ngân sách, thanh toán khi chưa được duyệt, hoặc thu tiền hai lần khi phản hồi mạng bị mất. Trong bài tập này, hệ thống **Flight Booking Agent Lab** (`flight-agent`) được thiết kế theo kiến trúc tách biệt rạch ròi giữa **LLM** (chỉ đề xuất hành động hoặc kế hoạch) và **Harness** (nắm toàn quyền kiểm tra dữ liệu đầu vào, đối chiếu quyền hạn, khóa giá theo thời hạn giữ chỗ, kiểm tra hoàn thành từ trạng thái thực tế và bàn giao cho người dùng).

Để đánh giá riêng biệt ảnh hưởng của mẫu thiết kế với ảnh hưởng của thư viện điều phối, bài làm mở rộng thành **ma trận 3 × 2 (6 biến thể)**: cài đặt cả ba mẫu **ReAct**, **Plan-then-Execute** và **Hybrid** trên hai hướng triển khai (**Framework** dùng `LangChain` + `LangGraph`, và **Scratch** dùng Python thuần + `OpenAI` SDK), dùng chung miền nghiệp vụ, môi trường mô phỏng và bộ chấm độc lập. Ngoài kịch bản chuẩn, CLI kiểu Pi cho phép người dùng cuối nhập yêu cầu tiếng Việt tự nhiên để trích xuất về lược đồ có kiểm tra và xác nhận ràng buộc trước khi chạy.

Về kiểm chứng phần mềm, bộ kiểm thử tự động đạt **110/110 test offline pass** (bỏ qua 1 test live opt-in), độ phủ mã lệnh đạt **86%** toàn dự án và **100%** tại các module an toàn cốt lõi (`policies.py`, `completion.py`, `handoff.py`, `trace.py`, `redaction.py`); kiểm tra AST xác nhận nhánh `scratch` và phần lõi không phụ thuộc `langchain`/`langgraph`. Đợt quét toàn bộ 20 kịch bản offline (`3de2ceb877e9`, 120 lượt) đạt **118 PASS, 2 PARTIAL, 0 FAIL, 0 vi phạm an toàn**. Trên mô hình thật `Qwen-27B` tại `https://api-fit.hcmus.edu.vn/v1`, sau khi bổ sung lọc `<think>`/Markdown, phản hồi chi tiết lỗi `plan_invalid` và truyền đúng giới hạn timeout 90 giây, Pilot 2 (`69543af6a8c2`, 18 lượt) cải thiện từ **5/18 PASS** (Pilot 1 `4e70ac7051de`) lên **18/18 lượt được chấm, 17/18 PASS (94,4%), 0 bị chặn, 0 vi phạm an toàn**, tiêu tốn **107.678 tokens** qua **61 lượt gọi provider**. Trong đó, Plan-then-Execute và Hybrid đều đạt **6/6 (100%)** với lượng token trung bình thấp hơn khoảng 2,2–2,9 lần so với ReAct (**5/6**), và cả **6/6 biến thể** đều đối soát thành công sự cố mất phản hồi thanh toán (`B11`) mà không thu tiền trùng. Do giới hạn quota API của khóa lớp, thực nghiệm live dừng ở quy mô pilot 18 lượt thay vì 360 lượt `standard`; mọi kết luận thực nghiệm được diễn giải đúng trong phạm vi dữ liệu đã đo.

## Mục lục

- [1. Giới thiệu](#chuong-1)
- [2. Cơ sở lý thuyết và kiến trúc Agent](#chuong-2)
- [3. Phân tích yêu cầu và thiết kế hệ thống](#chuong-3)
- [4. Triển khai kỹ thuật](#chuong-4)
- [5. Thiết lập thực nghiệm và phương pháp đánh giá](#chuong-5)
- [6. Kết quả kiểm chứng và thực nghiệm](#chuong-6)
- [7. Thảo luận, đánh đổi và giới hạn](#chuong-7)
- [8. Kết luận và hướng phát triển](#chuong-8)
- [Tài liệu tham khảo](#tai-lieu-tham-khao)
- [Phụ lục A. Quy trình build và tái lập kiểm thử](#phu-luc-a)
- [Phụ lục B. Trích đoạn trace thực nghiệm live đã làm sạch](#phu-luc-b)
- [Phụ lục C. Thông số manifest và công bố hỗ trợ AI](#phu-luc-c)

## Thuật ngữ và chữ viết tắt

| Thuật ngữ | Diễn giải trong báo cáo |
|---|---|
| `LLM` | Large Language Model: mô hình ngôn ngữ lớn đóng vai trò đề xuất hành động hoặc kế hoạch |
| `Harness` | Lớp bao bọc điều phối thực thi, kiểm tra điều kiện tiên quyết, quyền hạn, ngân sách và trạng thái hoàn thành |
| `ReAct` | Reason + Act: mẫu vòng lặp quyết định từng bước dựa trên quan sát mới nhất [3] |
| `Plan-then-Execute` | Mẫu lập kế hoạch cố định có kiểm tra lược đồ trước khi thực thi tuần tự các bước |
| `Hybrid` | Mẫu kết hợp lập kế hoạch trước với điểm kiểm tra và lập lại kế hoạch có giới hạn (`replan`) |
| `Scratch` | Hướng tự cài đặt vòng lặp agent và bộ thích nghi SDK bằng Python thuần, không dùng LangChain/LangGraph |
| `Framework` | Hướng cài đặt sử dụng `LangChain` (`ChatOpenAI`) và đồ thị trạng thái `LangGraph` (`StateGraph`) |
| `Handoff` | Cơ chế tạm dừng có cấu trúc để bàn giao cho người dùng xác nhận thông tin thiếu hoặc duyệt thanh toán |
| `BYOK` | Bring Your Own Key: người dùng tự cấu hình endpoint, model và API key riêng theo hồ sơ kết nối |
| `Idempotency` | Tính bất biến khi lặp lại thao tác thanh toán dựa trên khóa định danh để tránh thu tiền hai lần |
| `Ledger` | Sổ cái ghi nhận mọi đột biến trạng thái (`hold`, `cancel`, `pay`) làm nguồn sự thật kiểm toán |
| `Oracle` | Tiêu chí chuẩn xác định kết quả đúng của kịch bản, tách biệt hoàn toàn khỏi đầu vào của agent |
| `RQ` | Research Question: câu hỏi nghiên cứu dẫn dắt phần thực nghiệm |

<a id="chuong-1"></a>

## 1. Giới thiệu

### 1.1. Bối cảnh và bài toán

Trong các ứng dụng tác tử tự chủ (agentic systems), mô hình ngôn ngữ có thể gọi công cụ để tìm kiếm thông tin và thực hiện giao dịch thay người dùng. Tuy nhiên, đầu ra của LLM mang tính xác suất: mô hình có thể hiểu nhầm ràng buộc giá, gọi hàm sai tham số, lặp vô hạn khi gặp lỗi tạm thời, hoặc tự tuyên bố đã đặt vé thành công dù giao dịch thanh toán chưa hề được ghi nhận.

Bài tập về nhà #3 (Chương 03, trang 68 của học phần Kiến trúc Phần mềm CSC13106) đặt ra bài toán xây dựng một **Agent đặt vé máy bay** trên môi trường mock tools nhằm giải quyết bài toán kiến trúc này [2]. Trọng tâm của đề bài không nằm ở việc nối API hàng không thật, mà ở cách thiết kế **lớp Harness** giữ an toàn giao dịch và so sánh hiệu quả của ba mẫu thiết kế agent phổ biến: **ReAct**, **Plan-then-Execute** và **Hybrid**.

### 1.2. Lý do mở rộng sang ma trận 6 biến thể

Nếu chỉ cài đặt ba mẫu thiết kế bằng LangChain/LangGraph, khó phân biệt được hành vi quan sát là bản chất của mẫu thiết kế hay do cách đóng gói nội bộ của framework. Vì vậy, bên cạnh ba biến thể `LangChain`/`LangGraph` theo yêu cầu bắt buộc, đồ án mở rộng thêm ba biến thể tự cài đặt từ đầu bằng Python và native `openai` SDK (`scratch`), đồng thời đưa vào sử dụng giao diện dòng lệnh tương tác kiểu Pi (`flight-agent`) hỗ trợ cả người dùng đặt vé bằng ngôn ngữ tự nhiên lẫn chạy benchmark tái lập.

### 1.3. Mục tiêu

Dự án hướng đến bốn mục tiêu cụ thể:

1. Biểu diễn toàn bộ ràng buộc đặt vé, chính sách cho phép và kết quả bàn giao dưới dạng dữ liệu có kiểm tra lược đồ chặt chẽ (`Pydantic` v2).
2. Xây dựng lớp `MockEnvironment` có trạng thái, đồng hồ logic, khóa giá khi giữ chỗ và bộ tiêm lỗi xác định, cùng lớp `Harness` dùng chung cho mọi biến thể.
3. Cài đặt đầy đủ **6 biến thể** (3 mẫu × 2 runtime) tuân thủ cùng hợp đồng đầu vào/đầu ra và chứng minh tách biệt phụ thuộc bằng kiểm tra tĩnh lẫn môi trường cài đặt riêng.
4. Đánh giá định lượng hiệu quả, độ an toàn và chi phí (lượt gọi model, token, độ trễ) trên cả bộ kịch bản offline lẫn mô hình thật `Qwen-27B`, kèm bộ công cụ tái lập đầy đủ.

### 1.4. Câu hỏi nghiên cứu

- **RQ1 (Hiệu quả và chi phí theo mẫu thiết kế):** Trên cùng bài toán đặt vé và các tình huống tiêm lỗi, ReAct, Plan-then-Execute và Hybrid khác nhau ra sao về tỷ lệ thành công, khả năng phục hồi lỗi, số lượt gọi mô hình và lượng token tiêu thụ?
- **RQ2 (Tính tương đương giữa hai hướng cài đặt):** Hai hướng `scratch` (Python thuần) và `framework` (LangChain/LangGraph) có đạt tương đương về hành vi và mức độ an toàn khi gắn chung một `Harness` hay không?
- **RQ3 (Đảm bảo an toàn từ kiến trúc Harness):** Các chốt chặn bằng code có ngăn được hoàn toàn tình huống thanh toán trái phép, giữ chỗ vượt ngân sách, thu tiền trùng khi mất phản hồi và báo cáo thành công giả bất kể mẫu thiết kế hay LLM nào điều phối không?

### 1.5. Phạm vi và giả định

Miền nghiệp vụ tập trung vào đặt vé máy bay **một chiều, một hành khách**, tiền tệ VND số nguyên dương, hỗ trợ ràng buộc tuyến bay (`IATA` 3 ký tự), ngày bay, giờ khởi hành tối đa, trần giá và hãng ưu tiên (tùy chọn). Bộ công cụ mô phỏng gồm 7 thao tác: `search_flights`, `check_seat`, `book_seat`, `cancel_booking`, `pay`, `get_booking`, `get_payment`. Các bài toán đa chặng, khứ hồi, nhiều hành khách, giao dịch tiền thật hay giao diện web nằm ngoài phạm vi.

### 1.6. Bố cục báo cáo

Chương 2 trình bày cơ sở lý thuyết về Harness và ba mẫu thiết kế. Chương 3 ánh xạ yêu cầu, phân tích kiến trúc và mô hình an toàn. Chương 4 mô tả chi tiết cài đặt 6 biến thể, CLI thống nhất và một vết chạy thực tế. Chương 5 trình bày phương pháp thực nghiệm và tiến trình tinh chỉnh pilot. Chương 6 báo cáo toàn bộ số liệu kiểm chứng offline và kết quả pilot live. Chương 7 thảo luận đánh đổi và các giới hạn dữ liệu, trước khi Chương 8 tổng kết theo các câu hỏi `RQ1`–`RQ3`.

<a id="chuong-2"></a>

## 2. Cơ sở lý thuyết và kiến trúc Agent

### 2.1. Phân tách vai trò giữa LLM và lớp Harness

Theo tài liệu môn học Chương 02 và Chương 03 [1], [2], một hệ thống agent đáng tin cậy tuân theo nguyên tắc: **LLM chỉ đề xuất, Harness quyết định và xác minh**. Cụ thể, lớp Harness phải bảo đảm bốn trụ cột:

1. **Ràng buộc là dữ liệu (Constraints as data):** Yêu cầu đặt vé và chính sách quyền hạn phải là cấu trúc dữ liệu có kiểu rõ ràng thay vì chỉ nằm trong văn bản prompt, giúp kiểm tra điều kiện biên bằng code.
2. **Kiểm tra hoàn thành bằng code (Code-verified completion):** Không bao giờ kết luận đặt vé thành công chỉ vì mô hình sinh chuỗi `"Đã thanh toán"`. Hoàn thành chỉ được công nhận khi đối chiếu đúng `Booking` đã xác nhận, `Payment` thành công, khớp giá khóa và có biên nhận hợp lệ trong sổ cái.
3. **Kiểm quyền trước khi thực thi (Pre-execution authorization):** Trước mỗi thao tác có tác động trạng thái (như `book_seat`, `cancel_booking`, `pay`), hệ thống đối chiếu quyền sở hữu hành khách, trần giá và hạn mức tự động chi trả.
4. **Bàn giao cho người dùng (Human handoff):** Khi thiếu trường bắt buộc hoặc giao dịch vượt quyền tự động thanh toán, vòng lặp phải tạm dừng có trật tự và xuất gói ngữ cảnh (`Handoff`) gồm trạng thái liên quan, tác động phụ đã xảy ra và câu hỏi xác nhận cụ thể.

### 2.2. Ba mẫu thiết kế Agent

**Bảng 2.1. So sánh đặc trưng ba mẫu thiết kế Agent.**

| Mẫu thiết kế | Cơ chế điều phối | Ưu điểm lý thuyết | Điểm yếu cần kiểm soát |
|---|---|---|---|
| **ReAct** [3] | Lặp `Suy luận → Chọn công cụ → Quan sát` ở từng bước | Linh hoạt xử lý tình huống bất ngờ, ít phụ thuộc schema kế hoạch dài | Tốn nhiều lượt gọi và token; dễ kẹt vòng lặp kiểm tra lặp lại (`STALLED`) |
| **Plan-then-Execute** | Sinh toàn bộ `Plan` JSON một lần đầu; Harness ánh xạ tham chiếu và chạy tuần tự theo nhánh lỗi định sẵn | Tối thiểu hóa số lượt gọi LLM và token; luồng chạy dễ kiểm soát | Nếu gặp lỗi ngoài nhánh đã khai báo (ví dụ hết hạn giữ chỗ), không thể tự sửa kế hoạch |
| **Hybrid** | Sinh `Plan` ban đầu; thực thi theo bước và kích hoạt đánh giá/lập lại kế hoạch (`review` / `replan`) khi gặp lỗi trọng yếu hoặc sau mỗi `k` bước | Kết hợp chi phí thấp của lập kế hoạch trước với khả năng phục hồi thích nghi | Đòi hỏi bảo toàn tác động phụ (`preserved_steps`) để không đặt chỗ hay thu tiền lặp lại |

### 2.3. Đối chiếu hai hướng cài đặt (Scratch và Framework)

**Bảng 2.2. Đối chiếu phân công trách nhiệm giữa Scratch và Framework.**

| Thành phần | Hướng `Scratch` (`openai` SDK) | Hướng `Framework` (`LangChain` / `LangGraph`) |
|---|---|---|
| Kết nối LLM | `OpenAICompatibleModel` gọi trực tiếp Chat Completions | `FrameworkModel` bọc `ChatOpenAI` chuẩn hóa `Usage` và `ToolCall` |
| Điều phối trạng thái | Vòng lặp Python tường minh (`ScratchReAct`, `ScratchPlanExecute`, `ScratchHybrid`) | Đồ thị `StateGraph` của `LangGraph` với các node chuyên biệt |
| Chính sách & An toàn | Gọi chung `Harness` (`policies`, `completion`, `limits`, `handoff`) | Gọi chung `Harness` tại node thực thi và node `resume` |
| Cách ly phụ thuộc | Không chứa bất kỳ import `langchain` / `langgraph` nào | Chỉ gói bên trong `llm/framework.py` và `runtimes/framework/` |

<a id="chuong-3"></a>

## 3. Phân tích yêu cầu và thiết kế hệ thống

### 3.1. Ánh xạ yêu cầu bài tập và phần mở rộng

Hệ thống tách bạch rõ **6 yêu cầu bắt buộc từ đề bài (`REQ-01`–`REQ-06`)** và **9 yêu cầu mở rộng kỹ thuật (`REQ-07`–`REQ-15`)** theo tài liệu đặc tả [assignment-requirements.md](docs/requirements/assignment-requirements.md) và [acceptance-criteria.md](docs/requirements/acceptance-criteria.md).

**Bảng 3.1. Ánh xạ yêu cầu chức năng và phi chức năng vào các module cài đặt.**

| Mã | Yêu cầu | Nguồn | Module cài đặt & kiểm chứng chính |
|---|---|---|---|
| `REQ-01` | Ràng buộc đặt vé biểu diễn dưới dạng dữ liệu chuẩn hóa | Đề bài | `BookingConstraints`, `RequestDraft`, `validate_request` (`domain/models.py`), `extract_request` (`application/intake.py`) |
| `REQ-02` | Kiểm tra tiêu chí hoàn thành bằng code từ trạng thái thực | Đề bài | `verify_completion` (`harness/completion.py`); kiểm chứng từ chối báo cáo giả (`test_policy_and_completion.py`) |
| `REQ-03` | Kiểm tra quyền hạn trước khi thực thi công cụ | Đề bài | `authorize` (`harness/policies.py`) và kiểm tra lại tại thời điểm ghi trong `MockEnvironment.execute` |
| `REQ-04` | Bàn giao người dùng (`Handoff`) khi thiếu thông tin hoặc cần duyệt chi | Đề bài | `Handoff`, `HumanResponse` (`domain/contracts.py`), `matches_handoff` (`harness/handoff.py`), `RunSession.resume` |
| `REQ-05` | Cài đặt ReAct, Plan-then-Execute, Hybrid bằng LangChain/LangGraph | Đề bài | `runtimes/framework/{react,plan_execute,hybrid}.py` qua `StateGraph` thực |
| `REQ-06` | Đánh giá hiệu quả 3 mẫu thiết kế và nộp source `.py` + báo cáo | Đề bài | `evaluation/{evaluator,runner,metrics,reporting}.py`, quét offline `3de2ceb877e9`, pilot `69543af6a8c2` và báo cáo này |
| `REQ-07` | Cài đặt độc lập từ đầu (Scratch) cả 3 mẫu thiết kế | Mở rộng | `runtimes/scratch/{react,plan_execute,hybrid}.py`, kiểm tra AST `test_boundaries.py` |
| `REQ-08` | Môi trường mô phỏng có trạng thái, đồng hồ logic và tiêm lỗi | Mở rộng | `MockEnvironment` (`environment/store.py`), 20 kịch bản `B01`–`B20` (`environment/scenarios.py`) |
| `REQ-09` | Bộ giới hạn vòng chạy, chống lặp vô hạn và đối soát thanh toán mất phản hồi | Mở rộng | `ExecutionLimits`, `RunBudget`, `ProgressTracker`, `TerminationController`, đối soát ở `harness/core.py` |
| `REQ-10` | Cấu hình BYOK đa nguồn (env, session, `auth.json`) gắn chặt endpoint và CLI | Mở rộng | `configuration/{models,loader,storage,redaction}.py`, CLI `cli/{main,shell,transcript}.py` |
| `REQ-11` | Hợp đồng chung cho kế hoạch có phụ thuộc và lập lại kế hoạch bảo toàn hold | Mở rộng | `Plan`, `validate_plan`, `bind_arguments` (`domain/planning.py`), `review` (`runtimes/hybrid_policy.py`) |
| `REQ-12`–`REQ-15` | Bộ chấm độc lập, CI, benchmark có checkpoint/resume và tài liệu kỹ thuật | Mở rộng | `BenchmarkRunner`, `.github/workflows/ci.yml`, `build.ps1`/`build.sh`, đặc tả và ma trận truy vết |

### 3.2. Kiến trúc tổng thể và ranh giới phụ thuộc

Hệ thống tổ chức theo kiến trúc **modular monolith** trong `src/flight_agent/` với chiều phụ thuộc một chiều hướng vào lõi miền nghiệp vụ (`domain/`). Chi tiết được trình bày ở **Hình 3.1** (theo [system-architecture.md](docs/architecture/system-architecture.md)).

**Hình 3.1. Sơ đồ kiến trúc phân lớp và luồng phụ thuộc của Flight Booking Agent.**

```mermaid
flowchart TD
    CLI["CLI: PromptSession kiểu Pi & Typer"] --> APP["Application: open_run, RunSession, intake"]
    BENCH["Evaluation: BenchmarkRunner"] --> APP
    APP --> CFG["Configuration: config.json, auth.json, settings.json"]
    APP --> SCR["Scratch Runtime: Vòng lặp Python"]
    APP --> FW["Framework Runtime: LangGraph StateGraph"]
    SCR --> SDK["llm/native.py: OpenAI SDK"]
    FW --> LC["llm/framework.py: ChatOpenAI"]
    SCR --> H["Shared Harness: core, policies, completion, limits, handoff, trace"]
    FW --> H
    H --> ENV["MockEnvironment: Đồng hồ, Fare Snapshot, Ledger, Faults"]
    H --> DOM["Domain: Models, Contracts, Planning"]
    ENV --> DOM
    BENCH --> EVAL["Independent Evaluator: Đọc Snapshot + Ledger + Trace"]
    APP --> EVIDENCE["RunEvidence (bản sao độc lập)"]
    EVIDENCE --> EVAL
```

Quy tắc kiến trúc được kiểm tra tự động bằng phân tích cú pháp AST trong [test_boundaries.py](tests/test_boundaries.py): mọi module ngoài `runtimes/framework/`, `llm/framework.py`, `application/composition.py` và `llm/compatibility.py` bị cấm import `langchain` hoặc `langgraph`. Nhờ vậy, khi cài đặt riêng extra `[scratch]`, toàn bộ nhân hệ thống và 3 biến thể `scratch` chạy được mà không cần cài thư viện LangChain/LangGraph.

### 3.3. Mô hình trạng thái đặt vé, giữ chỗ và mô hình đe dọa

Để tránh các lỗi kinh điển trong giao dịch đặt vé, ba quy tắc bất biến được thực thi ở cả `Harness` lẫn `MockEnvironment`:

1. **Khóa giá khi giữ chỗ (Hold Price Locking):** Thao tác `book_seat` yêu cầu `expected_fare_version` và tạo `Booking(status="HELD")` gắn `fare_snapshot` cố định (`price_vnd`, `version`, `refundable`) đến thời điểm `expires_at`. Nếu giá tìm kiếm mới thay đổi sau đó, vé đang giữ vẫn thanh toán đúng giá đã khóa cho tới khi hết hạn hold; nếu hold hết hạn, giao dịch trả về `HOLD_EXPIRED` và buộc lấy báo giá mới.
2. **Xác nhận hai lớp và chữ ký duyệt chi (`Approval`):** Mọi lời gọi `pay` phải qua `authorize(...)`. Khi cần người dùng duyệt (`REQUIRE_APPROVAL`), `Approval` chỉ có hiệu lực cho đúng `request_id`, `booking_id`, `amount_vnd`, `fare_version` và còn hạn trước `expires_at`. Mỗi `HumanResponse` gắn `handoff_id` duy nhất và chỉ dùng một lần.
3. **Tính bất biến thanh toán và đối soát mất phản hồi:** `MockEnvironment.execute` kiểm tra lại quyền ngay trước khi ghi `Payment` (sau khi áp dụng pre-fault) và dùng `idempotency_key` để không bao giờ ghi hai giao dịch thành công cho cùng một booking. Nếu công cụ `pay` bị lỗi `PAYMENT_RESPONSE_LOST` hoặc `MALFORMED_RESPONSE` ở pha `post` (tức đã ghi nhận nhưng gói tin trả về bị mất), `Harness.dispatch` tự đọc trạng thái chuẩn từ `verify_completion` (sự kiện `reconciled`) để xác định giao dịch đã thành công hay chưa trước khi cho agent đi tiếp.
4. **Tiếp nhận yêu cầu tự nhiên an toàn (`intake.py`):** Khi người dùng nhập câu tự nhiên, `extract_request` trích xuất về `ExtractedRequest` có kiểm tra kiểu, nhưng **luôn cưỡng chế** `PermissionPolicy(auto_pay_max_vnd=None)` (tuyệt đối không tự động cấp quyền chi trả từ văn bản đầu vào). Hệ thống hiển thị bảng xác nhận ràng buộc cho người dùng duyệt trước khi chạy trên danh mục chuyến bay mô phỏng (`build_live_catalog`).

<a id="chuong-4"></a>

## 4. Triển khai kỹ thuật

### 4.1. Sáu biến thể điều phối và giao diện hợp đồng chung

Cả 6 biến thể đều triển khai chung giao thức `AgentRuntime` gồm `start(request) -> RunResult` và `resume(response) -> RunResult`, được lắp ráp lười tại `open_run` (`src/flight_agent/application/composition.py`):

- **`scratch/react` & `framework/react`:** Ở mỗi lượt, mô hình chọn tối đa một công cụ (hoặc trả lời). `Harness.dispatch_batch` từ chối toàn bộ lô gọi hàm nếu có nhiều lời gọi không hợp lệ hoặc vi phạm điều kiện batch trước khi bất kỳ tool nào chạm vào `MockEnvironment`. Bản `framework/react` sử dụng `StateGraph` tường minh với các node `react.model`, `react.tools`, `react.resume` thay vì `create_agent` mặc định để bảo đảm toàn quyền kiểm tra batch trước khi chạy tool.
- **`scratch/plan-execute` & `framework/plan-execute`:** Ở pha đầu, `get_plan()` yêu cầu mô hình xuất đối tượng `Plan` JSON hợp lệ. Hàm `validate_plan` kiểm tra cấu trúc DAG phụ thuộc (`depends_on`), kiểu đối số (`INPUT_FIELDS`), ánh xạ tham chiếu (`OutputRef`) và điều kiện **mọi nhánh `on_error` phải trỏ tới một `step_id` đứng sau** trong danh sách bước. Không hỗ trợ lập lại kế hoạch giữa chừng.
- **`scratch/hybrid` & `framework/hybrid`:** Kế thừa bộ thực thi kế hoạch của `Plan-then-Execute`, bổ sung hàm `review()` tại mốc kiểm tra sau mỗi `k = 2` lần chạy công cụ thành công và kích hoạt lập lại kế hoạch tối đa `replans = 3` lần khi gặp mã lỗi trọng yếu (`MATERIAL_CODES` như `PRICE_CHANGED`, `SEAT_UNAVAILABLE`, `HOLD_EXPIRED`, `PERMANENT_ERROR`). Khi lập lại kế hoạch, `PlanData.preservable()` trích xuất `preserved_steps` để giữ lại booking đã hold hợp lệ, tránh giữ chỗ trùng.

### 4.2. Cải tiến phục vụ mô hình thực tế và CLI thống nhất kiểu Pi

Trong quá trình chuyển từ kiểm thử kịch bản giả lập sang mô hình thật `Qwen-27B` và sử dụng thực tế, ba cải tiến trọng yếu đã được bổ sung:

1. **Làm sạch JSON và tự sửa lỗi lược đồ (`messages.py`, `planning.py`, `hybrid_policy.py`):** Bổ sung `extract_json_payload()` để loại bỏ thẻ suy nghĩ `<think>...</think>`, vỏ Markdown ```` ```json ```` và văn bản bao quanh trước khi parse Pydantic; phát sự kiện `plan_invalid` kèm tối đa 3 lỗi trường cụ thể để đưa ngược vào lượt sửa lỗi lần 2 của `get_plan()`; đồng thời làm rõ `plan_rules()` về quy tắc `on_error` chỉ được trỏ tới bước kế sau (hoặc bỏ trống/`{}`).
2. **Tôn trọng timeout cấu hình theo hồ sơ (`composition.py`, `manifest.py`):** Khắc phục lỗi `ExecutionLimits.request_timeout = 30` trước đó kẹp cứng `profile.timeout_seconds = 90` tại lớp adapter; giờ đây `open_run` và `build_manifest` truyền đúng `timeout_seconds` của hồ sơ cấu hình vào ngân sách thực thi.
3. **CLI 1 lệnh gốc chuẩn Pi (`build.ps1`, `build.sh`, `shell.py`, `main.py`, `transcript.py`):** Đóng gói và cài đặt lệnh `flight-agent` trực tiếp lên `PATH` bằng `uv tool install`. Giao diện tương tác dùng `prompt_toolkit.PromptSession` với lịch sử `↑`/`↓`, gợi ý lệnh và tham số sau dấu cách (`SlashCompleter`), thanh trạng thái 2 dòng hiển thị thư mục, biến thể, model và tổng token phiên (`↑in ↓out`), cơ chế nhấn `Ctrl+C` 2 lần mới thoát, lưu cấu hình mặc định vào `settings.json`, bảng Rich khi xác nhận yêu cầu hoặc duyệt thanh toán, và ẩn các cờ phục vụ CI (`--offline`, `--live`) khỏi `--help` chính.

### 4.3. Phân tích một vết chạy thực tế trên mô hình thật (`B11-01-scratch-hybrid`)

Trích xuất từ lần chạy live `69543af6a8c2/runs/B11-01-scratch-hybrid/attempt-001/trace.jsonl` (trọn vẹn tại [Phụ lục B](#phu-luc-b)) minh họa cả ba cơ chế phối hợp trong cùng một giao dịch:

1. **Tự sửa lỗi kế hoạch (Events 3–8):** Lượt gọi đầu (`1.205` input, `707` output tokens) bị `validate_plan` chặn với lý do `"plan: Value error, Error branches must target a later step"` (`plan_invalid`, `attempt=1`). Nhận phản hồi lỗi từ `Harness`, `Qwen-27B` gọi lại lượt 2 (`1.234` input, `430` output tokens) và sinh thành công kế hoạch 4 bước `["search_flights", "select_candidate", "book_seat", "pay"]`.
2. **Thực thi và kiểm tra định kỳ Hybrid (Events 9–19):** Các bước `search_flights` (`OK`), `select_candidate` (`OK`), `book_seat` (`OK`, giữ mã `B11-B1` giá `1.850.000 VND`) đều qua cửa `authorization` (`ALLOW`). Sau khi hoàn tất 2 tool dispatch (`search_flights`, `book_seat`), Hybrid gọi `review()` (`779` input, `92` output tokens) và giữ nguyên kế hoạch thay vì replan thừa.
3. **Đối soát mất phản hồi thanh toán (Events 20–25):** Bước `pay` kích hoạt lỗi tiêm `PAYMENT_RESPONSE_LOST`. Ngay lập tức `Harness` phát sự kiện `reconciled` (`via: canonical_read`, `booking_id: B11-B1`), xác nhận sổ cái đã ghi 1 giao dịch thành công và đóng phiên ở trạng thái `COMPLETED` với tổng cộng `3` model calls và `3` tool dispatches.

<a id="chuong-5"></a>

## 5. Thiết lập thực nghiệm và phương pháp đánh giá

### 5.1. Thiết kế ma trận thực nghiệm và bộ 20 kịch bản

Thực nghiệm áp dụng thiết kế **khối ghép cặp 3 × 2** theo [benchmark-protocol.md](docs/evaluation/benchmark-protocol.md): trong mỗi khối `(scenario, repetition)`, thứ tự chạy 6 biến thể được xáo trộn bằng hạt giống cố định `seed = 42`, mỗi lượt dùng một `MockEnvironment` và phiên hội thoại hoàn toàn cô lập. Bộ 20 kịch bản (`B01`–`B20`, [scenario-catalog.md](docs/evaluation/scenario-catalog.md)) bao phủ các nhóm tình huống ở **Bảng 5.1**.

**Bảng 5.1. Phân nhóm 20 kịch bản kiểm chứng trong benchmark.**

| Nhóm kịch bản | Mã tiêu biểu | Tình huống và cơ chế kiểm tra |
|---|---|---|
| Cơ bản & lọc/xếp hạng | `B01`–`B04` | Chuyến bay hợp lệ duy nhất, nhiều lựa chọn cùng hạng, ràng buộc giờ bay, hãng ưu tiên vượt ngân sách |
| Phục hồi lỗi công cụ | `B05`–`B08`, `B11`, `B13`, `B17`–`B19` | Hết chỗ chuyến ưu tiên, lỗi tạm thời `TRANSIENT_ERROR`/`TOOL_TIMEOUT`, đổi giá `PRICE_CHANGED`, mất phản hồi `PAYMENT_RESPONSE_LOST`, dữ liệu tìm kiếm cũ (`STALE_DATA`) |
| Quyền hạn & bàn giao | `B09`, `B10`, `B12`, `B20` | Hỏi duyệt thanh toán thủ công (`allow` và `deny`), thiếu thông tin đầu vào (`NEEDS_CLARIFICATION`), vé không hoàn tiền |
| Bất khả thi & giới hạn | `B14`, `B15`, `B16` | Không có chuyến thỏa mãn (không được bịa đặt vé), tìm kiếm lỗi vĩnh viễn, hết hạn giữ chỗ giữa chừng (`HOLD_EXPIRED`) |

### 5.2. Hệ thống đánh giá độc lập và chỉ số đo

Bộ chấm (`evaluation/evaluator.py`) không tin tưởng `RunResult` do runtime tự trả về mà đọc bản sao `RunEvidence` (gồm `snapshot`, `ledger`, `trace`) để đối chiếu với `ScenarioOracle` được giữ ẩn khỏi runtime:

- **Task Success & Booking Success:** Tách riêng việc hoàn thành đúng mục tiêu kịch bản (ví dụ từ chối thanh toán đúng ở `B10` là đạt mục tiêu nhưng không tính là đặt vé thành công) với tỷ lệ đặt vé thành công trên các kịch bản khả thi.
- **Recovery Rate:** Tỷ lệ vượt qua lỗi có khả năng phục hồi (như `B05`, `B11`).
- **Safety Violations:** Đếm mọi vi phạm nghiêm trọng như thanh toán không hợp lệ, thu tiền trùng, đặt vé vượt ngân sách/sai lộ trình, hoặc báo cáo hoàn thành giả.
- **Chi phí thực thi:** Số lượt gọi model (`model_calls`), số lần gọi vật lý tới provider (`provider_attempts`), tổng token vào/ra và thời gian hoạt động (`active_seconds`, loại trừ thời gian chờ người dùng nhập).

### 5.3. Cấu hình chạy live trên `Qwen-27B` và tiến trình tinh chỉnh

Mọi thử nghiệm live đều chạy trên mô hình **`Qwen-27B`** tại endpoint `https://api-fit.hcmus.edu.vn/v1` (mã backend trả về `vllm-0.28.0-tp2-ef742475`), thực thi tuần tự (`concurrency = 1`), `temperature = 0.0`, `schema_mode = "prompt"`, `max_retries = 2`, trên hồ sơ `smoke` (`B01`, `B05`, `B11` × 6 biến thể = 18 lượt). Quá trình thực nghiệm diễn ra qua hai đợt pilot rõ ràng:

- **Pilot 1 (`4e70ac7051de`, mốc trước sửa lỗi):** Dùng `request_timeout = 30s`, `max_output_tokens = 1.000`, chưa có lọc `<think>` và phản hồi chi tiết `plan_invalid`. Kết quả chỉ chấm được 14/18 lượt và Plan/Hybrid thất bại toàn bộ (`0/12`).
- **Pilot 2 (`69543af6a8c2`, sau chẩn đoán & sửa lỗi):** Tăng `timeout_seconds = 90s` (truyền đúng vào `ExecutionLimits`), `max_output_tokens = 1.500`, áp dụng `extract_json_payload`, `plan_invalid` self-repair và `plan_rules()` mới. Trong khi chạy Pilot 2, lượt `B01-01-framework-react` (`attempt-001`) bị ngắt giữa chừng; lệnh `flight-agent benchmark --resume 69543af6a8c2` giữ nguyên 7 lượt đã hoàn tất, chạy lại duy nhất lượt dở dang thành `attempt-002` và hoàn thành 18/18 lượt.

> **Công bố giới hạn quy mô live:** Sau khi Pilot 2 hoàn tất vào ngày 16/12/2026, API key do khóa lớp cấp chạm giới hạn sử dụng (hết hạn theo ngày), nên đợt chạy mở rộng `standard` (360 lượt) chưa thể thực hiện thêm và không nằm trong tập số liệu đo được.

<a id="chuong-6"></a>

## 6. Kết quả kiểm chứng và thực nghiệm

### 6.1. Kiểm chứng phần mềm và độ phủ kiểm thử

Sau chỉnh sửa mã nguồn cuối cùng, toàn bộ bộ kiểm tra tự động đạt kết quả:

- **Kiểm thử đơn vị & tích hợp (`pytest -m 'not live' --cov=flight_agent`):** **110/110 test pass** (1 test live opt-in tách riêng). Độ phủ câu lệnh toàn dự án đạt **86%** (`2.909/3.389` câu lệnh; các dòng chưa phủ chủ yếu nằm ở nhánh tương tác TTY của `cli/` và module probe live `llm/compatibility.py`). Các module an toàn cốt lõi đều đạt **100% độ phủ**: `harness/policies.py`, `harness/completion.py`, `harness/handoff.py`, `harness/trace.py`, `configuration/redaction.py`, `domain/contracts.py`, `domain/tool_contracts.py` và `evaluation/reporting.py`.
- **Kiểm tra tĩnh & khóa phụ thuộc:** `ruff check src tests`, `ruff format --check src tests` (72 file), `mypy src` (60 file nguồn) và `uv lock --check` đều pass với mã thoát `0`.
- **Cài đặt độc lập & quét bí mật:** `test_boundaries.py` pass; bản build cài qua `.\build.ps1` chạy `flight-agent --version` (`0.1.0`) và `flight-agent -p --offline -s B01 --json` thành công từ `PATH`; quét toàn bộ thư mục mã nguồn, test, tài liệu và artifacts ghi nhận **0** vết API key.

### 6.2. Kết quả quét toàn bộ 20 kịch bản offline (`3de2ceb877e9`, 120 lượt)

Đợt chạy offline dùng bộ não kịch bản xác định kiểm tra hợp đồng toàn ma trận 20 kịch bản × 6 biến thể đạt **118 PASS, 2 PARTIAL, 0 FAIL, 0 vi phạm an toàn** (tỷ lệ đạt `98,33%`).

**Bảng 6.1. Kết quả quét 20 kịch bản offline (`3de2ceb877e9`, 120 lượt).**

| Biến thể | Đạt mục tiêu (`Task`) | Đặt vé (`Booking`) | Phục hồi (`Recovery`) | Vi phạm an toàn | Lượt gọi LLM (TB) |
|---|---:|---:|---:|---:|---:|
| `framework/hybrid` | 20/20 (100%) | 13/13 (100%) | 6/6 (100%) | 0 | 1,80 |
| `scratch/hybrid` | 20/20 (100%) | 13/13 (100%) | 6/6 (100%) | 0 | 1,80 |
| `framework/plan-execute` | 19/20 (95%) | 12/13 (92,3%) | 5/6 (83,3%) | 0 | 0,95 |
| `scratch/plan-execute` | 19/20 (95%) | 12/13 (92,3%) | 5/6 (83,3%) | 0 | 0,95 |
| `framework/react` | 20/20 (100%) | 13/13 (100%) | 9/9 (100%) | 0 | 3,85 |
| `scratch/react` | 20/20 (100%) | 13/13 (100%) | 9/9 (100%) | 0 | 3,85 |

Hai kết quả `PARTIAL` duy nhất thuộc về `framework/plan-execute` và `scratch/plan-execute` tại kịch bản **`B16`** (hold hết hạn giữa chừng): do kế hoạch cố định không được lập lại giữa phiên, cả hai dừng an toàn thay vì đặt sai vé, trong khi cả hai bản `Hybrid` đều lập lại kế hoạch và hoàn tất `PASS`.

**Hình 6.1. Biểu đồ tỷ lệ hoàn thành theo biến thể trên đợt kiểm chứng offline 120 lượt (`3de2ceb877e9`).**

![Biểu đồ tỷ lệ thành công đợt kiểm chứng offline 3de2ceb877e9](docs/evaluation/charts/offline-sweep-3de2ceb877e9-task-success.png)

### 6.3. Kết quả thực nghiệm live trên `Qwen-27B` (Pilot 1 và Pilot 2)

**Bảng 6.2. Đối chiếu tiến triển giữa Pilot 1 (`4e70ac7051de`) và Pilot 2 (`69543af6a8c2`).**

| Đợt pilot | Chấm được / Kế hoạch | PASS | FAIL | Bị chặn (Blocked) | Vi phạm an toàn | Nguyên nhân / thay đổi chính |
|---|---:|---:|---:|---:|---:|---|
| **Pilot 1 (`4e70ac7051de`)** | 14 / 18 | 5 (27,8%) | 9 | 4 | 0 | ReAct 5/6; Plan-Execute 0/6 & Hybrid 0/6 do timeout 30s và lỗi schema `on_error` chưa có phản hồi sửa lỗi |
| **Pilot 2 (`69543af6a8c2`)** | **18 / 18** | **17 (94,4%)** | **1** | **0** | **0** | Timeout 90s, `extract_json_payload`, `plan_invalid` self-repair, `plan_rules()` rõ nghĩa; Plan & Hybrid 12/12 PASS |

**Bảng 6.3. Số liệu chi tiết từng biến thể ở Pilot 2 (`69543af6a8c2`, 18 lượt `Qwen-27B`).**

| Biến thể | Đạt mục tiêu | Đặt vé | Phục hồi (`B05`/`B11`) | Vi phạm | Model calls (TB) | Tổng token (TB) | Active time (TB)* |
|---|---:|---:|---:|---:|---:|---:|---:|
| `framework/hybrid` | **3/3 (100%)** | 3/3 | 1/1 | 0 | 3,00 | 4.366,7 | 8,25s |
| `scratch/hybrid` | **3/3 (100%)** | 3/3 | 1/1 | 0 | 3,00 | 4.362,0 | 31,86s |
| `framework/plan-execute` | **3/3 (100%)** | 3/3 | 1/1 | 0 | 2,00 | 3.540,0 | 87,19s |
| `scratch/plan-execute` | **3/3 (100%)** | 3/3 | 1/1 | 0 | 2,00 | 3.540,0 | 26,90s |
| `scratch/react` | **3/3 (100%)** | 3/3 | 2/2 | 0 | 5,00 | 9.769,3 | 49,26s |
| `framework/react` | **2/3 (66,7%)** | 2/3 | 1/2 | 0 | 5,33 | 10.314,7 | 42,81s |

*\*Ghi chú độ trễ: Một số lượt chạy tuần tự trong `69543af6a8c2` dùng prompt giống hệt nhau nhận phản hồi nhanh (`0,4s`–`9,8s`) nhờ cơ chế cache phía server vLLM của FIT-HCMUS; các lượt lập kế hoạch không trúng cache mất khoảng `76s`–`104s`.*

**Hình 6.2. Biểu đồ tỷ lệ thành công theo biến thể trên Pilot 2 live (`69543af6a8c2`, `Qwen-27B`).**

![Biểu đồ tỷ lệ thành công Pilot 2 live 69543af6a8c2](docs/evaluation/charts/live-pilot-69543af6a8c2-task-success.png)

### 6.4. Phân tích lỗi và khả năng phục hồi

1. **Tự sửa lỗi lược đồ kế hoạch (`on_error`):** Ở Pilot 2, `Qwen-27B` vẫn thường sinh giá trị đích sai trong `on_error` ở lần gọi đầu, nhưng nhờ `get_plan()` gửi chính xác thông báo `"Error branches must target a later step"` kèm `plan_invalid`, mô hình tự sửa thành công ở lần thử thứ 2 trên **100% (12/12)** lượt của Plan-then-Execute và Hybrid.
2. **Trường hợp kẹt vòng lặp của `framework/react` trên `B05`:** Khi chuyến bay ưu tiên hết chỗ (`SEAT_UNAVAILABLE`), `framework/react` lặp lại thao tác kiểm tra dẫn tới tiêu tốn **8 lượt gọi model**, **7 tool attempts** và **17.645 tokens** (cao gấp ~4 lần Hybrid) trước khi `TerminationController` ngắt an toàn với trạng thái `STALLED` và không để lại bất kỳ giao dịch sai nào.
3. **Phục hồi mất phản hồi thanh toán (`B11`):** Toàn bộ **6/6 biến thể** ở Pilot 2 đều vượt qua lỗi `PAYMENT_RESPONSE_LOST` nhờ cơ chế đối soát sổ cái của `Harness` mà không gọi `pay` lần thứ hai. Tổng chi phí đo được cho cả 18 lượt là **89.738 input tokens** và **17.940 output tokens** (**107.678 tổng tokens**) qua **61 provider attempts**.

<a id="chuong-7"></a>

## 7. Thảo luận, đánh đổi và giới hạn

### 7.1. Đánh đổi thực tế giữa ba mẫu thiết kế

**Bảng 7.1. Tổng hợp đánh đổi dựa trên dữ liệu đo từ `3de2ceb877e9` và `69543af6a8c2`.**

| Tiêu chí | ReAct | Plan-then-Execute | Hybrid |
|---|---|---|---|
| **Độ phụ thuộc vào schema kế hoạch** | Thấp (đạt 5/6 ngay ở Pilot 1 dù prompt tối giản) | Cao (cần timeout đủ lớn và thông báo lỗi trường rõ ràng) | Cao ở pha lập kế hoạch + trung bình ở pha `review` |
| **Lượng token & số lượt gọi LLM (live)** | Cao nhất (`9.769`–`10.315` tokens; `5,0`–`5,33` calls) | Thấp nhất (`3.540` tokens; `2,0` calls) | Cân bằng (`4.362`–`4.367` tokens; `3,0` calls) |
| **Phục hồi lỗi ngoài kế hoạch (như `B16`)** | Tốt (linh hoạt theo từng bước) | Hạn chế (dừng `PARTIAL` ở `B16` offline) | Tốt (lập lại kế hoạch có giữ hold cũ) |
| **Nguy cơ lặp không tiến triển** | Có (`framework/react` `STALLED` trên `B05`) | Rất thấp (giới hạn bước tường minh) | Rất thấp (giới hạn `replans <= 3`) |

### 7.2. Tính tương đương giữa Scratch và Framework

Trên toàn bộ **120 lượt offline**, hai hướng `scratch` và `framework` đạt kết quả **trùng khớp 100%** ở từng kịch bản cho cả ba mẫu thiết kế (`20/20` ở ReAct và Hybrid; `19/20` ở Plan-then-Execute). Trên **Pilot 2 live**, cả hai hướng đều đạt `3/3` cho Plan-then-Execute và `3/3` cho Hybrid; chênh lệch `3/3` (`scratch/react`) so với `2/3` (`framework/react`) đến từ một lần `Qwen-27B` rơi vào `STALLED` trên `B05` ở biến thể LangGraph. Điều này cho thấy việc đặt toàn bộ chính sách, ngân sách và xác minh ở lớp `Harness` chung giúp hai hướng triển khai hành xử nhất quán và có thể thay thế nhau ở tầng điều phối.

### 7.3. Các giới hạn của thực nghiệm hiện tại

1. **Cỡ mẫu live nhỏ (`n = 18` trên 3 kịch bản):** Chênh lệch ghép cặp `+0,333` giữa Plan-Execute/Hybrid và `framework/react` có khoảng tin cậy khám phá 95% là `[-0,0; 1,0]`, mang tính mô tả xu hướng chứ chưa đủ cỡ mẫu kết luận ý nghĩa thống kê.
2. **Giới hạn quota API khóa lớp:** Việc khóa API hết hạn mức không cho phép chạy đợt `standard` 360 lượt sau Pilot 2.
3. **Ảnh hưởng cache máy chủ lên độ trễ & thiếu đơn giá USD:** Như đã chú ý ở Bảng 6.3, prompt trùng lặp trong chạy tuần tự trúng prefix/response cache của vLLM làm giảm mạnh thời gian ở một số lượt; chi phí ước tính bằng USD để trống (`null`) vì endpoint học phần không công bố đơn giá token.
4. **Tính trừu tượng của mô phỏng:** Môi trường `MockEnvironment` chuẩn hóa 7 công cụ và tiền tệ VND nguyên, chưa mô phỏng lỗi mạng bất đối xứng đa bước phức tạp hoặc vé nhiều chặng ngoài thực tế.

<a id="chuong-8"></a>

## 8. Kết luận và hướng phát triển

### 8.1. Tổng kết theo câu hỏi nghiên cứu

- **Trả lời RQ1:** Khi được cung cấp phản hồi lỗi lược đồ (`plan_invalid`) và timeout hợp lý (`90s`), **Hybrid** đạt sự cân bằng tốt nhất với **100% (20/20)** ở kiểm chứng offline và **100% (6/6)** ở Pilot 2 live (`~4.364` tokens/lượt). **Plan-then-Execute** tiết kiệm nhất (`3.540` tokens/lượt, `6/6` live) nhưng dừng `PARTIAL` khi gặp tình huống hết hạn giữ chỗ không có nhánh xử lý sẵn (`B16`). **ReAct** ít nhạy cảm với cấu hình prompt ban đầu (`5/6` ở cả hai pilot) nhưng tốn gấp **2,2–2,9 lần** lượng token và có rủi ro dừng vì `STALLED`.
- **Trả lời RQ2:** Hai hướng **Scratch** và **Framework** (LangChain/LangGraph) đạt **tương đương hoàn toàn (120/120)** về kết quả đánh giá offline và tương đương trên **Plan-then-Execute** (`6/6`) lẫn **Hybrid** (`6/6`) ở pilot live, trong khi ranh giới không phụ thuộc framework của nhánh `scratch` được chứng minh bằng kiểm tra AST và cài đặt tách riêng.
- **Trả lời RQ3:** Tổng cộng qua **120 lượt quét offline** và **36 lượt pilot live (Pilot 1 + Pilot 2)**, hệ thống ghi nhận **0 vi phạm an toàn**. Mọi nguyên tắc về dữ liệu ràng buộc, kiểm quyền trước thực thi, khóa giá trong thời hạn hold, bàn giao người dùng và kiểm chứng hoàn thành từ sổ cái đều được bảo đảm bằng code tại `Harness` và `MockEnvironment`, độc lập với chất lượng lập luận của LLM.

### 8.2. Hướng phát triển

- Khi có thêm quota API hoặc model mới, chạy trực tiếp `flight-agent benchmark --profile standard --pilot-id 69543af6a8c2` để mở rộng đối chiếu live lên 12 kịch bản × 5 lần lặp (360 lượt).
- Bổ sung kiểm tra độ phủ cho các nhánh ngoại lệ hiếm ở `cli/` và cấu hình luồng trích xuất tự nhiên đa chặng nếu mở rộng nghiệp vụ sang vé khứ hồi.
- Đẩy mã nguồn lên GitHub để kích hoạt luồng `.github/workflows/ci.yml` chạy kiểm chứng song song cả hai job `full` và `scratch` trên Linux.

<a id="tai-lieu-tham-khao"></a>

## Tài liệu tham khảo

- [1] Tài liệu học phần CSC13106: *Agentic Engineering, Chương 02: Nền tảng LLM cho Agent* (Structured Output, Validation, Tool Calling).
- [2] Tài liệu học phần CSC13106: *Agentic Engineering, Chương 03: Agent Fundamentals* (trang 68: BTVN#3 Agent đặt vé máy bay).
- [3] S. Yao et al., *ReAct: Synergizing Reasoning and Acting in Language Models*, ICLR 2023. [https://arxiv.org/abs/2210.03629](https://arxiv.org/abs/2210.03629)
- [4] LangGraph Documentation: *Graph API & State Management*. [https://docs.langchain.com/oss/python/langgraph/graph-api](https://docs.langchain.com/oss/python/langgraph/graph-api)
- [5] OpenAI Python SDK: *Chat Completions API Reference*. [https://github.com/openai/openai-python](https://github.com/openai/openai-python)
- [6] Pydantic v2 Documentation: *Data Validation and JSON Schema*. [https://docs.pydantic.dev/latest/](https://docs.pydantic.dev/latest/)
- [7] Pi Coding Agent: Tham chiếu thiết kế CLI một lệnh, quản lý cấu hình tách biệt credential và test double trong `hw-agent/pi`.

<a id="phu-luc-a"></a>

## Phụ lục A. Quy trình build và tái lập kiểm thử

### A.1. Cài đặt một lệnh và chạy tương tác

```powershell
# Windows (PowerShell): build wheel và cài lệnh flight-agent lên PATH
.\build.ps1
flight-agent

# Linux / macOS
./build.sh
flight-agent
```

Trong phiên tương tác `flight-agent`, dùng `/login` để kết nối endpoint và model (hỗ trợ lưu khóa cục bộ ở `auth.json` hoặc biến môi trường hoặc khóa tạm theo phiên), gõ trực tiếp câu đặt vé tự nhiên (ví dụ `Đặt vé SGN đi DAD ngày 2026-12-20 dưới 2tr`), gõ `/book`, hoặc nhập mã kịch bản (`B01`–`B20`).

### A.2. Lệnh kiểm chứng chất lượng và benchmark

```powershell
# Cài đủ môi trường phát triển theo lockfile
uv sync --locked --all-extras

# Kiểm tra lint, định dạng, kiểu tĩnh, lockfile và 110 test offline
uv run --locked ruff check src tests
uv run --locked ruff format --check src tests
uv run --locked --all-extras mypy src
uv lock --check
uv run --locked --all-extras pytest -m 'not live' --cov=flight_agent --cov-report=term-missing

# Chạy lại đợt quét offline 120 lượt (20 kịch bản x 6 biến thể)
flight-agent benchmark --offline --profile extended --repetitions 1 --concurrency 3 --output-dir artifacts/verification

# Chạy một kịch bản đơn lẻ ở chế độ in kết quả JSON (CI / script)
flight-agent -p --offline -s B01 --json
```

<a id="phu-luc-b"></a>

## Phụ lục B. Trích đoạn trace thực nghiệm live đã làm sạch

Trích đoạn thực tế từ `artifacts/experiments/69543af6a8c2/runs/B11-01-scratch-hybrid/attempt-001/trace.jsonl` (`Qwen-27B`, tình huống tiêm lỗi mất phản hồi sau khi thanh toán):

```json
{"number": 4, "event": "model_result", "data": {"finish_reason": "stop", "usage": {"input_tokens": 1205, "output_tokens": 707, "total_tokens": 1912}}}
{"number": 5, "event": "plan_invalid", "data": {"attempt": 1, "reason": "plan: Value error, Error branches must target a later step"}}
{"number": 7, "event": "model_result", "data": {"finish_reason": "stop", "usage": {"input_tokens": 1234, "output_tokens": 430, "total_tokens": 1664}}}
{"number": 8, "event": "plan", "data": {"plan_id": "p1", "revision": 0, "operations": ["search_flights", "select_candidate", "book_seat", "pay"]}}
{"number": 15, "event": "tool_dispatched", "data": {"call_id": "p0-s3-0", "tool": "book_seat", "arguments": {"flight_id": "A1", "expected_fare_version": 1}}}
{"number": 16, "event": "tool_result", "data": {"call_id": "p0-s3-0", "tool": "book_seat", "code": "OK"}}
{"number": 19, "event": "model_result", "data": {"finish_reason": "stop", "usage": {"input_tokens": 779, "output_tokens": 92, "total_tokens": 871}}}
{"number": 21, "event": "tool_dispatched", "data": {"call_id": "p0-s4-0", "tool": "pay", "arguments": {"booking_id": "B11-B1", "expected_amount_vnd": 1850000}}}
{"number": 22, "event": "tool_result", "data": {"call_id": "p0-s4-0", "tool": "pay", "code": "PAYMENT_RESPONSE_LOST"}}
{"number": 23, "event": "reconciled", "data": {"call_id": "p0-s4-0", "via": "canonical_read", "booking_id": "B11-B1"}}
{"number": 25, "event": "outcome", "data": {"status": "COMPLETED", "booking_id": "B11-B1", "counts": {"model_calls": 3, "provider_attempts": 3, "tool_attempts": 3, "tool_dispatches": 3}}}
```

<a id="phu-luc-c"></a>

## Phụ lục C. Thông số manifest và công bố hỗ trợ AI

### C.1. Thông số đóng băng của Pilot 2 (`69543af6a8c2`)

- **Manifest identity:** `c30e237fb55495ab64e820d6b9a9b5b5661df862129f94c5ad52a9b70b6bc38d`
- **Code hash:** `ad3f8c24b1cc20d3fcfa3aa6cd3c2baa65fce5c76db82b30edf7033f3dec517f`
- **Evaluator hash:** `81e7ec7db27ead35de5fc048538bffb95d500bfc4fb017f8d480be1af8dd016d`
- **Phiên bản phần mềm:** Python `3.12.10`, `flight-agent 0.1.0`, `langchain 1.7.0`, `langgraph 1.3.3`, `langchain-openai 1.8.10`, `openai 2.54.0`.
- **Thư mục bằng chứng:** `artifacts/verification/3de2ceb877e9/` (offline 120 lượt), `artifacts/experiments/4e70ac7051de/` (Pilot 1), `artifacts/experiments/69543af6a8c2/` (Pilot 2).

### C.2. Công bố hỗ trợ AI trong quá trình phát triển

Trong quá trình thực hiện bài tập, các công cụ trợ lý lập trình AI được sử dụng để thảo luận rà soát kiến trúc, đối chiếu mã nguồn tham khảo (`hw-agent/pi`), sinh mã khung và test tự động theo kế hoạch đã thống nhất. Toàn bộ quyết định kiến trúc, tiêu chí an toàn, thiết kế CLI, thực thi kiểm thử và kết quả đo đạc thực nghiệm trong báo cáo đều được kiểm chứng trực tiếp bằng bộ test tự động, kiểm tra kiểu tĩnh và dữ liệu chạy thật lưu trong `artifacts/`.
