import json,sys,time
import bot
cfg=bot.load_cfg(); P=json.load(open('state/seen.json'))['posted']
def one(title,lines,t,prev,label):
    done={0:{"title":title,"lines":lines}}
    r=bot.repeated(done,{"posted":prev},t,cfg); print(f"결과 | {label} | {'차단' if r else '통과'} | {title}",flush=True); time.sleep(5)
for i,p in enumerate(P):
    if p['t']<1798297200: continue       # 12/27 00:00 KST 이후
    title,_,body=p['text'].partition(' / '); one(title,[body],p['t'],P[:i],'실제 글')
old=[p for p in P if p['t']<1798135200]  # 12/25 03:00 이전
for t,b in (("도널드 트럼프 미국 대통령, 대중국 반도체 수출통제 강화법 서명 방침 표명","트럼프 대통령이 NBC 인터뷰에서 대중국 반도체 수출통제 강화법에 곧 서명하겠다고 밝혔습니다."),):
    one(t,[b],1798135980,old,'입장 변화(통과해야 함)')
    one("트럼프 대통령, 대중 반도체 수출통제법안에 서명하겠다고 재확인",["트럼프 대통령이 반도체 수출통제법안에 서명할 뜻을 다시 밝혔습니다."],1798150000,old+[{"t":1798135980,"text":t+" / "+b}],'같은 입장 반복(막아야 함)')
