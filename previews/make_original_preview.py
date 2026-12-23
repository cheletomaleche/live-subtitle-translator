from PIL import Image, ImageDraw, ImageFont
import textwrap

S=2
W,H=820*S,240*S
CAP=56*S
img=Image.new('RGB',(W,H+CAP),(238,234,222))
d=ImageDraw.Draw(img,'RGBA')
reg='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
bold='/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'
def F(sz,b=False): return ImageFont.truetype(bold if b else reg, sz*S, index=4)
# window container rgba(18,20,26,224), radius14, border white 38
d.rounded_rectangle([0,0,W-1,H-1],radius=14*S,fill=(18,20,26,224),outline=(255,255,255,90),width=1*S)
def btn(x,y,w,h,text,fill=(255,255,255,22),color=(240,242,245),arrow=False):
    d.rounded_rectangle([x*S,y*S,(x+w)*S,(y+h)*S],radius=6*S,fill=fill,outline=(255,255,255,70),width=1*S)
    f=F(12)
    tw=d.textlength(text,font=f)
    tx=x+8 if arrow else x+(w-tw/S)/2
    d.text((tx*S,(y+5)*S),text,font=f,fill=color)
    if arrow:
        ax=x+w-16
        d.polygon([(ax*S,(y+11)*S),((ax+8)*S,(y+11)*S),((ax+4)*S,(y+16)*S)],fill=(200,205,215))
# top bar y=10, controls ~26 high (padding 4 + 12px font)
y=10; h=26
d.ellipse([14*S,(y+6)*S,26*S,(y+18)*S],fill=(58,122,254))
d.text((30*S,(y+5)*S),'即時翻譯字幕',font=F(12,True),fill=(154,164,184))
btn(116,y,118,h,'繁體中文 (zh-TW)',arrow=True)
btn(240,y,168,h,'5 逐字稿＋翻譯（不存音檔）',arrow=True)
btn(414,y,62,h,'▶ 開始',fill=(31,139,76,255),color=(255,255,255))
btn(500,y,86,h,'匯出紀錄'); btn(592,y,48,h,'清除'); btn(646,y,58,h,'設定')
btn(710,y,28,h,'—'); btn(744,y,28,h,'□'); btn(778,y,28,h,'×')
# minutes notice
notice='AI 會議紀要：套餐 2/3/4/5 結束時逐字稿會送到你選的 AI 供應商產生紀要，可能產生 API 費用；套餐 4/5 不存音檔不代表逐字稿不送出本機；套餐 1 不產生紀要。'
# wrap by width
lines=[]; cur=''
for ch in notice:
    if d.textlength(cur+ch,font=F(11))/S>792:
        lines.append(cur);cur=ch
    else: cur+=ch
if cur: lines.append(cur)
yy=44
for ln in lines:
    d.text((14*S,yy*S),ln,font=F(11),fill=(251,191,36)); yy+=16
# welcome hint
hint='點擊「▶ 開始」即可擷取 Zoom / Teams / 瀏覽器等任何系統音訊並即時顯示翻譯字幕。'
d.text((14*S,(yy+18)*S),hint,font=F(14),fill=(142,150,168))
# status
d.text((14*S,(240-24)*S),'就緒（請先至設定輸入 Gemini API Key）',font=F(11),fill=(142,150,168))
# resize grip
for i in range(3):
    d.line([((820-14-i*4)*S,(240-8)*S),((820-8)*S,(240-14-i*4)*S)],fill=(142,150,168),width=1*S)
# caption
d.text((14*S,(H+12*S)),'Carmen｜原介面預覽（v1.4.0，820×240 深色半透明浮動窗）',font=F(15,True),fill=(40,38,32))
d.text((14*S,(H+34*S)),'依 overlay_ui.py／i18n.py 現行版面重繪；本機無 PySide6，非實機截圖。預設套餐 5、目標語言繁體中文。',font=F(12),fill=(90,86,76))
out='/home/hatch/workspace/projects/live-subtitle-translator/previews/original-ui-v1.4.0-carmen.png'
img.save(out)
print(out, img.size, lines)
