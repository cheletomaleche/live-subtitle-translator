from PIL import Image, ImageDraw, ImageFont
S=2; W,H=1240,980
reg='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
bold='/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'
def F(sz,b=False): return ImageFont.truetype(bold if b else reg, sz*S, index=4)
CANVAS=(238,235,245); SURF=(255,255,255); SOFT=(246,244,250); MUTEDBG=(226,220,240)
INK=(27,28,30); SEC=(82,83,87); MUT=(124,125,130); VIO=(109,40,217); VIOBG=(237,231,254); RED=(185,28,28)
img=Image.new('RGB',(W*S,H*S),CANVAS); d=ImageDraw.Draw(img,'RGBA')
def rr(box,r,fill=None,outline=None,width=1):
    d.rounded_rectangle([box[0]*S,box[1]*S,box[2]*S,box[3]*S],radius=r*S,fill=fill,outline=outline,width=width*S)
def tx(x,y,s,sz=14,b=False,color=INK): d.text((x*S,y*S),s,font=F(sz,b),fill=color)
def chip(x,y,s,fill,fg,sz=11,b=False):
    w=d.textlength(s,font=F(sz,b))/S+18; rr((x,y,x+w,y+24),12,fill=fill); tx(x+9,y+4,s,sz,b,fg); return w

tx(36,26,'通話中小視窗 — 只跑所選 package 的即時內容',24,True)
tx(36,62,'先選 package；通話／錄音擷取中，小視窗只顯示該 package 說的即時翻譯或逐字稿。翻譯／逐字稿小視窗頂部常駐即時 Token in／out 與呼叫次數，隨每次呼叫更新。',13,False,SEC)

def mini(y,label,rec,body,token=None):
    tx(36,y,label,14,True,VIO)
    rr((36,y+28,1204,y+232),16,fill=SURF,outline=MUTEDBG,width=2)
    if rec:
        d.ellipse([60*S,(y+50)*S,74*S,(y+64)*S],fill=RED)
        tx(82,y+46,'錄音中 12:34',12,True,RED)
    else:
        tx(60,y+46,'擷取中 12:34（不存音檔）',12,True,SEC)
    chip(1000,y+42,'置頂：開',SOFT,SEC)
    rr((1108,y+42,1178,y+66),12,fill=RED); tx(1126,y+46,'停止',12,True,(255,255,255))
    if token:
        rr((60,y+76,1180,y+108),10,fill=SOFT,outline=MUTEDBG,width=1)
        tx(76,y+83,'即時用量',11,True,VIO)
        tx(150,y+83,token,12,True,INK)
        tx(1010,y+83,'每次呼叫即時更新',11,False,SEC)
        body(y+36)
    else:
        body(y)

def body_trans(y):
    chip(240,y+6,'譯文為主',VIO,(255,255,255),11,True)
    chip(336,y+6,'原文＋譯文',SOFT,SEC)
    tx(60,y+82,'上一句譯文淡出，不搶注意力……',12,False,MUT)
    tx(60,y+108,'我們先確認出貨日期，再決定要不要加急空運。',30,True,INK)
    tx(60,y+156,"Let's confirm the ship date first, then decide on air freight.",11,False,MUT)
def body_tr(y):
    chip(240,y+6,'只跑逐字稿',VIO,(255,255,255),11,True)
    tx(60,y+82,'上一句逐字稿淡出……',12,False,MUT)
    tx(60,y+108,"Let's confirm the ship date first, then decide",26,True,INK)
    tx(60,y+146,'on air freight.',26,True,INK)
def body_rec(y):
    chip(240,y+42,'只錄音',VIO,(255,255,255),11,True)
    tx(60,y+104,'● 錄音中 — 這個 package 沒有逐字稿與翻譯，小視窗不假裝有字幕。',20,True,INK)
    tx(60,y+144,'結束後在結果畫面匯出音檔。',13,False,SEC)

mini(104,'套餐 3／5（有翻譯）— 注意力在譯文，頂部常駐即時用量',True,body_trans,token='Token in 12,480　·　out 3,210　·　呼叫 42 次')
mini(372,'套餐 2／4（只需逐字稿）— 小視窗只跑逐字稿，頂部常駐即時用量',True,body_tr,token='Token in 8,940　·　out 2,105　·　呼叫 31 次')
mini(640,'套餐 1（只錄音）— 只顯示錄音狀態（無 AI 呼叫，不顯示 Token）',True,body_rec)

tx(36,H-56,'新版預覽 2/3（修訂）｜迷你字幕窗（B）— package 決定內容、War Room lavender 系統色',15,True)
tx(36,H-30,'翻譯／逐字稿小視窗頂部常駐即時 Token in／out＋呼叫次數（本次 session 累計，隨呼叫變化，不顯示金額）；套餐 1 無 AI 呼叫故不顯示。套餐 4／5 頂欄「擷取中（不存音檔）」。設計預覽圖，非實機截圖。',12,False,SEC)
out='/home/hatch/workspace/projects/live-subtitle-translator/previews/cb-preview-2-mini-translation-first-carmen.png'
img.save(out); print(out)
