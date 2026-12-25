from playwright.sync_api import sync_playwright
from pathlib import Path
import re
with sync_playwright() as pw:
 b=pw.chromium.launch(channel='chrome',args=['--no-sandbox'])
 page=b.new_page(locale='zh-CN',viewport={'width':360,'height':800})
 page.on('pageerror',lambda e: print(e))
 page.add_init_script("""window.ksu={exec(cmd,o,cb){window[cb](0,({status:'1 1 1 0',sample:'270 99 10450 500 4095',ram:'8 60 100 zram -',info:'manual 1',audit:'Ожидание cpu за 10 с · 10%'})[cmd.split(' ').pop()]||'','')}}""")
 page.goto(Path('m72/webroot/index.html').resolve().as_uri())
 for code in ('zh','en','ru','zh'):
  if page.locator('html').get_attribute('lang').split('-')[0]!=code:
   page.select_option('#lang',code)
   page.wait_for_function("document.documentElement.lang.startsWith('"+code+"')")
  page.wait_for_function("document.querySelector('#ramtext').textContent.includes('100')")
  page.click('#audit')
  print(code,page.inner_text('h1'),page.inner_text('#ramtext'),page.inner_text('#metrics'))
  assert page.evaluate('document.documentElement.scrollWidth<=360')
  if code!='ru':
   print(re.findall('[А-Яа-я]+',page.inner_text('body')))
   assert not re.search('[А-Яа-я]',page.inner_text('body').replace('Русский',''))
 b.close()
