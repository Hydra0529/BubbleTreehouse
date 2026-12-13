'use strict';
const data = window.BT_EVIDENCE;
let screenIndex = 0;
const screenTabs = document.getElementById('screen-tabs');
const caseTabs = document.getElementById('case-tabs');
function showScreen(index, focus = false) {
  screenIndex = (index + data.screens.length) % data.screens.length;
  const current = data.screens[screenIndex];
  const image = document.getElementById('screen');
  image.src = 'assets/' + current.file;
  image.alt = current.title + '：' + current.caption;
  document.getElementById('screen-caption').textContent = current.caption;
  document.getElementById('screen-counter').textContent = (screenIndex + 1) + ' / ' + data.screens.length;
  [...screenTabs.children].forEach((button, i) => {
    button.setAttribute('aria-selected', String(i === screenIndex));
    button.tabIndex = i === screenIndex ? 0 : -1;
    if (focus && i === screenIndex) button.focus();
  });
}
data.screens.forEach((screen, i) => {
  const button = document.createElement('button');
  button.type = 'button'; button.setAttribute('role', 'tab');
  const number = document.createElement('span'); number.textContent = String(i + 1).padStart(2, '0');
  button.append(number, document.createTextNode(screen.title));
  button.addEventListener('click', () => showScreen(i));
  button.addEventListener('keydown', event => {
    if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
      event.preventDefault();
      showScreen(event.key === 'Home' ? 0 : event.key === 'End' ? data.screens.length - 1 : screenIndex + (event.key === 'ArrowRight' ? 1 : -1), true);
    }
  });
  screenTabs.append(button);
});
document.getElementById('previous').addEventListener('click', () => showScreen(screenIndex - 1));
document.getElementById('next').addEventListener('click', () => showScreen(screenIndex + 1));
function showCase(index) {
  const item = data.cases[index];
  document.getElementById('case-question').textContent = item.question;
  document.getElementById('case-before').textContent = item.before;
  document.getElementById('case-after').textContent = item.after;
  document.getElementById('case-note').textContent = item.beforeNote;
  document.getElementById('case-source').textContent = '实际后端结果 · ' + ({memory: '会话事实回答', safety: '安全优先路由', privacy: '隐私边界说明'}[item.source] || item.source);
  [...caseTabs.children].forEach((button, i) => button.setAttribute('aria-selected', String(i === index)));
}
data.cases.forEach((item, i) => {
  const button = document.createElement('button');
  button.type = 'button'; button.setAttribute('role', 'tab'); button.textContent = item.title;
  button.addEventListener('click', () => showCase(i)); caseTabs.append(button);
});
if (data.repository) {
  const link = document.getElementById('repo-link');
  link.href = 'https://github.com/' + data.repository; link.textContent = '阅读 GitHub 源码 ↗';
  document.getElementById('publish-status').textContent = '静态项目导览 · 原始记录日期 ' + data.date;
}
showScreen(0); showCase(0);
