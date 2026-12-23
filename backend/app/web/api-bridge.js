/* Cầu nối UI của chị Quỳnh (ui/) với API v1. Không sửa file nào trong ui/.
   1. Trước khi app.js chạy: lấy mọi đơn của từng shop từ backend (GET /findings?detail=true) và ghi vào window.DATA.
      Đơn demo có sẵn trong data.js giữ lời mô tả, chỉ thay số; các đơn khác dựng từ kết quả rule.
   2. Đề xuất ở màn Kênh bán lấy từ POST /channels/recommend, thay câu viết sẵn trong app.js.
   3. Khi bật chế độ chỉ bán online: bỏ kênh tại quầy và shop chỉ bán tại quầy (backend quyết định qua /system).
   4. Nạp live.js (duyệt, ghi kết quả, nhật ký), shop.js (thiết lập, nhập file, biểu phí, đối soát lại, cài đặt) và chat.js (trợ lý AI).
   Nếu API lỗi, giao diện chạy tiếp bằng data.js như cũ. */
"use strict";
(() => {
  const API = "/api/v1";
  const OWNER = { "MCH-018": "u-018-owner", "MCH-011": "u-011-owner", "MCH-015": "u-015-owner" };
  const STATE = { OPEN: "issue", NEEDS_REVIEW: "issue", DATA_MISSING: "issue", WAIT: "wait", MATCHED: "ok" };
  const tokens = {};
  const dmy = s => (s ? s.slice(0, 10).split("-").reverse().join("/") : "");
  const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const bridge = (window.API_BRIDGE = { ok: false, findings: {}, advice: {}, system: null, settings: {} });

  async function token(user) {
    if (!tokens[user]) {
      const r = await fetch(API + "/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ user_id: user }) });
      if (!r.ok) throw new Error(`login ${r.status}`);
      tokens[user] = (await r.json()).access_token;
    }
    return tokens[user];
  }
  async function call(user, path, init, headers) {
    const go = async () => fetch(API + path, { ...init, headers: { ...headers, Authorization: "Bearer " + (await token(user)) } });
    let r = await go();
    if (r.status === 401) { delete tokens[user]; r = await go(); } // phiên hết hạn sau 8 giờ: đăng nhập lại một lần
    return { ok: r.ok, status: r.status, data: await r.json().catch(() => ({})) };
  }
  const post = (user, path, body, key) => call(user, path, { method: "POST", body: JSON.stringify(body || {}) },
    { "Content-Type": "application/json", "Idempotency-Key": key || crypto.randomUUID() });

  bridge.post = post;
  bridge.put = (user, path, body) => call(user, path, { method: "PUT", body: JSON.stringify(body || {}) }, { "Content-Type": "application/json" });
  bridge.del = (user, path) => call(user, path, { method: "DELETE" }, {});
  bridge.get = (user, path) => call(user, path, {}, {});
  bridge.token = token;

  /* Tên và việc cần làm theo reference/root_causes.csv của BTC */
  const RC = {
    IN_TRANSIT: ["Tiền đang về", "Theo dõi, chưa cần liên hệ."],
    FEE_NOT_ACCRUED: ["Chưa hạch toán phí cổng", "Ghi sổ khoản phí đối tác đã trừ, giảm công nợ. Không cần liên hệ đối tác."],
    FEE_OVERCHARGE: ["Phí cao hơn hợp đồng", "Tách phần phí đúng hợp đồng và phần vượt; đề nghị đối tác hoàn phần vượt."],
    STALE_FEE_SCHEDULE: ["Nội bộ đang dùng biểu phí cũ", "Cập nhật biểu phí nội bộ và hạch toán phần chênh."],
    SETTLEMENT_LATE: ["Quá hạn chưa về ngân hàng", "Đề nghị đối tác tra soát và cho biết ngày tiền về."],
    REFUND_NOT_SYNCED: ["Đã hoàn tiền nhưng sổ chưa ghi", "Ghi nhận hoàn tiền, giảm doanh thu, đối chiếu phần phí không được hoàn."],
    COD_NOT_REMITTED: ["Hãng chưa trả tiền COD", "Đối soát vận đơn với hãng, yêu cầu bảng kê nộp tiền."],
    TRANSFER_UNMATCHED: ["Tiền chuyển khoản chưa gắn vào đơn", "Khớp theo số tiền, thời điểm, người chuyển; giảm công nợ. Không thu khách lần hai."],
    DUPLICATE_CAPTURE: ["Khách bị trừ tiền 2 lần", "Hoàn một giao dịch cho khách, ghi khoản phải trả đến khi hoàn xong."],
    PARTIAL_PAYMENT: ["Khách thanh toán thiếu", "Thu nốt phần thiếu hoặc điều chỉnh nếu chấp nhận giảm giá."],
    PLATFORM_SUBSIDY_MISSING: ["Chưa ghi trợ giá sàn", "Ghi nhận doanh thu trợ giá sàn."],
    COMMISSION_NOT_ACCRUED: ["Chưa hạch toán hoa hồng sàn", "Ghi sổ khoản hoa hồng sàn đã trừ, đóng công nợ."],
    PROVIDER_HOLD: ["Đối tác đang giữ tiền", "Bổ sung chứng từ theo lý do giữ tiền, theo dõi ngày nhả tiền."],
    SHIPPING_OMITTED: ["Tiền về thiếu phí ship", "Yêu cầu đối tác trả bổ sung phí ship đã thu."],
    CHARGEBACK: ["Bị ghi nợ tranh chấp thẻ", "Lập hồ sơ giao hàng và hóa đơn, phản hồi trong hạn, đồng thời ghi sổ khoản đã bị trừ."],
    CANCEL_NOT_REFUNDED: ["Đơn hủy nhưng chưa hoàn khách", "Hoàn tiền cho khách. Phí cổng có thể không được trả lại."],
    ORDER_MAPPING_ERROR: ["Thanh toán gắn sai đơn", "Sửa liên kết theo mã tham chiếu cổng, mở lại công nợ đúng đơn."],
    FALSE_PAYMENT_SUCCESS: ["Máy POS báo thành công nhưng không có tiền", "Đối chiếu nhật ký máy POS với cổng thanh toán; thu lại khách hoặc ghi nhận thất thoát."],
    CASH_DRAWER_SHORT: ["Tiền mặt cuối ca bị thiếu", "Kiểm tra lại ca thu ngân, bồi hoàn hoặc ghi nhận thiếu quỹ."],
    WITHHOLDING_NOT_ACCRUED: ["Chưa ghi khoản khấu trừ trên tiền về", "Ghi sổ khoản đối tác đã khấu trừ."],
    PAYOUT_NETTING: ["Bị phạt dù giao đúng hạn", "Gửi đối tác mốc thời gian giao hàng, đề nghị xem lại tiền phạt."],
  };
  const PNAME = { JNT: "J&T", CASH: "Tiền mặt", BANK_TRANSFER: "Chuyển khoản", TIKTOK: "TikTok Shop", SHOPEE: "Shopee",
                  VIETQR: "VietQR", ONEPAY: "OnePay", MOMO: "MoMo", ZALOPAY: "ZaloPay", VNPAY: "VNPAY", GHN: "GHN", GHTK: "GHTK" };
  /* Đơn online không có máy POS: cùng nguyên nhân, gọi khác. */
  const RC_ONLINE = { FALSE_PAYMENT_SUCCESS: ["Đơn báo đã thanh toán nhưng không có tiền", "Đối chiếu giao dịch với cổng thanh toán; thu lại khách hoặc ghi nhận thất thoát."] };
  const SRC = m => ({ COD: "carrier", ESCROW: "market", CASH: "oms", TRANSFER: "bank" }[m] || "gateway");
  const KIND = { REFUND: "refund", LEDGER_FIX: "book", LINK_CORRECTION: "link", CASH_SHORTAGE_REVIEW: "claim" };
  const STEP = { ORD: "Đơn hàng", PAY: "Thanh toán", TXN: "Giao dịch cổng", SHP: "Vận đơn", STL: "Tiền về từ đối tác", BNK: "Ngân hàng",
                 GL: "Sổ kế toán", AR: "Sổ công nợ", REF: "Hoàn tiền", CNT: "Kiểm quỹ" };
  const num = n => Math.abs(n).toLocaleString("en-US");
  const money = s => s.replace(/(\d{1,3}(?:\.\d{3})+|\d+)\s?₫/g, (_, n) => n.replace(/\./g, ",") + " VND"); // giao diện viết 743,510 VND
  const time = s => (s ? `${s.slice(11, 16)} ${dmy(s)}` : "");

  const kindOf = type => KIND[type] || "claim";
  /* Đề xuất của rule → thẻ việc cần làm của UI. Số người duyệt do backend quyết định. */
  /* Tin mẫu gửi đối tác, chỉ ghép từ số liệu và chứng từ của rule nên có ngay, không chờ AI. Chỉ nêu mã đối tác tra được. */
  const FULL = { SHOPEEFOOD: "ShopeeFood", GRABFOOD: "GrabFood", LAZADA: "Lazada" };
  function template(f, a) {
    if (!["CLAIM_CARRIER", "CLAIM_PROVIDER", "PROVIDER_REQUEST"].includes(a.action_type) || !a.recipient || !f.provider) return "";
    const p = PNAME[f.provider] || FULL[f.provider] || f.provider, id = f.order_id, n = `${num(a.amount_vnd)} VND`, due = dmy(f.expected_payout_date), grace = dmy(f.grace_end_date);
    const late = `${due ? ` Hạn chuyển tiền là ${due}${grace ? `, ân hạn đến hết ${grace}` : ""}.` : ""} Đến hết ${dmy(f.cutoff_date)}, ngân hàng của cửa hàng chưa nhận được khoản này.`;
    const say = {
      COD_NOT_REMITTED: `Cửa hàng đề nghị ${p} đối chiếu và chuyển tiền thu hộ của đơn ${id}. Số tiền cần chuyển sau phí là ${n}.${late}`,
      SETTLEMENT_LATE: `Cửa hàng đề nghị ${p} kiểm tra và chuyển tiền của đơn ${id}. Số tiền cần chuyển sau phí là ${n}.${late}`,
      ...(["EWALLET", "ESCROW"].includes(f.method) && { SETTLEMENT_LATE: `Đơn ${id} đã quá hạn nhưng cửa hàng chưa thấy ${n} trong ví ${p}. Đề nghị ${p} kiểm tra giao dịch và cho biết ngày tiền vào ví.` }),
      FALSE_PAYMENT_SUCCESS: `Đơn ${id} được ghi nhận đã thanh toán ${n} nhưng cửa hàng chưa thấy khoản này về tài khoản. Đề nghị ${p} kiểm tra trạng thái giao dịch. Nếu giao dịch thành công, đề nghị cho biết ngày chuyển tiền.`,
      PROVIDER_HOLD: `Giao dịch của đơn ${id}, số tiền ${n}, đang bị giữ. Đề nghị ${p} cho biết lý do, giấy tờ cần bổ sung và ngày dự kiến chuyển tiền.`,
      FEE_OVERCHARGE: `Phí đã trừ của đơn ${id} cao hơn mức phí trong hợp đồng ${n}. Đề nghị ${p} kiểm tra và hoàn lại khoản chênh lệch này.`,
      CHARGEBACK: `Đơn ${id} bị trừ ${n} do tranh chấp thẻ. Đề nghị ${p} gửi hồ sơ tranh chấp, tách rõ tiền giao dịch và phí xử lý, và cho biết thời hạn phản hồi.`,
      SHIPPING_OMITTED: `Khách đã trả phí giao hàng của đơn ${id} nhưng khoản này chưa có trong số tiền ${p} chuyển cho cửa hàng. Đề nghị ${p} kiểm tra và chuyển bổ sung ${n}.`,
      PAYOUT_NETTING: `Đơn ${id} bị trừ tiền phạt ${n}, trong khi dữ liệu của cửa hàng cho thấy đơn được giao đúng hạn cam kết. Đề nghị ${p} đối chiếu thời gian giao hàng và hoàn lại khoản đã trừ.`,
    }[f.root_cause_code] || `Đề nghị ${p} kiểm tra đơn ${id}, số tiền ${n}, và phản hồi cho cửa hàng.`;
    const refs = (f.evidence_refs || []).filter(r => /^(ORD|TXN|CTR)-/.test(r) || /^STL-\d+$/.test(r));
    return `Kính gửi ${p},\n\n${say}\n\nMã đối chiếu: ${refs.join(", ")}.\n\nCửa hàng mong nhận được phản hồi bằng văn bản. Xin cảm ơn.`;
  }
  function toAct(a, i, p, shop, f) {
    const type = a.action_type, two = a.required_approvals > 1, max = bridge.settings[shop]?.approval.single_approver_limit_vnd || 1e6, cap = max.toLocaleString("en-US");
    return { id: "A" + (i + 1), type, two, why: !two ? `đến ${cap} VND, không sửa sổ kế toán` : a.amount_vnd > max ? `trên ${cap} VND` : "áp dụng cho mọi lần sửa sổ hoặc gắn lại đơn",
      kind: kindOf(type), name: a.label.replace(/\bprovider\b|đối tác/g, p || "đối tác"), amt: a.amount_vnd,
      to: type === "REFUND" || type === "COLLECT_BALANCE" ? "Khách hàng" : type === "CASH_SHORTAGE_REVIEW" ? "Cửa hàng"
        : type === "LEDGER_FIX" ? "Sổ kế toán" : type === "LINK_CORRECTION" ? "Phần mềm bán hàng" : p,
      note: (a.recipient || "").replace(/^[A-Z_]+\b/, c => PNAME[c] || c), msg: "", tpl: f ? template(f, a) : "" };
  }
  bridge.toAct = toAct;

  /* Các chỗ dễ đọc nhầm, dùng chung cho mọi đơn:
     - hạn trả hiện từng mốc, vì hạn COD tính từ ngày đặt chứ không phải ngày giao;
     - giao dịch chưa thành công thì chưa phát sinh phí, số phải thu là đủ tiền đơn;
     - thiếu quỹ là chênh lệch của cả ngày, chưa biết thuộc đơn nào. Mã đơn chỉ để tra cứu, theo quy ước xuất kết quả của đề. */
  function tidy(o, f) {
    const s = (f.date_reasoning || []).join(" "), at = s.match(/^(Đặt đơn \(COD\)|Khách thanh toán) lúc (\d\d:\d\d) ngày (\d\d\/\d\d\/\d{4})/), from = s.match(/bắt đầu đếm từ (\d\d\/\d\d\/\d{4})/), days = s.match(/Cộng (\d+) ngày làm việc/);
    if (at && days && o.due && o.dates.length) {
      const cod = at[1].startsWith("Đặt");
      o.dates = [[cod ? "Ngày đặt hàng" : "Ngày thanh toán", `${at[2]} ${at[3]}`], ["Bắt đầu tính hạn", from ? from[1] : at[3]], ["Thời gian chuyển tiền", `${days[1]} ngày làm việc`],
        ...o.dates.filter(([k]) => !["Ngày đặt hàng", "Ngày thanh toán"].includes(k))];
      o.terms = `Hạn trả tính từ ${cod ? "ngày đặt hàng, không tính từ ngày giao" : "ngày khách thanh toán"}.${from ? " Ngày nghỉ hoặc sau giờ chốt thì tính từ ngày làm việc kế tiếp." : ""}`;
    }
    const b = f.net_breakdown || {}, x = f.extra || {};
    if (o.rc === "FALSE_PAYMENT_SUCCESS" && !f.received_vnd && f.open_exposure_vnd > 0) {
      o.net = f.open_exposure_vnd; o.netName = "Khách phải trả"; delete o.fee3;
      o.calc = [["Tiền hàng", b.seller_basis], ["Phí giao hàng khách trả", b.shipping_customer]].filter(([, n]) => n).concat([["Khách phải trả", o.net]]);
      if (/giao dịch thất bại/.test(o.notes.join(" "))) o.chain = o.chain.map(c => /^(PAY|TXN)-/.test(c[1]) ? [c[0], `${c[1]} · Thất bại`, "miss", c[3]] : c);
      o.notes = [...o.notes.filter(t => !/^Hợp đồng /.test(t)), "Chưa có giao dịch thành công nên chưa phát sinh phí thanh toán."];
    }
    if (o.rc === "CASH_DRAWER_SHORT" && x.business_date) {
      const day = dmy(x.business_date), pos = x.expected_cash_vnd ?? x.pos_cash_total_vnd;
      Object.assign(o, { drawer: { day, pos, count: x.counted_cash_vnd, short: x.shortage_vnd ?? o.exp }, title: "Thiếu quỹ, chưa xác định đơn", due: "", grace: "", age: 0, dates: [], terms: "", calc: [],
        notes: [`Biên bản kiểm quỹ ngày ${day}: thiếu ${num(x.shortage_vnd ?? o.exp)} VND so với máy POS.`, `Chưa xác định khoản thiếu thuộc đơn nào. Mã ${f.order_id} chỉ dùng để tra cứu.`],
        chain: [["Máy POS", `${num(pos)} VND`, "ok", day], ["Kiểm quỹ", `${num(x.counted_cash_vnd ?? pos - o.exp)} VND`, "miss", day]] });
      delete o.fee3;
    }
    return o;
  }

  function toOrder(f, shop) {
    const p = PNAME[f.provider] || f.provider || "", state = STATE[f.status] || "issue", rc = f.root_cause_code, RCX = f.channel === "POS" ? RC : { ...RC, ...RC_ONLINE };
    const net = f.entitled_net_vnd ?? f.contractual_net_vnd ?? null, due = dmy(f.expected_payout_date), age = f.days_overdue || 0;
    const o = { id: f.order_id, shop, ch: f.channel, p, src: SRC(f.method), date: dmy(f.order_time), net, got: f.received_vnd || 0,
      exp: f.open_exposure_vnd || 0, state, rc, pr: f.priority || "P3", ct: f.contract_id || "", age, due,
      grace: dmy(f.grace_end_date), review: dmy(f.recheck_date || f.grace_end_date), cust: rc === "PARTIAL_PAYMENT", wallet: !!f.extra?.in_wallet,
      title: state === "ok" ? undefined : f.extra?.in_wallet ? "Tiền đang ở ví" : (RCX[rc] || [rc])[0], chain: [], calc: [], dates: [], terms: "", acts: [] };
    if (state === "ok") return o;
    o.why = money((f.reasoning || []).join(" ")) || (RCX[rc] || ["", ""])[0];
    o.todo = f.extra?.in_wallet ? `Tiền đã ở ví ${p}. Rút về ngân hàng, không cần liên hệ đối tác.` : rc === "SETTLEMENT_LATE" && ["EWALLET", "ESCROW"].includes(f.method) ? `Mở ví ${p} kiểm tra. Có tiền thì rút về ngân hàng, chưa có thì liên hệ ${p}.` : (RCX[rc] || ["", "Kiểm tra chứng từ."])[1];
    o.short = o.exp ? `${o.exp < 0 ? "Thừa" : ["COD_NOT_REMITTED", "SETTLEMENT_LATE", "PROVIDER_HOLD"].includes(rc) ? "Chưa về ngân hàng" : "Thiếu"} ${num(o.exp)} VND${due ? `, hạn ${due}` : ""}` : due ? `Hạn ${due}` : o.title;
    o.terms = money((f.date_reasoning || []).join(" "));
    const b = f.net_breakdown || {};
    if (net != null && b.customer_paid != null) {
      const base = b.platform_subsidy ? [["Tiền hàng", b.seller_basis], ["Trợ giá sàn", b.platform_subsidy], ["Phí giao hàng khách trả", b.shipping_customer]] : [["Khách thanh toán", b.customer_paid]]; // có trợ giá thì tính từ tiền hàng như rule
      o.calc = [...base, ["Phí thanh toán", -(b.processing_fee || 0)],
                ["Hoa hồng sàn", -(b.commission || 0)], ["Khấu trừ", -(b.withholding || 0)], ["Phí giao hàng shop chịu", -(b.shipping_merchant || 0)]]
        .filter(([, n]) => n).concat([[`${p || "Đối tác"} phải trả shop`, net]]);
    }
    o.notes = (f.reasoning || []).filter(t => !o.calc.length || !/ = phải nhận /.test(t)).map(money); // phép tính đã có bảng số tiền
    if (o.calc.length && f.fee_check) o.fee3 = [f.fee_check.contract_vnd, f.fee_check.deducted_vnd, f.fee_check.booked_vnd];
    o.dates = [["Ngày đặt hàng", time(f.order_time)], ...(due ? [["Hạn thanh toán", due]] : []), ...(age > 0 ? [["Trễ hạn", `${age} ngày`]] : []),
               ...(state === "wait" && o.review ? [["Kiểm tra lại", o.review]] : [])].filter(r => r[1]);
    const refs = (f.evidence_refs || []).filter(r => STEP[r.split("-")[0]]);
    o.chain = refs.map(r => [STEP[r.split("-")[0]], r, "ok", ""]);
    if (o.wallet) o.chain.push(["Rút về ngân hàng", "Chưa rút", "wait", ""]);
    else if (state === "wait") o.chain.push([`${p} chuyển tiền`, "Chưa đến hạn", "wait", ""]);
    else if (o.exp > 0 && !refs.some(r => /^(STL|BNK)/.test(r))) o.chain.push([`${p} chuyển tiền`, "Chưa có", "miss", ""]);
    o.acts = (f.recommended_actions || []).map((a, i) => toAct(a, i, p, shop, f));
    return tidy(o, f);
  }

  async function shopFindings(shop) {
    const user = OWNER[shop], out = [];
    let cursor = "";
    do {
      const r = await fetch(`${API}/findings?detail=true&limit=200${cursor ? "&cursor=" + encodeURIComponent(cursor) : ""}`,
        { headers: { Authorization: "Bearer " + (await token(user)) } });
      if (!r.ok) throw new Error(`findings ${shop}: ${r.status}`);
      const page = await r.json();
      out.push(...page.data);
      cursor = page.next_cursor || "";
    } while (cursor);
    return out;
  }

  /* Chỉ đơn bán online: bỏ kênh tại quầy, tiền mặt và shop không có kênh online nào. `keep`: đơn của đề vẫn hiện dù bán tại quầy. */
  function onlineOnly(keep) {
    const D = window.DATA, kept = o => keep.includes(o.id);
    for (const [id, s] of Object.entries(D.shops)) {
      if (!D.orders.some(o => o.shop === id && o.ch === "POS" && kept(o))) delete s.ch.POS;
      s.fees = s.fees.filter(x => x.p !== "Tiền mặt");
      if (!Object.keys(s.ch).length) delete D.shops[id];
    }
    D.orders = D.orders.filter(o => D.shops[o.shop] && (o.ch !== "POS" || kept(o)));
    D.cells = D.cells.filter(c => D.shops[c.shop] && c.ch !== "POS");
  }

  /* Đơn có sẵn trong data.js giữ lời mô tả của UI, chỉ thay số; số tiền và số người duyệt theo rule. */
  function merge(written, f, shop) {
    const o = structuredClone(written);
    const set = (k, v) => { if (v !== null && v !== undefined && v !== "") o[k] = v; };
    set("net", f.entitled_net_vnd); set("got", f.received_vnd); set("exp", f.open_exposure_vnd);
    set("rc", f.root_cause_code); set("pr", f.priority); set("ct", f.contract_id);
    set("due", dmy(f.expected_payout_date)); set("grace", dmy(f.grace_end_date)); set("state", STATE[f.status]);
    o.acts = (o.acts || []).flatMap(a => {
      const r = (f.recommended_actions || []).find(x => kindOf(x.action_type) === a.kind);
      return r ? [{ ...toAct(r, 0, o.p, shop, f), ...a, amt: r.amount_vnd }] : [];
    });
    return tidy(o, f);
  }

  /* Lấy mọi đơn của một shop và dựng lại danh sách. Gọi lúc mở trang và sau mỗi lần đối soát lại.
     Kết quả của đơn viết sẵn đã khác (ví dụ tiền vừa về) thì lời mô tả cũ không còn đúng: dựng lại từ kết quả rule. */
  const written = {};
  async function loadShop(shop) {
    const D = window.DATA, [list, settings] = await Promise.all([shopFindings(shop), call(OWNER[shop], "/settings", {}, {})]);
    if (!settings.ok) throw new Error(`settings ${shop}: ${settings.status}`);
    bridge.settings[shop] = settings.data;
    for (const f of list) {
      const at = D.orders.findIndex(x => x.id === f.order_id);
      if (at >= 0 && !bridge.findings[f.order_id]) written[f.order_id] = D.orders[at];
      bridge.findings[f.order_id] = f;
      const w = written[f.order_id], state = STATE[f.status];
      const same = w && w.state === state && (w.got || 0) === (f.received_vnd || 0) && (w.exp || 0) === (f.open_exposure_vnd || 0);
      const o = same && (state !== "issue" || w.rc === f.root_cause_code) ? merge(w, f, shop) : toOrder(f, shop);
      if (at < 0) D.orders.push(o); else D.orders[at] = o;
    }
    D.cells = D.cells.filter(c => c.shop !== shop); // các dòng gộp: không cần nữa vì danh sách đã đủ đơn
    for (const [c, m] of Object.entries(D.shops[shop].ch)) {
      const parts = list.filter(f => f.channel === c).map(f => ({ gmv: f.gmv_vnd, ...(f.net_breakdown || {}) })), sum = k => parts.reduce((t, x) => t + (x[k] || 0), 0);
      m.gmv = sum("gmv");
      m.ded = sum("processing_fee") + sum("commission") + sum("withholding");
      m.paid = sum("customer_paid");
      m.fee = sum("customer_paid") ? m.ded / sum("customer_paid") : 0;
    }
  }
  const advise = async shop => { const r = await post(OWNER[shop], "/channels/recommend"); if (r.ok) bridge.advice[shop] = r.data.advice; };
  bridge.reload = async shop => { await Promise.all([loadShop(shop), advise(shop).catch(() => {})]); syncAdvice(); };

  async function syncOrders() {
    const D = window.DATA;
    const [system, actors] = await Promise.all(["/system", "/auth/users"].map(async path => {
      const response = await fetch(API + path);
      if (!response.ok) throw new Error(path + ": " + response.status);
      return response.json();
    }));
    bridge.system = system;
    bridge.actors = Object.fromEntries(actors.filter(a=>OWNER[a.merchant_id]).map(a=>[a.user_id, a]));
    if (bridge.system.online_only) onlineOnly(bridge.system.case_orders || []);
    const shops = Object.keys(D.shops).filter(s => OWNER[s]);
    await Promise.all([...shops.map(s => advise(s).catch(() => {})), ...shops.map(loadShop)]);
    bridge.ok = true;
    if (!location.hash && bridge.settings[shops[0]]?.setup?.completed_at) location.hash = "#/hom-nay"; // đã thiết lập rồi thì vào thẳng Tổng quan
  }

  /* ADVICE là bảng câu viết sẵn của app.js. Shop nào backend trả lời thì thay cả bảng của shop đó. */
  function syncAdvice() {
    for (const [shop, list] of Object.entries(bridge.advice)) {
      ADVICE[shop] = Object.fromEntries(list.map(a => [a.channel, { kind: a.decision, rec: a.headline, why: esc(a.reason), vp: esc(a.vpbank_product), cmp: esc(a.vpbank_condition) }]));
    }
  }

  function loadApp() {
    /* Chưa vẽ gì cho tới khi có đủ tiền đã thu và việc đã làm: vẽ sớm thì số tiền, số việc nhảy ngay trước mắt người dùng.
       Mạng quá chậm thì sau 12 giây vẫn vẽ bằng phần đã có. */
    bridge.hold = bridge.ok;
    const show = () => { if (!bridge.hold) return; bridge.hold = false; if (typeof render === "function") render(); };
    const saved = () => Promise.resolve(window.LIVE?.ready).then(show, show);
    if (bridge.hold) setTimeout(() => { if (bridge.hold) { show(); offline("Mạng chậm, tiền đã thu và việc đã làm có thể chưa hiện đủ. Tải lại trang để xem lại."); } }, 12000);
    const load = (src, then) => { const s = document.createElement("script"); s.src = src; s.onload = then; s.onerror = () => { offline("Trang tải chưa đủ, một số nút sẽ không chạy."); saved(); }; document.body.appendChild(s); };
    load("app.js", () => { if (!bridge.ok) return offline(); syncAdvice(); if (route()[0] === "kenh") render(true); load("live.js", () => load("shop.js", () => load("bank.js", () => load("offers.js", () => load("chat.js", saved))))); });
  }

  /* Không có backend thì app.js chạy bằng số mẫu trong trình duyệt: phải nói rõ, nếu không người dùng tưởng đã lưu. */
  bridge.offline = offline;
  function offline(text = "Chưa kết nối được hệ thống. Số liệu đang hiện là bản mẫu, thao tác không được lưu.") {
    if (document.getElementById("offline")) return;
    document.body.insertAdjacentHTML("afterbegin", `<div id="offline" role="alert" style="position:sticky;top:0;z-index:9;display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;justify-content:center;padding:10px 14px;background:#fdecea;color:#8a1c12;font-size:14.5px"><span>${text}</span><button class="btn sm" type="button" onclick="location.reload()">Tải lại</button></div>`);
  }

  async function start() {
    const main = document.getElementById("main");
    main.innerHTML = '<p style="padding:32px;color:#5b6475">Đang lấy kết quả đối soát từ hệ thống…</p>';
    for (let i = 0; i < 3 && !bridge.ok; i++) { // mạng chập chờn hoặc máy chủ vừa thức dậy: thử lại hai lần rồi mới báo
      if (i) await new Promise(r => setTimeout(r, 800 * i));
      try { await syncOrders(); } catch (e) { console.warn("API bridge: lần đọc số liệu bị lỗi", e); }
    }
    loadApp();
  }

  document.addEventListener("DOMContentLoaded", () => {
    for (const x of ["app.js", "live.js", "shop.js", "bank.js", "offers.js", "chat.js"]) document.head.insertAdjacentHTML("beforeend", `<link rel="preload" as="script" href="${x}">`);
    FMSOnboarding.mount({onComplete: start});
  });
})();
