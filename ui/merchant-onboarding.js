/* Full Moon Squad — merchant profile onboarding (dependency-free).
   Demo identity only: selecting a role must not grant real authorization. */
(function () {
  'use strict';
  const KEY = 'fms.demoMerchantProfile.v1';
  const CONSENT_VERSION = 'demo-draft-v1';
  const ROLES = ['owner','accountant'];
  const validEmail = email => email.length <= 254 && /^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?)+$/.test(email);
  let inMemory;
  function normalize(value, allowMissingEmail = false) {
    if (!value || typeof value !== 'object') return null;
    const companyName = typeof value.companyName === 'string' ? value.companyName.trim() : '';
    const fullName = typeof value.fullName === 'string' ? value.fullName.trim() : '';
    const email = typeof value.email === 'string' ? value.email.trim() : '';
    if (!companyName || companyName.length > 120 || !fullName || fullName.length > 100 || !ROLES.includes(value.role)) return null;
    if (!validEmail(email) && !(allowMissingEmail && !email)) return null;
    const consent = value.consent;
    if (!consent || consent.accepted !== true || consent.version !== CONSENT_VERSION ||
      typeof consent.acceptedAt !== 'string' || !Number.isFinite(Date.parse(consent.acceptedAt))) return null;
    return {companyName, fullName, email, role: value.role, consent: {accepted:true, version:CONSENT_VERSION, acceptedAt:consent.acceptedAt}};
  }
  function getProfile(allowMissingEmail = false) {
    if (inMemory !== undefined) return inMemory;
    try { return normalize(JSON.parse(sessionStorage.getItem(KEY)), allowMissingEmail); } catch { return null; }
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
        .screen {min-height:100%;min-height:100dvh;display:flex;flex-direction:column;background:#f4f6f5}
        .bar {background:#fff;border-bottom:1px solid #e4eae7;padding:0 32px;min-height:68px;display:flex;align-items:center;justify-content:space-between;gap:12px}
        .brand {display:flex;align-items:center;gap:10px;color:#126d42;font-size:15px;font-weight:750}
        .brand-icon {width:32px;height:32px;border:2px solid #078347;border-radius:50%;display:grid;place-items:center;font-size:20px;font-weight:800;line-height:1}
        .demo {color:#68726d;font-size:12px}
        .content {width:min(100%, 620px);margin:0 auto;padding:24px}
        .progress {display:flex;justify-content:space-between;gap:8px;font-size:14px;margin-bottom:8px}
        .progress span {color:#5d656e}
        .track {height:6px;border-radius:3px;background:linear-gradient(to right,#007a37 33.333%,#e6e9ed 33.333%);margin-bottom:20px}
        .heading {margin-bottom:18px}
        h1 {font-size:29px;line-height:1.25;letter-spacing:-.6px;margin:0 0 8px;font-weight:700;outline:none}
        .subtitle {font-size:14px;margin:0;color:#66736c}
        .card {background:#fff;padding:22px 26px;border:1px solid #e2e8e4;border-radius:16px;box-shadow:0 6px 24px rgba(25,55,35,.035)}
        h2 {font-size:17px;font-weight:700;margin:0 0 16px}
        label.field {display:block;font-size:14px;font-weight:600;margin:0 0 16px}
        .required {color:#27774c}
        .input {margin-top:8px;display:block;width:100%;height:48px;padding:0 14px;border:1px solid #cfd9d3;border-radius:9px;font:inherit;font-size:15px;font-weight:400;color:#202724;background:#fff;outline:none}
        .input::placeholder {color:#8b9690}
        .input:focus {border-color:#087d47;box-shadow:0 0 0 3px #e0f2e7}
        fieldset {border:0;margin:4px 0 0;padding:0;min-width:0}
        legend {font-size:14px;font-weight:650;padding:0;margin-bottom:10px}
        .choices {display:grid;grid-template-columns:1fr 1fr;gap:12px}
        .choice {position:relative;display:flex;align-items:center;gap:10px;padding:13px;border:1px solid #dce5df;border-radius:10px;cursor:pointer;min-height:78px;background:#fff}
        .choice:has(input:checked) {background:#eff9f2;border-color:#087d47;box-shadow:0 0 0 1px #087d47}
        .choice:has(input:focus-visible) {outline:3px solid #91d9ad;outline-offset:2px}
        .choice input {accent-color:#087d47;flex-shrink:0;width:18px;height:18px;margin:0}
        .choice .name {font-size:14px;font-weight:680;display:block}
        .choice .desc {font-size:12px;color:#65766d;display:block;line-height:1.35;margin-top:4px}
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
          .choice {min-height:64px;padding:10px}
          .footer {margin-top:14px}
        }
        @media(max-width:600px){
          .bar {padding:0 16px;min-height:54px}
          .brand {font-size:14px}.brand-icon {width:28px;height:28px;font-size:17px}
          .content {padding:12px 16px 0;flex:1}
          .progress {font-size:12px}
          .input {font-size:16px;height:44px;margin-top:6px}
          h1 {font-size:25px;margin-bottom:6px}
          .track,.heading,h2,label.field {margin-bottom:8px}
          .card {padding:12px 16px;border-radius:12px}
          .choice {min-height:60px;gap:8px;padding:8px}
          .footer,.action {margin:0 -16px;background:#fff;padding:12px 16px 0}
          .footer {border-top:1px solid #e2e8e4;margin-top:12px}
          .consent {margin-bottom:8px;line-height:1.5}
          .action {position:sticky;bottom:0;padding-bottom:calc(14px + env(safe-area-inset-bottom,0px))}
          .note {margin:0}
          input {scroll-margin-bottom:90px}
          .demo {font-size:11px}
        }
        @media(max-width:350px){.choices{grid-template-columns:1fr}.choice{min-height:56px}.progress{font-size:11px}}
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
              <h2>Thông tin kinh doanh</h2>
              <label class="field">Tên công ty / cửa hàng <span class="required" aria-hidden="true">*</span>
                <input class="input" id="companyName" name="companyName" placeholder="Ví dụ: Organic Góc Bếp" autocomplete="organization" maxlength="120" required>
              </label>
              <label class="field">Họ và tên <span class="required" aria-hidden="true">*</span>
                <input class="input" id="fullName" name="fullName" placeholder="Nhập họ và tên của bạn" autocomplete="name" maxlength="100" required>
              </label>
              <label class="field">Email <span class="required" aria-hidden="true">*</span>
                <input class="input" id="email" name="email" type="email" placeholder="Ví dụ: ten@email.com" autocomplete="email" maxlength="254" required>
              </label>
              <fieldset>
                <legend>Vai trò của bạn <span class="required" aria-hidden="true">*</span></legend>
                <div class="choices">
                  <label class="choice"><input type="radio" name="role" value="owner" required><span><span class="name">Chủ shop</span><span class="desc">Quản lý doanh thu</span></span></label>
                  <label class="choice"><input type="radio" name="role" value="accountant" required><span><span class="name">Kế toán</span><span class="desc">Kiểm tra đối soát</span></span></label>
                </div>
              </fieldset>
              <p class="error" role="alert" id="error"></p>
            </section>
            <footer class="footer">
              <label class="consent"><input id="consent" type="checkbox" name="consent" required><span>Tôi đã đọc, hiểu và đồng ý với <strong>Điều khoản sử dụng</strong> và <strong>Chính sách bảo mật của VPBank</strong> đối với dịch vụ đối soát doanh thu, đồng thời đồng ý cho phép xử lý thông tin cần thiết để cung cấp dịch vụ và chia sẻ tổng doanh thu đã xác minh với VPBank (không gồm đơn hàng và thông tin người mua).</span></label>
              <p class="note">Điều khoản minh họa cho bản demo, chưa phải văn bản chính thức của VPBank.</p>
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
      form.elements.email.value = initial.email;
      shadow.querySelector('input[name="role"][value="' + initial.role + '"]').checked = true;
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
      if (!validEmail(data.get('email').trim())) {
        error.textContent = 'Vui lòng nhập địa chỉ email hợp lệ.';
        form.elements.email.focus();
        return;
      }
      const profile = normalize({companyName:data.get('companyName'),fullName:data.get('fullName'),email:data.get('email'),role:data.get('role'),consent:{accepted:true,version:CONSENT_VERSION,acceptedAt:new Date().toISOString()}});
      if (!profile) {
        error.textContent = 'Vui lòng nhập đầy đủ thông tin và chọn vai trò.';
        const empty = [...form.querySelectorAll('.input')].find(el => !el.value.trim());
        if (empty) empty.focus();
        return;
      }
      submitting = true; consentInput.disabled = true; submit.disabled = true;
      submit.textContent = 'Đang thiết lập…';
      try {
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
  window.FMSOnboarding = Object.freeze({mount,getProfile,clearProfile});
})();
