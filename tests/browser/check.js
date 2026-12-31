async ({course, number, count, previous, next, width}) => {
  const issues = [];
  const check = (ok, message) => { if (!ok) issues.push(message); };
  const all = selector => [...document.querySelectorAll(selector)];
  const one = selector => document.querySelector(selector);
  const path = selector => one(selector)?.pathname;
  const click = selector => one(selector)?.click();
  await document.fonts.ready;
  check(all('h1').length === 1, 'Missing or duplicate title');
  check(document.styleSheets.length > 0, 'Styles unavailable');
  const fit = () => check(document.documentElement.scrollWidth <= width + 1, 'Page overflow');
  fit();
  if (course === 'rights') {
    check(path('.portal-link') === '/index.html', 'Policy return link');
    check(all('[data-track]').length === 5, 'Policy scope');
    check(one('#permissions'), 'Permission instructions');
    return issues;
  }
  const credit = one('[data-author-credit]');
  check(all('[data-author-credit]').length === 1 &&
        credit?.textContent === 'Author and Maintainer — Surendra Samant' &&
        credit.offsetHeight > 0 && getComputedStyle(credit).visibility === 'visible',
        'Missing, duplicate or hidden author credit');
  check(path('a[data-rights]') === '/copyright.html' && one('a[data-rights]').offsetWidth, 'Copyright link');
  if (!course) {
    check(all('.cards article').length === 5, 'Card count');
    for (const name of ['kubernetes','openshift','gitops','python','infrastructure-as-code'])
      check(path('#'+name+' .go') === '/'+name+'/', 'Course link '+name);
    click('button[aria-label="List view"]');
    check(one('.cards.list'), 'List view');
    click('button[aria-label="Grid view"]');
    check(!one('.cards.list'), 'Grid view');
    click('a[href="#validation"]');
    check(one('#validation').open, 'Validation panel');
    fit();
    one('#validation').open = false;
  } else if (!number) {
    check(path('.back') === '/index.html', 'Portal link');
    const input = one('#controls input'), select = one('#controls select');
    check(input.offsetWidth && select.offsetWidth, 'Hidden controls');
    const search = value => {
      input.value = value;
      input.dispatchEvent(new Event('input'));
      return all('[data-lesson]:not([hidden])');
    };
    const matches = search(String(count));
    check(matches.length === 1 && matches[0].querySelector('a').pathname === next, 'Numeric filter');
    check(search('no-such-lesson-xyz').length === 0, 'Empty search');
    select.selectedIndex = 2;
    select.dispatchEvent(new Event('change'));
    check(location.hash === '#'+select.options[2].value, 'Section jump');
    check(!input.value && all('[data-lesson]:not([hidden])').length === count, 'Reset filter');
    check(all('.jumps a').length === 3, 'Learning path');
    click('.heading a');
    check(one('#guide').open, 'Course guide');
    fit();
    one('#guide').open = false;
  } else {
    check(one('.banner h1')?.textContent.includes(number), 'Chapter heading');
    check(path('.home') === '/index.html' && path('.mast a:nth-child(2)') === '/'+course+'/index.html', 'Home links');
    check(path('.banner nav a:nth-child(2)') === '/'+course+'/index.html', 'Breadcrumb');
    for (const selector of ['.steps','.bottom']) {
      const paths = all(selector+' a').map(a=>a.pathname);
      check(JSON.stringify(paths) === JSON.stringify([previous,'/'+course+'/index.html',next].filter(Boolean)), selector+' sequence');
    }
    const toc = one('.layout > aside details');
    check(toc && toc.querySelector('summary').offsetWidth, 'Section navigation');
    toc.open = true;
    fit();
    toc.open = width > 820;
    const buttons = all('.codebar button');
    check(buttons.length === all('pre').length, 'Code controls');
    for (const btn of buttons) {
      const pre = btn.closest('.snippet').querySelector('pre');
      window.copiedText = null;
      btn.click();
      check(window.copiedText === pre.textContent, 'Clipboard text mismatch');
      check(btn.offsetWidth && pre.clientWidth && pre.tabIndex === 0, 'Inaccessible snippet');
    }
    if (buttons.length) {
      window.rejectCopy = true;
      buttons[0].click();
      await Promise.resolve();
      check(buttons[0].textContent.includes('Selected') && getSelection().rangeCount, 'Selection fallback');
      getSelection().removeAllRanges();
      window.rejectCopy = false;
    }
    for (const table of all('table')) {
      const box = table.closest('.tablebox');
      check(box && box.clientWidth && box.tabIndex === 0 && getComputedStyle(box).overflowX === 'auto', 'Table container');
      if (box && box.scrollWidth > box.clientWidth + 2) {
        box.scrollLeft = 20;
        check(box.scrollLeft > 0, 'Table cannot scroll');
        box.scrollLeft = 0;
      }
    }
    for (const img of all('img')) check(img.naturalWidth && img.clientWidth, 'Diagram '+img.src);
  }
  return [...new Set(issues)];
}
