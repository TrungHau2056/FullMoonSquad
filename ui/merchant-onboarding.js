/* Full Moon Squad — merchant profile onboarding (dependency-free).
   Demo identity only: the profile's role must not grant real authorization. */
(function () {
  'use strict';
  const KEY = 'fms.demoMerchantProfile.v1';
  const CONSENT_VERSION = 'demo-draft-v2';
  // One text for the form and for Thiết lập. It states what is shared with VPBank, why and for how long.
  const TERMS = `<ul>
      <li>Ứng dụng chỉ đọc dữ liệu từ các nguồn shop kết nối. Không tự chuyển tiền, hoàn tiền, gửi tin hay sửa sổ kế toán.</li>
      <li>Tên, số điện thoại và địa chỉ người mua được thay bằng mã trước khi lưu và trước khi đưa cho AI.</li>
      <li>AI giải thích và soạn nháp. Mọi yêu cầu đều do người của shop duyệt.</li>
      <li>Đồng ý điều khoản này chưa chia sẻ gì với VPBank. Chủ shop chọn riêng từng mục đích: để VPBank tư vấn dịch vụ thu tiền, hoặc xem xét hạn mức thấu chi, ứng tiền trước. VPBank chỉ nhận số tổng hợp, không nhận mã đơn, hợp đồng phí hay thông tin người mua.</li>
      <li>Mỗi đồng ý chia sẻ có hạn 12 tháng. Chủ shop rút lại bất cứ lúc nào trong Thiết lập. Rút lại không làm mất kết quả đối soát.</li>
      <li>Mọi lần đồng ý và rút lại đều ghi vào nhật ký.</li></ul>`;
  const ROLES = ['owner','accountant'];
  const validEmail = email => email.length <= 254 && /^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?)+$/.test(email);
  // Vietnamese phone number in one form: 0xxxxxxxxx. Empty string when it is not one.
  const phoneOf = value => {
    const digits = String(value || '').replace(/[\s.()-]/g, '').replace(/^(\+?84)(?=\d{9}$)/, '0');
    return /^0\d{9}$/.test(digits) ? digits : '';
  };
  let inMemory;
  function normalize(value, allowMissingContact = false) {
    if (!value || typeof value !== 'object') return null;
    const companyName = typeof value.companyName === 'string' ? value.companyName.trim() : '';
    const fullName = typeof value.fullName === 'string' ? value.fullName.trim() : '';
    const email = typeof value.email === 'string' ? value.email.trim() : '';
    if (!companyName || companyName.length > 120 || !fullName || fullName.length > 100 || !ROLES.includes(value.role)) return null;
    const phone = phoneOf(value.phone);
    if (email ? !validEmail(email) : !phone && !allowMissingContact) return null;
    // Only the owner agrees to the shop's terms; staff join by invitation.
    if (value.role !== 'owner') return {companyName, fullName, email, phone, role: value.role};
    const consent = value.consent;
    if (!consent || consent.accepted !== true || consent.version !== CONSENT_VERSION ||
      typeof consent.acceptedAt !== 'string' || !Number.isFinite(Date.parse(consent.acceptedAt))) return null;
    return {companyName, fullName, email, phone, role: value.role, consent: {accepted:true, version:CONSENT_VERSION, acceptedAt:consent.acceptedAt}};
  }
  function getProfile(allowMissingContact = false) {
    if (inMemory !== undefined) return inMemory;
    try { return normalize(JSON.parse(sessionStorage.getItem(KEY)), allowMissingContact); } catch { return null; }
  }
  function clearProfile() {
    inMemory = null;
    try { sessionStorage.removeItem(KEY); } catch {}
  }
  function saveProfile(profile) {
    inMemory = profile;
    try { sessionStorage.setItem(KEY, JSON.stringify(profile)); } catch {}
  }
  function mount(opts = {}) {
    if (typeof opts.onComplete !== 'function') throw new TypeError('onComplete is required');
    if (document.getElementById('fms-merchant-onboarding')) return;
    const current = getProfile();
    if (current && !opts.force) { opts.onComplete(current); return null; }

    const host = document.createElement('div');
    host.id = 'fms-merchant-onboarding';
    host.style.cssText = 'position:fixed;inset:0;z-index:2147483000;overflow:auto;background:#f4f6f5;';
    const shadow = host.attachShadow({mode:'open'});
    shadow.innerHTML = `
      <style>
        :host {font-family:"Be Vietnam Pro",system-ui,sans-serif;color:#202724;line-height:1.5}
        * {box-sizing:border-box}
        .screen {min-height:100%;min-height:100dvh;display:flex;flex-direction:column;background:var(--mint,#f4f6f5)}
        .bar {background:#fff;border-bottom:1px solid #e4eae7;padding:0 32px;min-height:68px;display:flex;align-items:center;justify-content:space-between;gap:12px}
        .brand {display:flex;align-items:center;gap:10px;color:#126d42;font-size:15px;font-weight:750}
        .brand-icon {width:32px;height:32px;border:2px solid #078347;border-radius:50%;display:grid;place-items:center;font-size:20px;font-weight:800;line-height:1}
        .demo {color:#68726d;font-size:12px}
        .content {width:min(100%, 620px);margin:0 auto;padding:24px}
        .progress {display:flex;justify-content:space-between;gap:8px;font-size:14px;margin-bottom:8px}
        .progress span {color:#5d656e}
        .track {height:6px;border-radius:3px;background:linear-gradient(to right,#007a37 33.333%,#e6e9ed 33.333%);margin-bottom:20px}
        .heading {margin-bottom:18px;padding:16px 22px;border-radius:16px;color:#fff;background:var(--band,#07543c)}
        h1 {font-size:29px;line-height:1.25;letter-spacing:-.6px;margin:0 0 8px;font-weight:700;outline:none}
        .subtitle {font-size:14px;margin:0;color:#deefe7}
        .card {background:#fff;padding:22px 26px;border:1px solid #e2e8e4;border-radius:16px;box-shadow:0 6px 24px rgba(25,55,35,.035)}
        h2 {font-size:17px;font-weight:700;margin:0 0 16px}
        label.field {display:block;font-size:14px;font-weight:600;margin:0 0 16px}
        .required {color:#27774c}
        .input {margin-top:8px;display:block;width:100%;height:48px;padding:0 14px;border:1px solid #cfd9d3;border-radius:9px;font:inherit;font-size:15px;font-weight:400;color:#202724;background:#fff;outline:none}
        .input::placeholder {color:#8b9690}
        .input:focus {border-color:#087d47;box-shadow:0 0 0 3px #e0f2e7}
        .cardhead {display:flex;align-items:center;justify-content:space-between;gap:4px 12px;flex-wrap:wrap;margin-bottom:10px}
        .cardhead h2 {margin:0}
        .text {border:0;background:none;padding:6px 0;font:inherit;font-size:14px;font-weight:600;color:#08783f;cursor:pointer}
        .text:hover {text-decoration:underline}
        .text:focus-visible {outline:3px solid #91d9ad;border-radius:6px}
        .consent .text {padding:0;font-size:inherit;line-height:inherit;text-align:left}
        .terms {margin:0 0 14px;padding:12px 16px;border:1px solid #e2e8e4;border-radius:10px;background:#fff;font-size:13px;color:#38473f}
        .terms ul {margin:0 0 10px;padding-left:18px}.terms li {margin-bottom:6px}.terms .note {margin:0}
        .hint {font-size:13px;color:#66736c;margin:0}
        .error {font-size:13px;color:#ae2727;min-height:0;margin:12px 0 0}
        .error:empty {display:none}
        .footer {margin-top:18px}
        .consent {display:flex;align-items:flex-start;gap:10px;margin:0 0 12px;font-size:13px;line-height:1.6;cursor:pointer;color:#38473f}
        .consent input {appearance:auto;accent-color:#08783f;width:20px;height:20px;margin:2px 0 0;flex-shrink:0;cursor:pointer}
        .consent strong {color:#08783f;font-weight:680}
        .note {font-size:11px;color:#68726d;text-align:left;margin:0 0 14px;line-height:1.5}
        .feedback {position:fixed;right:16px;bottom:16px;z-index:2;display:flex;align-items:center;min-height:44px;padding:8px 16px;border:0;border-radius:22px;background:#23272c;color:#fff;font:inherit;font-size:14px;font-weight:600;box-shadow:0 4px 14px rgba(0,0,0,.18);cursor:pointer}
        .continue {border:0;width:100%;background:#08783f;color:white;font:inherit;font-size:16px;font-weight:720;min-height:49px;border-radius:10px;cursor:pointer;box-shadow:0 4px 10px rgba(8,120,63,.12)}
        .continue:hover {background:#056435}
        .continue:focus-visible {outline:3px solid #91d9ad;outline-offset:3px}
        .continue:disabled {opacity:.48;cursor:not-allowed}
        @media(max-height:900px) and (min-width:601px){
          .bar {min-height:56px}
          .content {padding-block:12px}
          .card {padding-block:16px}
          .track,h2,label.field,.heading {margin-bottom:8px}
          .input {height:44px;margin-top:6px}
          .footer {margin-top:14px}
        }
        @media(max-width:600px){
          .bar {padding:0 16px;min-height:54px}
          .brand {font-size:14px}.brand-icon {width:28px;height:28px;font-size:17px}
          .content {padding:12px 16px 0;flex:1}
          .progress {font-size:12px}
          .input {font-size:16px;height:44px;margin-top:6px}
          h1 {font-size:22px;margin-bottom:4px}
          .heading {padding:12px 16px;border-radius:12px}
          .track,.heading,h2,label.field {margin-bottom:8px}
          .card {padding:12px 16px;border-radius:12px}
          .footer,.action {margin:0 -16px;background:#fff;padding:12px 16px 0}
          .footer {border-top:1px solid #e2e8e4;margin-top:12px}
          .consent {margin-bottom:8px;line-height:1.5}
          .action {position:sticky;bottom:0;padding-bottom:calc(14px + env(safe-area-inset-bottom,0px))}
          .note {margin:0}
          input {scroll-margin-bottom:90px}
          .demo {font-size:11px}
        }
        @media(max-width:350px){.progress{font-size:11px}}
      </style>
      <div class="screen" role="dialog" aria-modal="true" aria-labelledby="title">
        <header class="bar">
          <span class="brand"><span class="brand-icon" aria-hidden="true">✓</span> Đối soát doanh thu</span>
          <span class="demo">Bản demo</span>
        </header>
        <main class="content">
          <div class="progress"><b>Thiết lập cửa hàng</b><span>Bước 1/3: Hồ sơ</span></div>
          <div class="track" role="progressbar" aria-label="Tiến độ thiết lập" aria-valuemin="0" aria-valuemax="3" aria-valuenow="1"></div>
          <section class="heading"><h1 id="title">Thiết lập hồ sơ</h1><p class="subtitle">Nhập thông tin để bắt đầu quản lý và đối soát doanh thu.</p></section>
          <form id="profile-form">
            <section class="card">
              <div class="cardhead"><h2>Thông tin kinh doanh</h2><button type="button" class="text" id="sample">Điền thông tin mẫu</button></div>
              <label class="field">Tên công ty / cửa hàng <span class="required" aria-hidden="true">*</span>
                <input class="input" id="companyName" name="companyName" placeholder="Ví dụ: Organic Góc Bếp" autocomplete="organization" maxlength="120" required>
              </label>
              <label class="field">Họ và tên <span class="required" aria-hidden="true">*</span>
                <input class="input" id="fullName" name="fullName" placeholder="Nhập họ và tên của bạn" autocomplete="name" maxlength="100" required>
              </label>
              <label class="field">Số điện thoại <span class="required" aria-hidden="true">*</span>
                <input class="input" id="phone" name="phone" type="tel" inputmode="tel" placeholder="Ví dụ: 0912 345 678" autocomplete="tel" maxlength="20" required>
              </label>
              <p class="hint">Bạn là chủ shop. Kế toán, nhân viên được mời sau ở mục Thiết lập.</p>
              <p class="error" role="alert" id="error"></p>
            </section>
            <footer class="footer">
              <label class="consent"><input id="consent" type="checkbox" name="consent" required><span>Tôi đồng ý với <button type="button" class="text" id="readTerms" aria-expanded="false" aria-controls="terms">Điều khoản sử dụng và Chính sách bảo mật</button>.</span></label>
              <div class="terms" id="terms" hidden>${TERMS}<p class="note">Bản minh họa, chưa phải văn bản chính thức của VPBank.</p></div>
            </footer>
            <div class="action"><button id="submit" type="submit" class="continue" disabled>Tiếp tục</button></div>
          </form>
        </main>
      </div>`;
    const form = shadow.querySelector('form');
    const error = shadow.querySelector('#error');
    const submit = shadow.querySelector('#submit');
    if (typeof opts.onFeedback === 'function') {
      const fb = document.createElement('button');
      fb.type = 'button'; fb.className = 'feedback'; fb.textContent = 'Góp ý';
      fb.addEventListener('click', () => opts.onFeedback());
      shadow.querySelector('.screen').append(fb);
    }
    const consentInput = shadow.querySelector('#consent');
    shadow.querySelector('#readTerms').addEventListener('click', event => {
      const box = shadow.querySelector('#terms');
      box.hidden = !box.hidden;
      event.currentTarget.setAttribute('aria-expanded', String(!box.hidden));
    });
    // Same shop and owner as the demo data. The terms are left for the user to accept.
    shadow.querySelector('#sample').addEventListener('click', () => {
      form.elements.companyName.value = 'Organic Góc Bếp';
      form.elements.fullName.value = 'Hoàng Nam';
      form.elements.phone.value = '0912 345 678';
      error.textContent = '';
      consentInput.focus();
    });
    let submitting = false;
    consentInput.addEventListener('change', () => {submit.disabled = submitting || !consentInput.checked;});
    const priorFocus = document.activeElement;
    const bodyOverflow = document.body.style.overflow;
    const hidden = Array.from(document.body.children).filter(el => !['SCRIPT','STYLE','LINK'].includes(el.tagName)).map(el => ({el, inert:el.inert}));
    hidden.forEach(({el}) => { el.inert = true; });
    document.body.style.overflow = 'hidden';
    document.body.append(host);

    const initial = normalize(opts.initialProfile) || current || getProfile(true);
    if (initial) {
      form.elements.companyName.value = initial.companyName;
      form.elements.fullName.value = initial.fullName;
      form.elements.phone.value = initial.phone;
    }
    function unmount() {
      host.remove();
      document.body.style.overflow = bodyOverflow;
      hidden.forEach(({el,inert}) => { el.inert = inert; });
      if (priorFocus && priorFocus.isConnected) priorFocus.focus({preventScroll:true});
    }
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (submitting) return;
      error.textContent = '';
      const data = new FormData(form);
      if (!consentInput.checked) {error.textContent = 'Vui lòng đồng ý với các điều khoản để tiếp tục.';return;}
      const phone = phoneOf(data.get('phone'));
      if (!phone) {
        error.textContent = 'Vui lòng nhập số điện thoại 10 số.';
        form.elements.phone.focus();
        return;
      }
      const profile = normalize({companyName:data.get('companyName'),fullName:data.get('fullName'),phone,role:'owner',consent:{accepted:true,version:CONSENT_VERSION,acceptedAt:new Date().toISOString()}});
      if (!profile) {
        error.textContent = 'Vui lòng nhập đầy đủ thông tin.';
        const empty = [...form.querySelectorAll('.input')].find(el => !el.value.trim());
        if (empty) empty.focus();
        return;
      }
      submitting = true; consentInput.disabled = true; submit.disabled = true;
      submit.textContent = 'Đang thiết lập…';
      try {
        try { sessionStorage.removeItem("fms.view"); } catch {} // a new profile starts with its own role
        // the next setup step always follows, even when someone else has already finished setup for this shared shop; a link to one order is kept
        if (!location.hash.startsWith('#/don/')) history.replaceState(null, '', '#/bat-dau'); // no extra Back step
        await opts.onComplete(profile);
        saveProfile(profile);
        unmount();
      } catch {
        error.textContent = 'Chưa thể hoàn tất. Vui lòng thử lại.';
        submitting = false; consentInput.disabled = false; submit.disabled = !consentInput.checked; submit.textContent = 'Tiếp tục';
      }
    });
    const title = shadow.querySelector('#title');
    title.tabIndex = -1;
    title.focus({preventScroll:true});
    return {unmount, host};
  }
  window.FMSOnboarding = Object.freeze({mount,getProfile,clearProfile,TERMS});
})();
