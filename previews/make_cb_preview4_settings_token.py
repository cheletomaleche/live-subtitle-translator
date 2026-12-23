from PIL import Image, ImageDraw, ImageFont
import os, shutil
S=2; W,H=1240,900
OUT='/home/hatch/workspace/projects/live-subtitle-translator/previews'
reg='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
bold='/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'
def F(sz,b=False): return ImageFont.truetype(bold if b else reg, sz*S, index=4)
def C(h): return tuple(int(h[i:i+2],16) for i in (1,3,5))
INK=C('#1B1C1E'); SEC=C('#525357'); MUT=C('#7C7D82'); VIO=C('#6D28D9'); VIOBG=C('#EDE7FE')
CANVAS=C('#EEEBF5'); SURF=C('#FFFFFF'); SOFT=C('#F6F4FA'); MUTED=C('#E2DCF0'); AMBER=C('#B45309'); AMBERBG=C('#FEF1DD'); OK=C('#15803D'); OKBG=C('#E3F6EA')
img=Image.new('RGB',(W*S,H*S),CANVAS); d=ImageDraw.Draw(img,'RGBA')
def rr(box,r,fill=None,outline=None,width=1):
    d.rounded_rectangle([box[0]*S,box[1]*S,box[2]*S,box[3]*S],radius=r*S,fill=fill,outline=outline,width=width*S)
def tx(x,y,s,sz=14,b=False,color=INK): d.text((x*S,y*S),s,font=F(sz,b),fill=color)
def chip(x,y,s,fill,fg,sz=11,b=False):
    w=d.textlength(s,font=F(sz,b))/S+18; rr((x,y,x+w,y+24),12,fill=fill); tx(x+9,y+4,s,sz,b,fg); return w

tx(36,24,'設定＋Token 額度 Dashboard',25,True)
tx(36,58,'原有功能保留：設定與內建 token 用量 dashboard 都要有入口，不藏起來。',13,False,SEC)
chip(1028,28,'新版預覽 4',VIOBG,VIO,12,True)

# Four War Room themes
tx(36,92,'War Room 四個主題色（設定內切換，A 頁／小視窗／結果頁同步）',15,True,VIO)
themes=[
 ('paper','溫潤紙張','#F2F1EC','#FFFFFF','#EAE8E1','#1B1C1E','#0F766E',False),
 ('midnight','深夜墨藍','#11151E','#1A202D','#2B3345','#F1F5F9','#A78BFA',False),
 ('sage','霧林青綠','#E9EFEA','#FFFFFF','#DCE6DE','#1B1C1E','#15803D',False),
 ('lavender','晨霧暮紫','#EEEBF5','#FFFFFF','#E2DCF0','#1B1C1E','#6D28D9',True),
]
x=36; cw=284; gap=11
for key,name,canvas,surf,muted,ink,accent,sel in themes:
    rr((x,120,x+cw,252),16,fill=C(canvas),outline=VIO if sel else MUTED,width=3 if sel else 1)
    tx(x+16,132,f'{name}',15,True,C(ink)); tx(x+16,156,key,11,False,C(accent))
    if sel: chip(x+cw-76,130,'使用中',VIO,(255,255,255),11,True)
    # mini window mock
    rr((x+16,184,x+cw-16,234),10,fill=C(surf),outline=C(muted))
    d.ellipse([(x+28)*S,196*S,(x+40)*S,208*S],fill=C('#B91C1C'))
    tx(x+46,192,'錄音中 12:34',11,True,C(ink))
    tx(x+28,212,'譯文為主，原文小字輔助',13,True,C(ink))
    x+=cw+gap

# Settings panel
rr((36,272,612,748),16,fill=SURF,outline=MUTED)
tx(60,290,'設定',18,True); chip(452,288,'原設定保留',OKBG,OK,11,True)
fields=[
 ('介面語言','繁體中文 / English / Español'),
 ('翻譯語言','來源：自動偵測  →  目標：繁體中文 (zh-TW)  v'),
 ('AI 供應商','Gemini  v'),
 ('模型','gemini-4-live  v'),
 ('API Key','••••••••••••  （只存本機 .env）'),
 ('擷取音訊來源','[指定程式] / 系統預設輸出  v'),
 ('字幕字體大小','18  pt   －  ＋'),
 ('主題色','paper / midnight / sage / lavender（擷取中鎖定供應商／模型）'),
]
y=330
for label,val in fields:
    tx(60,y,label,12,True,MUT)
    rr((60,y+18,588,y+46),10,fill=SOFT,outline=MUTED)
    tx(76,y+24,val,12,False,INK)
    y+=46
tx(60,y+2,'領域詞彙表 (Glossary)：專有名詞／人名對照（選填）',12,True,MUT)
rr((60,y+24,588,y+62),10,fill=SOFT,outline=MUTED)
tx(76,y+33,'Latency = 延遲；OKR = 目標與關鍵結果',12,False,SEC)

# Token dashboard panel
rr((628,272,1204,748),16,fill=SURF,outline=MUTED)
tx(652,290,'Token 額度 Dashboard',18,True); chip(1022,288,'原內建保留',OKBG,OK,11,True)
tx(652,320,'只顯示用量：輸入（in）／輸出（out）／呼叫次數（示意數據）',12,False,SEC)
# KPI cards: in / out / calls only, no estimated cost
kpis=[('本次 session','in 12,340'),('輸出 out','6,080'),('呼叫次數','48 次')]
x=652
for label,val in kpis:
    rr((x,348,x+168,420),12,fill=VIOBG if x==652 else SOFT,outline=MUTED)
    tx(x+14,360,label,11,True,MUT); tx(x+14,384,val,15,True,INK)
    x+=180
tx(652,438,'今日／累計（本機 usage_stats.json 保存）',13,True,VIO)
tx(652,462,'今日：in 84,200 ／ out 42,600 ／ 呼叫 312 次',12,False,SEC)
tx(652,486,'累計：in 812,000 ／ out 428,000 ／ 呼叫 4,905 次',12,False,SEC)
tx(652,522,'依功能／模型用量',13,True,VIO)
rows=[
 ('逐字稿／翻譯 · Gemini Live','in 61,400 / out 30,900','呼叫 210 次',0.82),
 ('省錢翻譯 · gemini-3.5-flash','in 18,200 / out 10,700','呼叫 86 次',0.42),
 ('Gemini · AI 會議紀要','in 4,600 / out 1,000','呼叫 16 次',0.18),
]
y=546
for model,tokens,calls,frac in rows:
    tx(652,y,model,13,True); tx(652,y+20,tokens,12,False,SEC); tx(1060,y+20,calls,12,True,INK)
    rr((652,y+42,1180,y+50),4,fill=MUTED)
    rr((652,y+42,652+528*frac,y+50),4,fill=VIO)
    y+=52
tx(652,712,'不顯示預估金額（不準，已移除）；官方額度以供應商後台為準。',11,False,MUT)

tx(36,776,'新版預覽 4｜設定＋Token Dashboard＋四主題色',15,True)
tx(36,798,'入口放在設定（C）頁頂欄：設定｜Token 額度｜主題色；通話中小視窗不塞這些，結束後／通話前看。設計預覽圖，非實機截圖，數字為示意。',12,False,SEC)
tx(36,824,'四主題照 War Room：paper 溫潤紙張、midnight 深夜墨藍、sage 霧林青綠、lavender 晨霧暮紫；切換後 A 頁、小視窗、結果頁同步。',12,False,SEC)
out=os.path.join(OUT,'cb-preview-4-settings-token-themes-carmen.png')
img.save(out); print(out)

# Add entry-point buttons to preview 1 header (in place, keep backup once)
p1=os.path.join(OUT,'cb-preview-1-setup-carmen.png')
bak=p1+'.bak-before365'
if not os.path.exists(bak): shutil.copyfile(p1,bak)
im=Image.open(p1).convert('RGB'); dd=ImageDraw.Draw(im,'RGBA')
# original preview is 2x scale; draw at 2x coordinates
def rr2(box,r,fill=None,outline=None,width=1):
    dd.rounded_rectangle([box[0]*S,box[1]*S,box[2]*S,box[3]*S],radius=r*S,fill=fill,outline=outline,width=width*S)
def tx2(x,y,s,sz=12,b=False,color=INK): dd.text((x*S,y*S),s,font=F(sz,b),fill=color)
for x,w,label in [(760,104,'設定'),(872,128,'Token 額度'),(1008,196,'主題：lavender v')]:
    rr2((x,62,x+w,94),10,fill=SURF,outline=MUTED)
    tx2(x+14,69,label,12,True,VIO if 'Token' in label else INK)
im.save(p1); print(p1)
