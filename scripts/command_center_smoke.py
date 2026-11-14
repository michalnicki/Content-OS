"""Rendered Slice G acceptance using a disposable preview tenant and real Content Run APIs."""
from __future__ import annotations
import json
import subprocess
import sys

from playwright.sync_api import expect


def seed(env, code):
    assert env.get('CONTENT_OS_DEMO_FIXTURES_ENABLED') == 'true'
    assert env.get('CONTENT_OS_PIPELINE_WORKER_ENABLED') == 'false'
    return subprocess.check_output([sys.executable, '-c', code], env=env, text=True).strip()


def exercise(browser, base, env):
    seed(env, '''
from app import main
from app.database import SessionLocal
from app.models import Workspace,WorkspaceMember,Profile,ProfilePolicy
with SessionLocal() as db:
    db.add(Workspace(id='command_smoke',name='Command acceptance',slug='command-acceptance'))
    db.flush();db.add(WorkspaceMember(workspace_id='command_smoke',user_id='preview_user',role='owner'))
    for pid,name in [('command_a','Pracownia · warsztat i sesje produktowe'),('command_b','Studio · przepisy i fotografia kulinarna')]:
        db.add(Profile(id=pid,workspace_id='command_smoke',name=name))
        db.flush();db.add(ProfilePolicy(profile_id=pid,autonomy_enabled=False,publishing_enabled=False))
    db.commit()
''')
    pages=[];errors=[];expected_failure=[False]
    for width in (1440,390):
        context=browser.new_context(viewport={'width':width,'height':1000 if width==1440 else 844},extra_http_headers={'X-Workspace-ID':'command_smoke'})
        page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
        page.on('console',lambda message:errors.append(message.text) if message.type=='error' and not expected_failure[0] else None)
        page.goto(base,wait_until='networkidle')
        if width==1440:
            page.locator('[data-view="settings"][data-system-entry="overview"]').click()
            page.locator('[data-settings-category-select="advanced"]').click()
            page.locator('#settingsAdvanced [data-operator-dev-toggle]').check()
        else:
            page.locator('#mobileMoreBtn').click()
            page.locator('#mobileMorePanel [data-system-entry="overview"]').click()
            page.locator('[data-settings-category-select="advanced"]').click()
            page.locator('#settingsAdvanced [data-operator-dev-toggle]').check()
        pending=[]
        page.route('**/command-center',lambda route:pending.append(route))
        page.locator('.nav[data-view="command"]:visible').click()
        expect(page.locator('#ccRuns')).to_contain_text('Ładowanie')
        expect(page.locator('#ccProductionOverview')).to_have_attribute('aria-busy','true')
        expect(page.locator('#ccAdvisorForm')).to_be_visible()
        expect(page.locator('#ccAdvisorInput')).to_be_visible()
        assert page.locator('#commandView #ccRuns, #commandView #ccBrief').count()==0
        assert page.locator('.nav[data-view="command"]:visible').count()==1
        assert 'Black Friday' not in page.locator('#commandView').inner_text()
        page.screenshot(path=f'artifacts/command-empty-{width}.png',full_page=True)
        page.locator('#ccOpenProduction').click()
        expect(page.locator('#contentView')).to_be_visible()
        expect(page.locator('#ccProductionIntake')).to_have_attribute('open','')
        page.locator('#ccOperatorDetails > summary').click()
        expect(page.locator('#ccOperatorDetails')).to_have_attribute('open','')
        page.screenshot(path=f'artifacts/command-loading-{width}.png',full_page=True)
        page.locator('#ccRefresh').click();page.locator('#ccRefresh').click()
        assert len(pending)==1
        pending.pop().continue_();page.unroute('**/command-center')
        expect(page.locator('#ccRuns')).to_contain_text('Brak Content Runs')
        expect(page.locator('#ccProduction')).to_contain_text('Brak aktywnej produkcji')
        expect(page.locator('#ccReview')).to_contain_text('0 elementów')
        expect(page.locator('#ccAutonomy')).to_contain_text('Wyłączona')
        page.locator('.nav[data-view="command"]:visible').click()
        expect(page.locator('#ccAdvisorForm')).to_be_visible()
        expect(page.locator('#ccAdvisorInput')).to_be_visible()
        # Starter ideas belong to the empty chat. They never configure or start a run.
        page.locator('[data-cc-example="video"]').click()
        expect(page.locator('#ccAdvisorInput')).to_have_value('Przygotuj brief do 45-sekundowego pionowego wideo z mocnym początkiem, planem scen i zakończeniem.')
        assert page.locator('#ccBrief').input_value()==''
        # Simulated persisted replies test conversation UX without external model
        # credentials, and must never trigger the Content Run endpoint.
        advisor_threads={};advisor_posts=[];advisor_fail=[False]
        def fake_advisor(route):
            from urllib.parse import urlparse,parse_qs
            url=urlparse(route.request.url)
            segments=url.path.strip('/').split('/')
            profile=segments[4]
            local=advisor_threads.setdefault(profile,{})
            if segments[-1]=='threads':
                if route.request.method=='POST':
                    thread_id=f'thread-{profile}-{len(local)+1}'
                    local[thread_id]={'id':thread_id,'title':'Nowa rozmowa','messages':[]}
                    return route.fulfill(status=200,json={'id':thread_id,'title':'Nowa rozmowa'})
                return route.fulfill(status=200,json=[
                    {'id':x['id'],'title':x['title'],'updated_at':'2026-11-13T20:00:00'}
                    for x in reversed(list(local.values()))
                ])
            if segments[-2]=='threads' and route.request.method=='GET':
                return route.fulfill(status=200,json=local[segments[-1]]['messages'])
            if segments[-2]=='threads' and route.request.method=='PATCH':
                local[segments[-1]]['title']=json.loads(route.request.post_data)['title']
                return route.fulfill(status=200,json={'id':segments[-1],'title':local[segments[-1]]['title']})
            assert segments[-1]=='stream', "Chat must stream through the scoped endpoint"
            chosen=parse_qs(url.query)['thread_id'][0]
            advisor_posts.append(profile)
            if advisor_fail[0]:
                return route.fulfill(status=200,content_type='application/x-ndjson',
                    body=json.dumps({'type':'error','message':'Controlled model failure'})+'\n')
            submitted=json.loads(route.request.post_data)
            assert 'znajomych' in submitted['message']
            user={'role':'user','content':submitted['message']}
            answer={'role':'assistant','content':'To jest niezgodne z zasadami konkursów Facebooka. Zmień mechanikę.'}
            local[chosen]['messages'].extend([user,answer])
            if local[chosen]['title']=='Nowa rozmowa':local[chosen]['title']=submitted['message'][:110]
            steps=[
                {'type':'status','stage':'context','message':'Sprawdzono kontekst profilu i historię.'},
                {'type':'status','stage':'model','message':'Oczekiwanie na LM Studio…'},
                {'type':'delta','text':answer['content'][:35]},
                {'type':'delta','text':answer['content'][35:]},
                {'type':'complete','user_message_id':1,'assistant_message_id':2,
                 'content':answer['content'],'warnings':[{'code':'FACEBOOK_PROMOTION_FRIEND_TAGGING'}]},
            ]
            route.fulfill(status=200,content_type='application/x-ndjson',
                          body=''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in steps))
        page.route('**/advisor/**',fake_advisor)
        page.locator('#ccAdvisorInput').fill('Na Facebooku konkurs, wymagaj oznaczenia 20 znajomych')
        page.locator('#ccAdvisorInput').press('Shift+Enter')
        assert '\n' in page.locator('#ccAdvisorInput').input_value()
        page.locator('#ccAdvisorInput').fill('Na Facebooku konkurs, wymagaj oznaczenia 20 znajomych')
        page.locator('#ccAdvisorInput').press('Enter')
        expect(page.locator('#ccAdvisorHistory .cc-advisor-message')).to_have_count(2)
        expect(page.locator('#ccAdvisorHistory')).to_contain_text('niezgodne z zasadami')
        expect(page.locator('#ccAdvisorHistory .cc-advisor-assistant')).to_contain_text('Zmień mechanikę')
        assert page.locator('#ccAdvisorHistory .cc-pending').count()==0
        assert page.locator('#commandView').evaluate("el=>el.classList.contains('cc-has-messages')")
        assert page.locator('#commandView .cc-conversation').bounding_box()['height'] >= (500 if width==390 else 600)
        assert page.locator('#commandView .cc-advisor-user').first.bounding_box()['height'] < 130
        assert page.locator('#commandView .cc-advisor-assistant').first.bounding_box()['height'] < 160
        assert page.locator('#ccAdvisorInput').bounding_box()['height'] < 110
        assert page.locator('#ccThreadList .cc-thread-item').count() >= 1
        assert page.locator('#ccAdvisorStop').is_hidden()
        if width==390:
            page.locator('#ccThreadToggle').click()
            expect(page.locator('#ccThreadSidebar')).to_be_visible()
            page.locator('#ccThreadToggle').click()
        else:
            expect(page.locator('#ccThreadSidebar')).to_be_visible()
        assert not page.locator('.app-context-bar .topbar-title-wrap').is_visible()
        assert advisor_posts==['command_a']
        assert len(page.request.get(base+'/api/content-runs').json())==0
        page.reload(wait_until='networkidle')
        page.locator('.nav[data-view="command"]:visible').click()
        expect(page.locator('#ccAdvisorHistory .cc-advisor-message')).to_have_count(2)
        first_thread=next(iter(advisor_threads['command_a']))
        assert first_thread
        # On mobile the conversation drawer intentionally closes after navigation/reload.
        # Open it before interacting with controls inside the hidden sidebar.
        if width==390:
            page.locator('#ccThreadToggle').click()
            expect(page.locator('#ccThreadSidebar')).to_be_visible()
        page.locator('#ccThreadNew').click()
        expect(page.locator('#ccAdvisorHistory .cc-advisor-message')).to_have_count(0)
        if width==390 and not page.locator('#ccThreadSidebar').is_visible():
            page.locator('#ccThreadToggle').click()
        page.locator('#ccThreadList .cc-thread-item').first.click()
        expect(page.locator('#ccAdvisorHistory .cc-advisor-message')).to_have_count(2)
        page.locator('#profileSelect').select_option('command_b')
        expect(page.locator('#ccAdvisorHistory .cc-advisor-message')).to_have_count(0)
        page.locator('#profileSelect').select_option('command_a')
        expect(page.locator('#ccAdvisorHistory .cc-advisor-message')).to_have_count(2)
        advisor_fail[0]=True;expected_failure[0]=True
        page.locator('#ccAdvisorInput').fill('Na Facebooku konkurs, wymagaj oznaczenia 20 znajomych')
        page.locator('#ccAdvisorSend').click()
        expect(page.locator('#ccAdvisorHistory .cc-failed')).to_have_count(2)
        expect(page.locator('#ccAdvisorHistory')).to_contain_text('Controlled model failure')
        expect(page.locator('#ccAdvisorStatus')).to_contain_text('Wiadomość nie została zapisana')
        expect(page.locator('#ccAdvisorInput')).to_have_value('Na Facebooku konkurs, wymagaj oznaczenia 20 znajomych')
        expect(page.locator('#ccAdvisorHistory .cc-advisor-message')).to_have_count(4)
        advisor_fail[0]=False;expected_failure[0]=False
        page.unroute('**/advisor/**',fake_advisor)
        page.screenshot(path=f'artifacts/command-advisor-{width}.png',full_page=True)
        expect(page.locator('#commandView .cc-heading')).to_be_hidden()
        expect(page.locator('#commandView .cc-prompt-box')).to_be_visible()
        expect(page.locator('#commandView .cc-quick-buttons')).to_have_count(1)
        expect(page.locator('#commandView #commandTitle')).to_contain_text('Co chcesz stworzyć?')
        assert page.locator('#commandView [data-cc-control],#commandView #ccBrief').count()==0
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        if width==390:
            send=page.locator('#ccAdvisorSend').bounding_box()
            nav=page.locator('.app-mobile-nav').bounding_box()
            assert send and nav and send['y']+send['height'] < nav['y']-4
        page.locator('#ccOpenProduction').click()
        page.locator('#ccOperatorDetails').evaluate('el=>el.open=true')
        composer_box=page.locator('#ccForm').bounding_box();workspace_box=page.locator('.cc-workspace').bounding_box()
        assert composer_box and workspace_box and composer_box['y']<workspace_box['y']
        # The mobile composer is deliberately denser (8rem min-height vs 10rem desktop).
        assert page.locator('#ccBrief').bounding_box()['height'] >= (120 if width==390 else 140)
        expect(page.locator('#contentView .cc-prompt-surface')).to_be_visible()
        assert page.locator('#ccForm').bounding_box()['width']<=950
        assert not page.locator('.cc-request-options').evaluate('el=>el.open')
        pages.append(page)
    desktop,mobile=pages
    desktop.locator('.nav[data-view="command"]:visible').click()
    # The failed attempt remains visible for recovery but is not persisted as a completed turn.
    expect(desktop.locator('#ccAdvisorHistory .cc-advisor-message')).to_have_count(4)
    expect(desktop.locator('#ccAdvisorHistory .cc-failed')).to_have_count(2)
    assert not desktop.locator('[data-cc-example="video"]').is_visible()
    assert len(desktop.request.get(base+'/api/content-runs').json())==0
    desktop.locator('#ccOpenProduction').click()
    desktop.locator('#ccOperatorDetails').evaluate('el=>el.open=true')
    desktop.locator('#ccBrief').fill('Przygotuj sześć skryptów o pracy w studiu na kolejne trzy tygodnie.')
    desktop.locator('#ccProfiles input').first.check()
    # The second check is explicit: 6 is total, not 6 per profile.
    desktop.locator('#ccProfiles input').nth(1).check()
    desktop.locator('.cc-request-options > summary').click()
    desktop.locator('#ccCount').fill('6');desktop.locator('#ccOutput').select_option('SCRIPT')
    desktop.locator('#ccSubmit').dblclick()
    expect(desktop.locator('#ccReceipt')).to_contain_text('Zapisano zlecenie')
    roots=desktop.request.get(base+'/api/content-runs',headers={'X-Workspace-ID':'command_smoke'}).json()
    assert len(roots)==1 and roots[0]['requested_count']==6 and sum(roots[0]['allocation'].values())==6
    group=roots[0]['id']
    assert sum(roots[0]['allocation'].values())==6
    expect(desktop.locator('#ccRuns [data-run-id]')).to_have_count(1)
    assert desktop.locator('#commandView .cc-workspace').count()==0
    assert desktop.locator('#contentView #ccRuns').count()==1
    expect(desktop.locator('#ccRuns .cc-run-primary')).to_have_count(1)
    expect(desktop.locator('#ccRuns .cc-run-primary .cc-stage')).to_be_visible()
    expect(desktop.locator('#ccRuns .cc-run-primary .cc-run-metrics')).to_contain_text('Gotowe do Review')
    assert not desktop.locator('#ccRuns .cc-diagnostics').first.evaluate('el=>el.open')
    expect(desktop.locator('#ccForm')).to_be_visible()
    # Same body/key after a page restart is the same durable request.
    desktop.reload(wait_until='networkidle');desktop.locator('.nav[data-view="command"]:visible').click()
    expect(desktop.locator('#ccAdvisorInput')).to_be_visible()
    desktop.locator('#ccOpenProduction').click()
    desktop.locator('#ccOperatorDetails').evaluate('el=>el.open=true')
    expect(desktop.locator('#ccBrief')).to_have_value('Przygotuj sześć skryptów o pracy w studiu na kolejne trzy tygodnie.')
    desktop.locator('#ccSubmit').click();expect(desktop.locator('#ccReceipt')).to_contain_text(f'#{group}')
    assert len(desktop.request.get(base+'/api/content-runs').json())==1
    for action,state in [('pause','Wstrzymane'),('resume','W kolejce')]:
        desktop.locator(f'[data-cc-control="{action}"]').click()
        expect(desktop.locator('#ccRuns')).to_contain_text(state)
    desktop.locator('#ccNew').click();desktop.locator('#ccBrief').fill('Przygotuj trzy propozycje zdjęć do Review.')
    expect(desktop.locator('#ccBrief')).to_be_focused()
    if not desktop.locator('.cc-request-options').evaluate('el=>el.open'):
        desktop.locator('.cc-request-options > summary').click()
    desktop.locator('#ccProfiles input').nth(1).uncheck();desktop.locator('#ccCount').fill('3');desktop.locator('#ccOutput').select_option('SOCIAL_POST_CANDIDATE')
    desktop.locator('#ccSubmit').click();expect(desktop.locator('#ccRuns [data-run-id]')).to_have_count(2)
    roots=desktop.request.get(base+'/api/content-runs').json();single=next(r for r in roots if len(r['target_profile_ids'])==1)
    single_id=single['id']
    # Persisted gap/Review/production/research/provider fixtures, no planner/provider execution.
    seed(env, f'''
from app import main
from app.database import SessionLocal
from datetime import datetime
from app.models import EditorialSlot,ReviewOption,ContentItem,ProductionArtifact,ProviderConnection,ResearchSignal,PipelineJob
from sqlalchemy import select
with SessionLocal() as db:
    gap=EditorialSlot(profile_id='command_a',session_id={single_id},slot_key='gap',scheduled_for=datetime.now(),status='MEDIA_GAP',theme='Brak zdjęcia warsztatu')
    ready=EditorialSlot(profile_id='command_a',session_id={single_id},slot_key='review',scheduled_for=datetime.now(),status='WAITING_FOR_HUMAN',theme='Praca nad produktem')
    db.add_all([gap,ready]);db.flush()
    db.add(ReviewOption(profile_id='command_a',slot_id=ready.id,option_no=1,status='READY',caption='Gotowy produkt po pracy w studiu.'))
    item=ContentItem(workspace_id='command_smoke',profile_id='command_a',item_key='recording',title='Nagranie procesu');db.add(item);db.flush()
    db.add(ProductionArtifact(workspace_id='command_smoke',profile_id='command_a',content_item_id=item.id,artifact_key='initial',artifact_type='SCRIPT',title='Nagraj proces tworzenia',status='TO_PRODUCE',payload_json='{{"text":"Nagraj proces"}}'))
    db.add(ProviderConnection(workspace_id='command_smoke',profile_id='command_b',provider='fake',status='degraded',last_error='Fixture: wymaga ponownego połączenia'))
    db.add(ResearchSignal(profile_id='command_b',topic='Sezonowe przepisy',source='calendar',confidence=.82))
    db.commit()
''')
    for page in pages:
        page.locator('#ccRefresh').click()
        expect(page.locator('#ccAttention')).to_contain_text('Brakujące wyniki zlecenia')
        expect(page.locator('#ccReview')).to_contain_text('1 elementów')
        expect(page.locator('#ccProduction')).to_contain_text('Nagraj proces tworzenia')
        expect(page.locator('#ccSystem')).to_contain_text('Ograniczone działanie')
        expect(page.locator('#ccResearch')).to_contain_text('Sezonowe przepisy')
        expect(page.locator('#ccRuns [data-run-id]')).to_have_count(2)
        expect(page.locator('#ccForm')).to_be_visible()
        if page.viewport_size['width']==390:
            assert page.locator('#ccRuns .cc-run-primary').bounding_box()['width'] <= 390
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.locator('#ccRuns .cc-diagnostics').first.locator('summary').click()
        page.locator('#ccBrief').fill('Zachowaj niezapisany brief podczas odświeżania.')
        page.locator('#ccRefresh').click()
        expect(page.locator('#ccRuns .cc-diagnostics').first).to_have_attribute('open','')
        expect(page.locator('#ccBrief')).to_have_value('Zachowaj niezapisany brief podczas odświeżania.')
        # Global profile switch keeps both Workspace runs and explicit composer targets.
        page.locator('#profileSelect').select_option('command_b')
        expect(page.locator('#ccRuns [data-run-id]')).to_have_count(2)
        page.locator('#ccRuns .cc-diagnostics').first.locator('summary').click()
        width=page.viewport_size['width']
        page.screenshot(path=f'artifacts/command-work-{width}.png',full_page=True)
        page.evaluate("applyTheme('sage-berry')")
        assert page.locator('html').get_attribute('data-theme')=='sage-berry'
        page.screenshot(path=f'artifacts/command-sage-{width}.png',full_page=True)
        page.evaluate("applyTheme('soft-ember')")
    # An explicit loading state and persistent aggregate error, then successful recovery.
    expected_failure[0]=True
    desktop.route('**/command-center',lambda route:route.fulfill(status=503,json={'detail':'Controlled operational failure'}))
    desktop.locator('#ccRefresh').click()
    expect(desktop.locator('#ccStatus')).to_contain_text('Nie udało się odświeżyć')
    expect(desktop.locator('#errorDialog')).to_be_visible()
    desktop.screenshot(path='artifacts/command-error-1440.png',full_page=True)
    desktop.locator('#errorDialogClose').click()
    desktop.unroute('**/command-center')
    expected_failure[0]=False
    desktop.locator('#ccRefresh').click()
    expect(desktop.locator('#ccStatus')).to_contain_text('Odczyt:')
    # Open Review and Production through the canonical actions.
    desktop.locator('#ccReview [data-cc-view="dashboard"]').first.click()
    expect(desktop.locator('#dashboardView')).to_be_visible()
    desktop.locator('.nav[data-view="command"]:visible').click()
    desktop.locator('#ccOpenProduction').click()
    desktop.locator('#ccOperatorDetails').evaluate('el=>el.open=true')
    desktop.locator('#ccProduction [data-cc-view="content"]').first.click()
    expect(desktop.locator('#productionBoard')).to_be_visible()
    # Viewer state enforced server-side as well as disabled composer controls.
    seed(env, '''
from app import main
from app.database import SessionLocal
from app.models import WorkspaceMember
from sqlalchemy import select
with SessionLocal() as db:
    member=db.scalar(select(WorkspaceMember).where(WorkspaceMember.workspace_id=='command_smoke'));member.role='viewer';db.commit()
''')
    mobile.locator('#ccRefresh').click()
    expect(mobile.locator('#ccSubmit')).to_be_disabled()
    expect(mobile.locator('#ccReceipt')).to_contain_text('Tylko odczyt')
    assert mobile.request.post(base+f'/api/content-runs/{group}/cancel',data={}).status==404
    assert mobile.request.get(base+'/api/posts?profile_id=command_a').json()==[]
    # Inactive views stop the one aggregate poll; composer and diagnostics were preserved above.
    aggregate_reads=[]
    mobile.on('request',lambda request:aggregate_reads.append(request.url) if request.url.endswith('/command-center') else None)
    mobile.evaluate("switchView('dashboard')")
    mobile.wait_for_timeout(8500)
    assert not aggregate_reads, aggregate_reads
    assert not errors, errors
    for page in pages:page.context.close()
