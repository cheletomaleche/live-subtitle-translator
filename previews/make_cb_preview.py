from PIL import Image, ImageDraw, ImageFont
import os
S=2
OUT='/home/hatch/workspace/projects/live-subtitle-translator/previews'
reg='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
bold='/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'
def F(sz,b=False): return ImageFont.truetype(bold if b else reg, sz*S, index=4)
IVORY=(238,235,245); INK=(27,28,30); MUT=(82,83,87); CARD=(255,255,255); LINE=(226,220,240)
TEAL=(109,40,217); TEALBG=(237,231,254); AMBER=(180,110,10); RED=(200,45,45)
def canvas(w,h,bg=IVORY):
    img=Image.new('RGB',(w*S,h*S),bg); return img,ImageDraw.Draw(img,'RGBA')
def rr(d,box,r,fill=None,outline=None,width=1):
    d.rounded_rectangle([box[0]*S,box[1]*S,box[2]*S,box[3]*S],radius=r*S,fill=fill,outline=outline,width=width*S)
def tx(d,x,y,s,sz=14,b=False,color=INK):
    d.text((x*S,y*S),s,font=F(sz,b),fill=color)
def chip(d,x,y,s,fill,fg,sz=11,b=False):
    w=d.textlength(s,font=F(sz,b))/S+18
    rr(d,(x,y,x+w,y+24),12,fill=fill)
    tx(d,x+9,y+4,s,sz,b,fg); return w
def caption(d,w,h,title,sub):
    tx(d,28,h-52,title,15,True,INK); tx(d,28,h-28,sub,12,False,MUT)

# ---------- 1 Setup (C) ----------
W,H=1240,780
img,d=canvas(W,H)
tx(d,36,28,'即時翻譯字幕',26,True); tx(d,36,66,'通話前先選套餐 — 錄不錄音、有沒有翻譯、逐字稿會不會外送，一眼看清',14,False,MUT)
chip(d,1020,30,'設定畫面 C',TEALBG,TEAL,12,True)
cards=[
 ('1','只錄音','錄音 ●','逐字稿 —','翻譯 —','AI 紀要 —','不外送',False),
 ('2','錄音＋逐字稿','錄音 ●','逐字稿 ✓','翻譯 —','AI 紀要 ✓','逐字稿外送',False),
 ('3','錄音＋逐字稿＋翻譯','錄音 ●','逐字稿 ✓','翻譯 ✓','AI 紀要 ✓','逐字稿外送',True),
 ('4','逐字稿（不存音檔）','錄音 —','逐字稿 ✓','翻譯 —','AI 紀要 ✓','逐字稿外送',False),
 ('5','逐字稿＋翻譯（不存音檔）','錄音 —','逐字稿 ✓','翻譯 ✓','AI 紀要 ✓','逐字稿外送',False),
]
x=36; cw=224; gap=12
for num,name,a,b,c,e,send,sel in cards:
    rr(d,(x,112,x+cw,392),16,fill=TEALBG if sel else CARD,outline=TEAL if sel else LINE,width=3 if sel else 1)
    d.ellipse([ (x+18)*S,130*S,(x+62)*S,174*S],fill=TEAL if sel else (210,202,182))
    tx(d,x+32,138,num,20,True,(255,255,255))
    if sel: chip(d,x+140,132,'已選',TEAL,(255,255,255),11,True)
    # name wrap manually
    names={'1':['只錄音'],'2':['錄音＋逐字稿'],'3':['錄音＋逐字稿','＋翻譯'],'4':['逐字稿','（不存音檔）'],'5':['逐字稿＋翻譯','（不存音檔）']}[num]
    yy=188
    for ln in names: tx(d,x+18,yy,ln,17,True); yy+=24
    yy=244
    for item in (a,b,c,e):
        col=RED if '●' in item else (TEAL if '✓' in item else MUT)
        tx(d,x+18,yy,item,14,False,col); yy+=27
    chip(d,x+18,352,send,(255,238,214) if '外送' in send else (232,232,226),AMBER if '外送' in send else MUT,11,True)
    x+=cw+gap
rr(d,(36,416,1204,492),14,fill=(255,248,225),outline=(238,214,150))
tx(d,56,430,'AI 會議紀要（套餐 2/3/4/5 預設）：結束時逐字稿會送到你選的 AI 供應商產生紀要，可能產生 API 費用。',14,True,(122,82,10))
tx(d,56,458,'套餐 4/5 不存音檔，不代表逐字稿不送出本機；套餐 1 不產生紀要。無 Key／離線／AI 失敗時，退回本機節錄並明標「非 AI」。',13,False,(122,82,10))
# bottom controls
rr(d,(36,516,1204,640),16,fill=CARD,outline=LINE)
tx(d,56,532,'通話來源',12,True,MUT); tx(d,56,556,'系統音訊（Zoom / Teams / 瀏覽器）',15,True)
tx(d,470,532,'目標語言',12,True,MUT); tx(d,470,556,'繁體中文 (zh-TW)  v',15,True)
tx(d,760,532,'平台狀態',12,True,MUT)
tx(d,760,552,'Windows ✓   Linux：系統音軌',13,True,AMBER)
tx(d,760,576,'macOS：擷取未實作／未驗證',13,True,AMBER)
tx(d,56,596,'套餐 1/2/3 按開始前會跳錄音隱私提醒（須取得對方同意），每次都提醒、不能關閉。',12,False,MUT)
rr(d,(1010,572,1178,622),12,fill=TEAL); tx(d,1052,586,'▶ 開始',16,True,(255,255,255))
caption(d,W,H,'新版預覽 1/3｜設定卡片畫面（C）','War Room lavender 系統色、五張套餐卡取代下拉選單；隱私與外送在選套餐當下講清。設計預覽圖，非實機截圖。')
img.save(os.path.join(OUT,'cb-preview-1-setup-carmen.png'))

# ---------- 2 Mini subtitle (B), translation-first ----------
W,H=1240,640
img,d=canvas(W,H,(226,230,236))
# fake call backdrop
rr(d,(36,28,1204,500),18,fill=(52,64,84))
tx(d,64,52,'通話畫面（示意）',14,False,(180,192,210))
for i,(cx,lab) in enumerate([(220,'對方'),(620,'對方'),(980,'我')]):
    d.ellipse([(cx-52)*S,120*S,(cx+52)*S,224*S],fill=(96,112,140))
    tx(d,cx-22,238,lab,15,True,(220,228,240))
# mini window
rr(d,(150,300,1090,492),16,fill=(16,18,24,238),outline=(255,255,255,90))
d.ellipse([176*S,322*S,190*S,336*S],fill=RED)
tx(d,198,318,'錄音中 12:34',12,True,(255,170,170))
tx(d,310,318,'套餐 3',12,False,(160,170,190))
chip(d,690,314,'譯文為主',TEAL,(255,255,255),11,True)
chip(d,786,314,'原文＋譯文',(255,255,255,28),(210,216,228),11)
chip(d,910,314,'置頂：開',(255,255,255,28),(210,216,228),11)
rr(d,(1006,314,1066,338),12,fill=(190,45,45)); tx(d,1020,318,'停止',12,True,(255,255,255))
# previous line faded
tx(d,180,346,'上一句譯文淡出，不搶注意力……',13,False,(120,130,150))
# main translation huge
tx(d,180,372,'我們先確認出貨日期，',34,True,(255,255,255))
tx(d,180,416,'再決定要不要加急空運。',34,True,(255,255,255))
# original small, right-aligned area below? place small under, dim
tx(d,182,460,"Let's confirm the ship date first, then decide on air freight.",11,False,(140,150,170))
caption(d,W,H,'新版預覽 2/3｜迷你字幕窗（B）— 譯文為主','監督者 #354 定案：通話中注意力在譯文。譯文大字為主、原文小字淡色輔助，可切「只看譯文」；錄音紅點與計時不可隱藏，置頂可開關。設計預覽圖，非實機截圖。')
img.save(os.path.join(OUT,'cb-preview-2-mini-translation-first-carmen.png'))

# ---------- 3 Results ----------
W,H=1240,780
img,d=canvas(W,H)
tx(d,36,28,'通話結束 — 結果與 AI 會議紀要',24,True)
chip(d,980,30,'結果畫面（長成 A 的右欄）',TEALBG,TEAL,12,True)
# left transcript
rr(d,(36,84,640,600),16,fill=CARD,outline=LINE)
tx(d,60,102,'逐字稿＋翻譯',16,True); tx(d,60,130,'譯文較大較深、原文小字在下，掃讀先看譯文',12,False,MUT)
rows=[('10:02',"Let's confirm the ship date first.",'我們先確認出貨日期。'),
      ('10:03','Air freight is possible if needed.','需要時可以改空運。'),
      ('10:05','Please send the packing list today.','請今天寄出裝箱單。')]
yy=168
for t,orig,trans in rows:
    tx(d,60,yy,t,12,True,TEAL); tx(d,120,yy-4,trans,18,True); tx(d,120,yy+26,orig,12,False,MUT); yy+=78
rr(d,(60,520,616,576),12,fill=(243,239,228),outline=LINE)
tx(d,80,534,'狀態：AI 紀要生成中… → 已完成（右欄）',13,True,TEAL)
# right minutes
rr(d,(664,84,1204,600),16,fill=CARD,outline=LINE)
tx(d,688,102,'AI 會議紀要',16,True); chip(d,1050,100,'AI 已生成',TEALBG,TEAL,11,True)
secs=[('重點',['出貨日期待確認','空運為備案']),('決議',['先確認日期再決定運輸方式']),('待辦',['今天寄出裝箱單']),('待確認',['加急費用由誰負擔'])]
yy=142
for title,items in secs:
    tx(d,688,yy,title,14,True,TEAL); yy+=26
    for it in items: tx(d,706,yy,'• '+it,14); yy+=26
    yy+=12
# fallback strip
rr(d,(36,620,1204,676),12,fill=(255,248,225),outline=(238,214,150))
tx(d,56,632,'無 Key／離線／AI 失敗時：右欄改顯示「本機重點節錄（非 AI 會議紀要）」，明標來源，不冒充 AI。',13,True,(122,82,10))
# export buttons in caption area? place above caption right
caption(d,W,H,'新版預覽 3/3｜結果與紀要畫面','匯出：逐字稿／AI 紀要／音檔（依套餐）。紀要結束後才看，通話中不佔注意力。設計預覽圖，非實機截圖。')
for i,lab in enumerate(['匯出逐字稿','匯出紀要','匯出音檔']):
    x=820+i*132
    rr(d,(x,H-58,x+120,H-22),10,fill=TEAL if i==1 else CARD,outline=TEAL if i==1 else LINE)
    tx(d,x+18,H-49,lab,13,True,(255,255,255) if i==1 else INK)
img.save(os.path.join(OUT,'cb-preview-3-results-carmen.png'))
print('done')
