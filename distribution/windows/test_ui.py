"""Exercise the desktop UI with no real data, server, or database."""
import desktop as d, os,sys
from playwright.sync_api import sync_playwright
from gestures import Triple
from pathlib import Path
x=Triple()
assert not x.click(1,0,0,0) and not x.click(1,4,0,.15) and x.click(1,1,2,.25)
assert not x.click(1,0,0,.3) and not x.click(2,0,0,.4) and not x.click(1,0,0,.5)
with sync_playwright() as pw:
    ctx,tab=d.display(pw,True)
    errors=[]
    tab.on('pageerror',lambda e:errors.append(str(e)))
    tab.click('#lang');assert tab.inner_text('#analyze')=='Analyze'
    tab.click('#sql')
    tab.click('#connect');assert tab.is_visible('#credentials')
    d.send(proposal=dict(source='Sample',counts={'records':1},pending=0,decisions=[],fields=[dict(id='records/title',sql='title',table='records',enabled=True,type='TEXT',description='Title')],rules=[dict(id='trim',label='Trim',enabled=True)]))
    tab.wait_for_selector('#add',timeout=5000)
    tab.click('#add');tab.locator('#rows button').first.click()
    assert tab.locator('#rows .entry').count()==2
    tab.click('#fieldOK');tab.click('#ruleOK')
    assert tab.is_enabled('#preview') and not tab.is_enabled('#commit')
    tab.click('#add');assert not tab.is_enabled('#preview')
    tab.click('#web');tab.fill('#url','https://example.org');tab.click('#analyze')
    assert d.tasks.get(timeout=1)['url']=='https://example.org'
    assert not errors,errors
    ctx.close()
print('PASS · isolated UI, language, triple trigger, add, confirm, invalidate, preview gate')
