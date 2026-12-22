/* Full Moon Squad — merchant profile onboarding (dependency-free).
   Demo identity only: the profile's role must not grant real authorization. */
(function () {
  'use strict';
  const KEY = 'fms.demoMerchantProfile.v1';
  const CONSENT_VERSION = 'demo-draft-v1';
  const ACCOUNTS = 'fms.demoAccounts.v1';
  const ROLES = ['owner','accountant'];
  const validEmail = email => email.length <= 254 && /^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?)+$/.test(email);
  // Vietnamese phone number in one form: 0xxxxxxxxx. Empty string when it is not one.
  const phoneOf = value => {
    const digits = String(value || '').replace(/[\s.()-]/g, '').replace(/^(\+?84)(?=\d{9}$)/, '0');
    return /^0\d{9}$/.test(digits) ? digits : '';
  };
  // Registration asks for a phone number; staff may also be invited, and sign in, by email.
  const contactOf = value => {
    const text = String(value || '').trim(), phone = phoneOf(text);
    return {phone, email: !phone && validEmail(text) ? text : ''};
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
  // Accounts known in this browser tab, so signing out and in again does not mean registering again. No password is kept.
  let accounts;
  function known() {
    if (!accounts) { try { accounts = JSON.parse(sessionStorage.getItem(ACCOUNTS)); } catch {} }
    return accounts = Array.isArray(accounts) ? accounts.map(a => normalize(a)).filter(Boolean) : [];
  }
  const same = (a, b) => (!!a.phone && a.phone === b.phone) || (!!a.email && a.email.toLowerCase() === b.email.toLowerCase());
  function remember(profile) {
    accounts = [profile, ...known().filter(a => !same(a, profile))];
    try { sessionStorage.setItem(ACCOUNTS, JSON.stringify(accounts)); } catch {}
  }
  function login(contact) {
    const profile = known().find(a => same(a, contactOf(contact)));
    if (profile) saveProfile(profile);
    return profile || null;
  }
  function addStaff({companyName, fullName, contact, role}) {
    const profile = normalize({companyName, fullName, role, ...contactOf(contact)});
    if (profile && profile.role !== 'owner' && !known().some(a => same(a, profile))) remember(profile);
  }
  function clearProfile(all) {
    inMemory = null;
    try { sessionStorage.removeItem(KEY); } catch {}
    if (all === true) { accounts = []; try { sessionStorage.removeItem(ACCOUNTS); } catch {} }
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
        .auth .bar,.auth .content.steps,.screen:not(.auth) .content.sign {display:none}
        .content.sign {width:min(100%,472px);padding:64px 16px 24px}
        .sign .card {padding:32px}
        .sign .brand {justify-content:center;font-size:17px;margin-bottom:20px}
        .sign h1 {font-size:24px;text-align:center;margin-bottom:24px}
        .sign[data-view=login] [data-for=register],.sign[data-view=register] [data-for=login] {display:none}
        .sign label.field {margin-bottom:18px}
        .cardhead {display:flex;align-items:center;justify-content:space-between;gap:4px 12px;flex-wrap:wrap;margin-bottom:10px}
        .cardhead h2 {margin:0}
        .sign .error {margin:0 0 14px}
        .sign .hint {margin:-8px 0 16px}
        .pw {position:relative;display:block}
        .pw .input {padding-right:52px}
        .eye {position:absolute;right:2px;top:2px;width:44px;height:44px;display:grid;place-items:center;border:0;background:none;color:#68726d;cursor:pointer}
        .eye[aria-pressed=true] .slash {display:none}
        .text {border:0;background:none;padding:6px 0;font:inherit;font-size:14px;font-weight:600;color:#08783f;cursor:pointer}
        .text:hover {text-decoration:underline}
        .text:focus-visible,.eye:focus-visible {outline:3px solid #91d9ad;border-radius:6px}
        .forgot {display:block;margin:-10px 0 12px auto}
        .other {text-align:center;font-size:14px;color:#4d5b54;margin:18px 0 0}
        .small {text-align:center;font-size:12px;color:#68726d;margin:16px 0 0}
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
          h1 {font-size:25px;margin-bottom:6px}
          .track,.heading,h2,label.field {margin-bottom:8px}
          .card {padding:12px 16px;border-radius:12px}
          .content.sign {padding-top:28px}.sign .card {padding:24px 18px}.sign h1 {font-size:22px;margin-bottom:18px}.sign label.field {margin-bottom:16px}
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
      <div class="screen" role="dialog" aria-modal="true">
        <header class="bar">
          <span class="brand"><span class="brand-icon" aria-hidden="true">✓</span> Đối soát doanh thu</span>
          <span class="demo">Bản demo</span>
        </header>
        <main class="content sign">
          <section class="card">
            <span class="brand"><span class="brand-icon" aria-hidden="true">✓</span> Đối soát doanh thu</span>
            <form id="login" data-for="login" novalidate>
              <h1 tabindex="-1">Đăng nhập</h1>
              <label class="field">Số điện thoại hoặc email
                <input class="input" name="contact" placeholder="Nhập số điện thoại hoặc email" autocomplete="username" maxlength="254">
              </label>
              <label class="field">Mật khẩu
                <span class="pw"><input class="input" name="password" type="password" placeholder="Nhập mật khẩu" autocomplete="current-password" maxlength="128"><button type="button" class="eye" aria-label="Hiện mật khẩu" aria-pressed="false"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M2.5 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z"/><circle cx="12" cy="12" r="3"/><path class="slash" d="M4 4l16 16"/></svg></button></span>
              </label>
              <button type="button" class="text forgot">Quên mật khẩu?</button>
              <p class="error" role="alert"></p>
              <button type="submit" class="continue">Đăng nhập</button>
              <p class="other">Chưa có tài khoản? <button type="button" class="text" data-to="register">Đăng ký</button></p>
            </form>
            <form id="register" data-for="register" novalidate>
              <h1 tabindex="-1">Đăng ký</h1>
              <label class="field">Số điện thoại
                <input class="input" name="phone" type="tel" inputmode="tel" placeholder="Nhập số điện thoại" autocomplete="tel" maxlength="20">
              </label>
              <label class="field">Mật khẩu
                <span class="pw"><input class="input" name="password" type="password" placeholder="Nhập mật khẩu" autocomplete="new-password" maxlength="128"><button type="button" class="eye" aria-label="Hiện mật khẩu" aria-pressed="false"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M2.5 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z"/><circle cx="12" cy="12" r="3"/><path class="slash" d="M4 4l16 16"/></svg></button></span>
              </label>
              <p class="hint">Ít nhất 8 ký tự, có chữ và số.</p>
              <p class="error" role="alert"></p>
              <button type="submit" class="continue">Đăng ký</button>
              <p class="other">Đã có tài khoản? <button type="button" class="text" data-to="login">Đăng nhập</button></p>
            </form>
          </section>
          <p class="small">Bản demo không lưu và không kiểm tra mật khẩu.</p>
        </main>
        <main class="content steps">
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
              <p class="hint">Bạn là chủ shop. Kế toán, nhân viên được mời sau ở mục Hệ thống.</p>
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
    const form = shadow.querySelector('#profile-form');
    const error = shadow.querySelector('#error');
    const submit = shadow.querySelector('#submit');
    if (typeof opts.onFeedback === 'function') {
      const fb = document.createElement('button');
      fb.type = 'button'; fb.className = 'feedback'; fb.textContent = 'Góp ý';
      fb.addEventListener('click', () => opts.onFeedback());
      shadow.querySelector('.screen').append(fb);
    }
    const consentInput = shadow.querySelector('#consent');
    // Same shop and owner as the demo data. The terms are left for the user to accept.
    shadow.querySelector('#sample').addEventListener('click', () => {
      form.elements.companyName.value = 'Organic Góc Bếp';
      form.elements.fullName.value = 'Hoàng Nam';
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
    }
    function unmount() {
      host.remove();
      document.body.style.overflow = bodyOverflow;
      hidden.forEach(({el,inert}) => { el.inert = inert; });
      if (priorFocus && priorFocus.isConnected) priorFocus.focus({preventScroll:true});
    }
    // Three views: sign in, register (phone and password), then the shop profile, which is step 1 of the setup.
    const screen = shadow.querySelector('.screen'), sign = shadow.querySelector('.sign');
    let phone = opts.initialProfile ? opts.initialProfile.phone : '';
    function show(view) {
      const auth = view !== 'profile';
      screen.classList.toggle('auth', auth);
      if (auth) sign.dataset.view = view;
      if (!opts.initialProfile) history.replaceState(null, '', view === 'login' ? '#/dang-nhap' : '#/bat-dau');
      const heading = auth ? sign.querySelector('#' + view + ' h1') : shadow.querySelector('#title');
      screen.setAttribute('aria-label', heading.textContent);
      heading.focus({preventScroll:true});
      host.scrollTop = 0;
    }
    const fail = (view, name, text) => {
      view.querySelector('.error').textContent = text;
      if (name) view.elements[name].focus();
    };
    sign.addEventListener('click', event => {
      const to = event.target.closest('[data-to]'), eye = event.target.closest('.eye');
      if (to) show(to.dataset.to);
      if (eye) {
        const on = eye.getAttribute('aria-pressed') !== 'true';
        eye.setAttribute('aria-pressed', String(on));
        eye.setAttribute('aria-label', on ? 'Ẩn mật khẩu' : 'Hiện mật khẩu');
        eye.previousElementSibling.type = on ? 'text' : 'password';
      }
      if (event.target.closest('.forgot')) fail(sign.querySelector('#login'), '', 'Bản demo chưa hỗ trợ đặt lại mật khẩu.');
    });
    sign.addEventListener('submit', async event => {
      event.preventDefault();
      const view = event.target, field = name => view.elements[name].value.trim();
      fail(view, '', '');
      if (view.id === 'register') {
        const number = phoneOf(field('phone'));
        if (!number) return fail(view, 'phone', 'Nhập số điện thoại 10 số.');
        if (known().some(a => a.phone === number)) return fail(view, 'phone', 'Số này đã có tài khoản. Hãy đăng nhập.');
        if (!/^(?=.*[a-z])(?=.*\d).{8,}$/i.test(view.elements.password.value)) return fail(view, 'password', 'Mật khẩu cần ít nhất 8 ký tự, có chữ và số.');
        phone = number;
        return show('profile');
      }
      if (!field('contact')) return fail(view, 'contact', 'Nhập số điện thoại hoặc email.');
      if (!view.elements.password.value) return fail(view, 'password', 'Nhập mật khẩu.');
      const profile = login(field('contact'));
      if (!profile) return fail(view, 'contact', 'Chưa có tài khoản với thông tin này.');
      unmount();
      await opts.onComplete(profile, 'login');
    });
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (submitting) return;
      error.textContent = '';
      const data = new FormData(form);
      if (!consentInput.checked) {error.textContent = 'Vui lòng đồng ý với các điều khoản để tiếp tục.';return;}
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
        await opts.onComplete(profile);
        saveProfile(profile);
        remember(profile);
        unmount();
      } catch {
        error.textContent = 'Chưa thể hoàn tất. Vui lòng thử lại.';
        submitting = false; consentInput.disabled = false; submit.disabled = !consentInput.checked; submit.textContent = 'Tiếp tục';
      }
    });
    shadow.querySelector('#title').tabIndex = -1;
    show(opts.initialProfile ? 'profile' : location.hash === '#/dang-nhap' ? 'login' : 'register');
    return {unmount, host};
  }
  window.FMSOnboarding = Object.freeze({mount,getProfile,clearProfile,addStaff});
})();
