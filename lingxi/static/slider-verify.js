(() => {
  'use strict';
  const card = document.querySelector('.slider-card');
  const ticket = card ? card.dataset.ticket : '';
  const iframe = document.getElementById('slider-iframe');
  const msg = document.getElementById('status-msg');

  function setStatus(text, cls) {
    if (!msg) return;
    msg.className = 'status-msg' + (cls ? ' ' + cls : '');
    msg.textContent = text;
  }

  window.addEventListener('message', async (e) => {
    if (e.origin !== location.origin || !e.data) return;
    if (e.data.type === 'login-captcha-size') {
      if (iframe && Number.isFinite(e.data.height) && e.data.height > 50) {
        iframe.style.height = (e.data.height + 20) + 'px';
      }
      return;
    }
    if (e.data.type === 'login-captcha-success') {
      const token = e.data.token;
      setStatus('✔ 滑块验证通过，正在自动登录…', 'info');
      try {
        const resp = await fetch('/api/logins/slider-submit', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ ticket, slider_token: token })
        });
        const result = await resp.json();
        if (resp.ok) {
          setStatus('✔ 登录成功！已加入账号池，本窗口即将关闭…', 'ok');
          setTimeout(() => {
            window.close();
            setStatus('✔ 登录成功！已加入账号池，您可以关闭此网页了。', 'ok');
          }, 1200);
        } else {
          setStatus('❌ ' + (result.error || '登录失败，请重试'), 'err');
        }
      } catch (err) {
        setStatus('❌ 网络请求失败：' + err.message, 'err');
      }
    }
  });
})();
