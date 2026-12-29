#!/usr/bin/env python3
"""
VO-22 V7 LAYOUT-LOCKED reconstruction (V7.2).
Baseline geometry measured pixel-exact from vo-22-final-polish-v6.mp4 frames
+ supplied kit reference sheets (V6 editable script was not recoverable;
geometry reproduced from V6 frames per READ-FIRST fallback).
Layout locked to V6: panel/inset, logo, icon card, text slots, end card.
Corrections only: icon artwork (4 new), text wording/order, animation quality,
Bengali shaping (HarfBuzz), contrast, voice-synced timing measured from the
original audio (pause/dip anchors + syllable-nuclei peaks in chunk spans).
V7.1: shared-baseline straight lines; purple brand band behind panel light
captions; stronger full-mode purple gradient; faster reveal; keyword icon
windows. V7.2: full shade kept at bottom; no white captions (gold on shade);
title block lowered into shade so product stays clear. V7.3: panel mode also full purple shade (no light bg anywhere); all panel captions gold on shade. V7.4: white icon card box and logo plate removed entirely; icons sit directly on grading (no white shade under icons), slightly larger for clarity. V7.6: icons lowered further toward caption/grading per user (per-segment product-safe depth). V7.8 per user: grading lowered to text zone only (starts y1260, was y1000 - no excess grading rising high); icons lowered close to captions (bottom ~1360, small gap) wherever product-safe, product-limited exceptions stay above kettle/box tops. V7.7 per user: ONE unified icon line (cy~1150 close above captions; cx centre/left only where held kettle occupies centre; glass-body single segment, no mid-jump); text flash bug fixed (fade-out ran before end then popped back to alpha 1.0 at end) -> clean sequential fade-out before each chunk end (no pop-back, no overlapping double captions); smoother reveals (word 0.26s, blur 2.5, dy 7; icon entrance 0.30s no overshoot, exit 0.25s). V7.5 per user: panel/inset frame REMOVED entirely - whole video full-bleed like the full-mode reference, purple grading at bottom, all captions gold on grading; icons placed in grading zone at per-segment product-safe anchors (left over dark shawl, last two centre over dress), never over kettle/box.
Original audio copied untouched; single moov + faststart.
"""
import os, sys, json, math, subprocess, csv
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import freetype, uharfbuzz as hb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GD = os.path.join(ROOT, "google_drive")
KIT = os.path.join(ROOT, "work/kit_extract")
ICONS = os.path.join(KIT, "assets/icons")
LOGO = os.path.join(KIT, "assets/logo/premium-shop.png")
FONT_B = os.path.join(KIT, "fonts/HindSiliguri-Bold.ttf")
FONT_R = os.path.join(KIT, "fonts/HindSiliguri-Regular.ttf")
FFMPEG = os.path.join(ROOT, "work/ffmpeg")
ORIG = os.path.join(GD, "vo-22.mp4")
OUT = os.path.join(ROOT, "exports/vo-22-final-polish-v7-layout-locked.mp4")
CSV_OUT = os.path.join(ROOT, "exports/HOOK-TIMINGS-v7.csv")
W, H, FPS = 1080, 1620, 30

# ---------- measured V6 geometry ----------
PANEL_BG = (240, 236, 247)
INSET = (50, 36, 980, 1080, 30)          # x,y,w,h,r ; video: orig scaled 980/1080, top crop
CARD = (416, 1131, 248, 248, 30)         # x,y,w,h,r
LOGO_FULL_PLATE = (838, 44, 202, 76, 18)
LOGO_PANEL_PLATE = (812, 56, 202, 76, 18)  # measured offset (-26,+12)
GOLD = (253, 222, 101)
CORAL = (245, 119, 101)
PLUM = (74, 52, 110)
END_BG_INNER = (85, 21, 121); END_BG_OUTER = (23, 8, 36)
END_PLATE = (313, 290, 454, 172, 36)
END_BUTTON = (200, 880, 680, 150, 48)
END_BUTTON_FILL = (102, 17, 148)
FULL_BUTTON = (348, 1338, 382, 122, 36)
GRAD_PROFILE = [(0,0.0),(1260,0.0),(1330,0.30),(1400,0.58),(1470,0.78),(1540,0.90),(1620,0.96)]  # V7.8: grading only behind text zone, not rising to waist
GRAD_COLOR = (33, 15, 49)
GRAD_COLOR_TOP = (108, 17, 156)  # Premium Shop purple at top of grading
PANEL_TEXT_BOTTOM = 1457   # gold ink bottom measured
PANEL_SUP_BOTTOM = 1452
FULL_GOLD_BOTTOM = 1452
FULL_WHITE_BOTTOM = 1444

# ---------- timing (measured from audio) ----------
# mode cuts (hard, as V6) at corrected cue onsets; crossfades where V6 faded
T_FULL1 = 10.69; T_PANEL2 = 19.28; T_FULL2 = 37.47; T_PANEL3 = 39.25; T_FULL3 = 43.31; T_END = 47.93
XFADE_FULL2 = 0.0  # hard cut: source footage has its own wipe ~37.8-39s (also in V6)
XFADE_END = 0.30

def mode_at(t):
    # V7.5: panel frame removed per user - full-bleed grading layout throughout
    if t < T_END: return "full"
    return "end"

# text chunks: (onset, end, style, text)  end = fade-out start (next onset / sentence end)
CHUNKS = [
 (1.65,2.31,"gold","এই শীতে"),
 (2.31,2.85,"gold","আপনার বাবা-মা"),
 (2.85,3.90,"gold","কিংবা ছোট শিশুর জন্য"),
 (3.90,4.42,"gold","হঠাৎ যদি"),
 (4.42,5.33,"gold","গরম পানির দরকার পড়ে"),
 (5.65,7.39,"plum","তাহলে কি"),
 (7.39,7.90,"plum","চুলায়"),
 (7.90,9.88,"plum","পানি গরম"),
 (9.88,10.69,"coral","করবেন?"),
 (10.69,12.11,"white","এখন এত ঝামেলা"),
 (12.11,12.72,"gold","কেন নিবেন?"),
 (12.72,15.37,"white","কারণ আপনাদের সব ঝামেলা সহজ করতে"),
 (15.37,16.67,"gold","প্রিমিয়াম শপ নিয়ে এলো"),
 (16.67,17.33,"title","PRESTIGE"),
 (17.33,19.28,"white","স্মার্ট শেপের ইলেকট্রিক কেটলি"),
 (19.28,22.76,"plum","গ্লাস বডি হওয়ায়"),
 (22.76,24.48,"plum","বাইরে থেকেই আপনি দেখতে পারবেন"),
 (24.48,25.99,"plum","ভেতরে পানি ফুটছে কিনা"),
 (26.30,27.71,"gold","মাত্র দুই থেকে তিন মিনিটে"),
 (27.71,28.62,"plum","পানি দিয়ে"),
 (28.62,30.49,"gold","সুইচ অন করলেই পেয়ে যাবেন"),
 (30.49,31.55,"gold","ফুটন্ত গরম পানি"),
 (31.55,33.60,"plum","সেই সাথে আপনার পানি গরম দিয়ে"),
 (33.60,36.40,"plum","দাঁড়িয়ে থাকার ঝামেলা এড়াতে"),
 (36.40,37.47,"gold","অটো অফ-অন সুইচ"),
 (37.47,39.25,"white","আর এখন শুধু আপনার সময় নয়"),
 (39.25,40.67,"plum","ইনভার্টার থাকায় আপনার"),
 (40.67,43.12,"gold","বিদ্যুৎ খরচও সাশ্রয় হবে"),
 (43.31,44.36,"white","তাই আর দেরি না করে"),
]
# icons on grading, full-bleed (V7.5): (file, in, fade_out_end, cx, cy, size)
# anchors measured per segment from original frames so icons never cover kettle/box:
# left over dark shawl for most; centre over dress for the two energy segments
# (39.25-43.12) where box (left) and kettle (right) fill the bottom corners.
ICON_SEGS = [
 ("01-snowflake.png",1.65,2.31,540,1260,195),
 ("02-family.png",2.31,3.90,540,1270,195),
 ("hot-water-clear.png",4.42,5.33,540,1150,200),
 ("03-stove.png",7.39,9.05,540,1175,200),
 ("glass-body-detail.png",19.28,25.99,195,1150,190),
 ("06-stopwatch.png",26.30,27.90,195,1260,200),
 ("07-power-switch.png",28.62,30.49,195,1260,200),
 ("hot-water-clear.png",30.49,33.60,195,1150,200),
 ("06-stopwatch.png",33.60,36.40,195,1260,200),
 ("auto-off-switch.png",36.40,37.47,195,1220,200),
 ("09-energy-saving.png",39.25,40.67,540,1125,200),
 ("energy-saving-power.png",40.67,43.12,540,1140,200),
]
CLICK_T = 45.72       # spoken ক্লিক onset (dip resume 45.72)
ORDER_T = 44.36       # spoken অর্ডার onset (button reveal)
CURSOR_IN_T = 45.20   # cursor starts entering from right edge

# ---------- easing ----------
def clamp01(x): return max(0.0, min(1.0, x))
def ease_out(p): p=clamp01(p); return 1-(1-p)**3
def ease_out_back(p):
    p=clamp01(p); c1=1.70158; c3=c1+1
    return 1+c3*(p-1)**3+c1*(p-1)**2

# ---------- Bengali text rendering (HarfBuzz shaping + FreeType raster) ----------
_font_cache={}
def _faces(path):
    if path not in _font_cache:
        _font_cache[path]=(freetype.Face(path), hb.Font(hb.Face(hb.Blob.from_file_path(path))))
    return _font_cache[path]
def text_mask(text, path, size, tracking=0.0):
    face, hbfont = _faces(path)
    face.set_char_size(int(size*64))
    upem=face.units_per_EM
    buf=hb.Buffer(); buf.add_str(text); buf.guess_segment_properties(); hb.shape(hbfont,buf)
    infos=buf.glyph_infos; poss=buf.glyph_positions
    scale=size/upem; track=tracking*size
    adv=[p.x_advance*scale for p in poss]
    total=sum(adv)+track*(len(adv)-1 if adv else 0)
    pad=size
    Wd=int(math.ceil(total))+pad*2; Ht=size*3
    canvas=np.zeros((Ht,Wd),dtype=np.float32)
    penx=float(pad); baseline=size*2
    for inf,pos,a in zip(infos,poss,adv):
        face.load_glyph(inf.codepoint)
        bm=face.glyph.bitmap; w=bm.width; h=bm.rows
        if w>0 and h>0:
            pitch=bm.pitch
            arr=np.array(bm.buffer,dtype=np.uint8)
            try:
                alpha=arr.reshape(h,abs(pitch))[:,:w].astype(np.float32)/255.0
            except Exception:
                alpha=np.zeros((h,w),dtype=np.float32)
            if pitch<0: alpha=alpha[::-1]
            ox=int(round(penx+pos.x_offset*scale))+face.glyph.bitmap_left
            oy=int(round(baseline-pos.y_offset*scale))-face.glyph.bitmap_top
            y0,y1=max(0,oy),min(Ht,oy+h); x0,x1=max(0,ox),min(Wd,ox+w)
            if y1>y0 and x1>x0:
                canvas[y0:y1,x0:x1]=np.maximum(canvas[y0:y1,x0:x1],alpha[y0-oy:y1-oy,x0-ox:x1-ox])
        penx+=a+track
    return canvas, baseline

def mask_to_rgba(mask, baseline, color, shadow_rgb, shadow_alpha, shadow_off=(4,5), shadow_blur=4):
    # trim to ink bbox (+pad for shadow)
    ys,xs=np.where(mask>0.02)
    if len(ys)==0: return Image.new("RGBA",(1,1),(0,0,0,0)),(0,0,0,0),0
    y0,y1,x0,x1=ys.min(),ys.max(),xs.min(),xs.max()
    pad=shadow_blur*2+8
    cy0,cy1=max(0,y0-pad),y1+pad+6; cx0,cx1=max(0,x0-pad),x1+pad+6
    sub=mask[cy0:cy1+1,cx0:cx1+1]
    ink_rect=(x0-cx0,y0-cy0,x1-cx0,y1-cy0)
    a_img=Image.fromarray((np.clip(sub,0,1)*255).astype(np.uint8),"L")
    # shadow
    sh=Image.new("RGBA",a_img.size,shadow_rgb+(0,))
    sh_a=a_img.point(lambda v:int(v*shadow_alpha)).filter(ImageFilter.GaussianBlur(shadow_blur))
    sh_canvas=Image.new("RGBA",a_img.size,(0,0,0,0))
    sh_canvas.paste(sh,(shadow_off[0],shadow_off[1]),sh_a)
    # main text
    txt=Image.new("RGBA",a_img.size,color+(0,))
    txt.putalpha(a_img)
    sh_canvas.alpha_composite(txt)
    return sh_canvas, ink_rect, baseline-cy0

STYLE_DEF={
 "gold":  dict(path=FONT_B,size=68,color=GOLD,shadow=(105,98,120),salpha=0.55,soff=(4,5),sblur=4,bottom=PANEL_TEXT_BOTTOM,tracking=0.0),
 "coral": dict(path=FONT_B,size=68,color=CORAL,shadow=(105,98,120),salpha=0.5,soff=(4,5),sblur=4,bottom=1455,tracking=0.0),
 "plum":  dict(path=FONT_B,size=54,color=PLUM,shadow=(196,190,212),salpha=0.8,soff=(3,4),sblur=3,bottom=PANEL_SUP_BOTTOM,tracking=0.0),
 "white": dict(path=FONT_R,size=48,color=(255,255,255),shadow=(35,20,50),salpha=0.80,soff=(3,5),sblur=5,bottom=FULL_WHITE_BOTTOM,tracking=0.0),
 "title": dict(path=FONT_B,size=66,color=(255,255,255),shadow=(30,18,45),salpha=0.72,soff=(3,5),sblur=5,bottom=1472,tracking=0.10),
}
def style_for(chunk_style, mode):
    st=dict(STYLE_DEF[chunk_style])
    if chunk_style=="plum":
        st.update(color=GOLD,size=62,bottom=FULL_GOLD_BOTTOM)  # no plum/white on grading: gold on shade (all modes)
    if chunk_style=="coral":
        st["bottom"]=FULL_GOLD_BOTTOM
    if mode=="full":
        if chunk_style=="gold": st["bottom"]=FULL_GOLD_BOTTOM
        if chunk_style=="plum": st["bottom"]=FULL_WHITE_BOTTOM
        if chunk_style=="white": st.update(color=GOLD,path=FONT_B,size=54,bottom=FULL_GOLD_BOTTOM)  # no white captions: gold on full shade
    return st

_word_cache={}
def word_layer(word, st):
    key=(word,st["path"],st["size"],st["color"],st["tracking"],st["shadow"],st["salpha"],st.get("soff"),st.get("sblur"))
    if key in _word_cache: return _word_cache[key]
    mask,base=text_mask(word, st["path"], st["size"], st["tracking"])
    img,ink,base_y=mask_to_rgba(mask, base, st["color"], st["shadow"], st["salpha"], st["soff"], st["sblur"])
    _word_cache[key]=(img,ink,base_y)
    return img,ink,base_y

def syllables(word):
    vowels_signs=set("ািীুূৃেৈোৌ")
    indep=set("অআইঈউঊঋএঐওঔ")
    virama="্"; n=0; i=0; chars=list(word)
    L=len(chars)
    while i<L:
        c=chars[i]
        if c in vowels_signs: n+=1; i+=1; continue
        if c in indep: n+=1; i+=1; continue
        if c==virama: i+=1; continue
        # consonant cluster: skip conjuncts (cons+virama)+
        j=i
        while j+1<L and chars[j+1]==virama:
            j+=2
        nxt=chars[j+1] if j+1<L else ""
        if nxt in vowels_signs or nxt in indep:
            i=j+1; continue        # vowel counted next iteration
        elif nxt=="-":
            i=j+1; continue        # coda, no nucleus
        else:
            n+=1; i=j+1; continue  # inherent vowel
    return max(1,n)

# syllable weights verified from audio-peak alignment (fallback: syllables())
WORD_WEIGHTS={"এই":1,"শীতে":2,"আপনার":2,"বাবা-মা":3,"কিংবা":2,"ছোট":2,"শিশুর":2,"জন্য":2,
"হঠাৎ":2,"যদি":2,"গরম":2,"পানির":2,"দরকার":2,"পড়ে":2,"তাহলে":3,"কি":1,"চুলায়":2,"পানি":2,
"করবেন?":2,"এখন":2,"এত":1,"ঝামেলা":3,"কেন":1,"নিবেন?":2,"কারণ":2,"আপনাদের":3,"সব":1,
"সহজ":2,"করতে":2,"প্রিমিয়াম":3,"শপ":1,"নিয়ে":2,"এলো":2,"স্মার্ট":1,"শেপের":2,"ইলেকট্রিক":3,
"কেটলি":2,"গ্লাস":1,"বডি":2,"হওয়ায়":2,"বাইরে":2,"থেকেই":2,"আপনি":2,"দেখতে":2,"পারবেন":3,
"ভেতরে":2,"ফুটছে":2,"কিনা":2,"মাত্র":2,"দুই":1,"থেকে":2,"তিন":1,"মিনিটে":2,"দিয়ে":2,
"সুইচ":2,"অন":1,"করলেই":2,"পেয়ে":2,"যাবেন":2,"ফুটন্ত":2,"সেই":1,"সাথে":2,"দাঁড়িয়ে":2,
"থাকার":2,"এড়াতে":3,"অটো":2,"অফ-অন":2,"সুইচ":2,"আর":1,"শুধু":2,"সময়":2,"নয়":1,
"ইনভার্টার":3,"থাকায়":2,"বিদ্যুৎ":2,"খরচও":2,"সাশ্রয়":2,"হবে":2,"তাই":1,"দেরি":2,"না":1,"করে":2}

# ---------- refined word onsets: syllable weights + peaks in chunk span ----------
WORD_ONSETS={}
try:
    _peaks=[p[0] for p in json.load(open(os.path.join(ROOT,"work/peaks.json")))]
    for _idx,(_on,_en,_sty,_tx) in enumerate(CHUNKS):
        _words=_tx.split(" ")
        _weights=[WORD_WEIGHTS.get(_w, syllables(_w)) for _w in _words]
        _next=CHUNKS[_idx+1][0] if _idx+1<len(CHUNKS) else _en
        _span_end=min(_next,_en+0.30)
        _pk=[p for p in _peaks if _on-0.03<=p<_span_end]
        _tot=sum(_weights); _ons=[_on]
        if len(_words)>1 and _tot>0 and len(_pk)>=_tot:
            _cum=0
            for _wi in range(1,len(_words)):
                _cum+=_weights[_wi-1]
                _ons.append(_pk[min(_cum,len(_pk)-1)]-0.06)
        elif len(_words)>1 and _tot>0:
            _rate=min(0.20,max(0.10,(_en-_on)*0.88/_tot))
            _cum=0
            for _wi in range(1,len(_words)):
                _cum+=_weights[_wi-1]
                _ons.append(_on+_cum*_rate)
            if _ons[-1]>_en-0.15:
                _sc=max(0.05,(_en-0.15-_on))/max(0.01,_ons[-1]-_on)
                _ons=[_on]+[_on+(t-_on)*_sc for t in _ons[1:]]
        _fixed=[]; _prev=_on-1
        for _wi,_t in enumerate(_ons):
            _t=max(_t,_on if _wi==0 else _prev+0.06); _t=min(_t,_en-0.03)
            _fixed.append(round(_t,3)); _prev=_t
        _fixed[0]=_on
        WORD_ONSETS[_idx]=_fixed
    print("word onsets refined for",len(WORD_ONSETS),"chunks")
except Exception as _e:
    print("word onset refinement unavailable:",_e)
    WORD_ONSETS={}

def chunk_word_onsets(text, onset, end, idx=None):
    words=text.split(" ")
    if idx is not None and idx in WORD_ONSETS and len(WORD_ONSETS[idx])==len(words):
        return list(zip(words,WORD_ONSETS[idx]))
    syl=[syllables(w) for w in words]
    total=sum(syl); span=max(0.1,end-onset)
    r=min(0.20,max(0.12,(span*0.85)/max(total,1)))
    out=[]; cum=0
    for w,s in zip(words,syl):
        out.append((w,onset+cum*r)); cum+=s
    return out

def blur_alpha(img, radius):
    if radius<=0.05: return img
    r,g,b,a=img.split()
    a=a.filter(ImageFilter.GaussianBlur(radius))
    return Image.merge("RGBA",(r,g,b,a))

def paste_centered_bottom(frame, layer, ink, cx, ink_bottom, alpha_mul=1.0, dy=0, scale=1.0):
    # layer RGBA with ink rect; paste so ink center-x=cx, ink bottom=ink_bottom+dy
    img=layer
    if alpha_mul<0.999:
        r,g,b,a=img.split(); a=a.point(lambda v:int(v*alpha_mul)); img=Image.merge("RGBA",(r,g,b,a))
    if scale!=1.0:
        nw=max(1,int(round(img.width*scale))); nh=max(1,int(round(img.height*scale)))
        img2=img.resize((nw,nh),Image.LANCZOS)
        # scale ink rect around ink center
        icx=(ink[0]+ink[2])/2*scale; ibot=ink[3]*scale
        px=int(round(cx-icx)); py=int(round(ink_bottom+dy-ibot))
        frame.alpha_composite(img2,(px,py)); return
    icx=(ink[0]+ink[2])/2; ibot=ink[3]
    px=int(round(cx-icx)); py=int(round(ink_bottom+dy-ibot))
    frame.alpha_composite(img,(px,py))

def paste_baseline(frame, layer, ink, base_y, cx, baseline_target, alpha_mul=1.0, dy=0, scale=1.0):
    # all words share one baseline -> straight text lines
    img=layer
    if alpha_mul<0.999:
        r,g,b,a=img.split(); a=a.point(lambda v:int(v*alpha_mul)); img=Image.merge("RGBA",(r,g,b,a))
    icx=(ink[0]+ink[2])/2; by=base_y
    if scale!=1.0:
        nw=max(1,int(round(img.width*scale))); nh=max(1,int(round(img.height*scale)))
        img=img.resize((nw,nh),Image.LANCZOS); icx*=scale; by*=scale
    px=int(round(cx-icx)); py=int(round(baseline_target+dy-by))
    frame.alpha_composite(img,(px,py))

def draw_chunk(frame, chunk, t, mode, idx=None):
    onset,end,style_name,text=chunk
    if t<onset or t>=end+0.22: return
    st=style_for(style_name,mode)
    words=chunk_word_onsets(text,onset,end,idx)
    layers=[word_layer(w,st) for w,_ in words]
    space_w=st["size"]*0.30
    total_w=sum((ink[2]-ink[0]+1) for _l,ink,_b in layers)+space_w*(len(words)-1)
    fit=1.0
    if total_w>980: fit=980/total_w
    widths=[(ink[2]-ink[0]+1)*fit for _l,ink,_b in layers]
    group_w=sum(widths)+space_w*fit*(len(words)-1)
    x_cursor=540-group_w/2
    # V7.7 flash fix: clean SEQUENTIAL fade - old text fades out 0.15s BEFORE end,
    # next chunk reveals at its onset. (Old code: faded before end, then popped
    # back to alpha 1.0 at t=end -> flash; post-end crossfade overlapped both
    # centred captions -> garbled double text. Sequential avoids both.)
    fade_out=clamp01((end-t)/0.15) if t<end else 0.0
    for (w,won),(img,ink,base_y),ww in zip(words,layers,widths):
        p=ease_out((t-won)/0.26)  # V7.7: slower, smoother word reveal (was 0.16 flashy)
        if p<=0:
            x_cursor+=ww+space_w*fit; continue
        blur_r=(1-p)*2.5
        dy=(1-p)*7
        sc=(1.02-0.02*p)*fit
        a=p*fade_out
        if a>0.003:
            lay=blur_alpha(img,blur_r) if blur_r>0.2 else img
            ink_cx=x_cursor+ww/2
            paste_baseline(frame,lay,ink,base_y,ink_cx,st["bottom"]-int(0.16*st["size"]),alpha_mul=a,dy=dy,scale=sc)
        x_cursor+=ww+space_w*fit

# ---------- static layers ----------
def rounded_mask(w,h,r):
    m=Image.new("L",(w,h),0); d=ImageDraw.Draw(m); d.rounded_rectangle([0,0,w-1,h-1],radius=r,fill=255); return m
INSET_MASK=rounded_mask(INSET[2],INSET[3],INSET[4])
def gradient_layer():
    ys=np.arange(H)
    pts=GRAD_PROFILE; xp=[p[0] for p in pts]; fp=[p[1] for p in pts]
    alpha=np.interp(ys,xp,fp)
    arr=np.zeros((H,W,4),dtype=np.uint8)
    _tt=np.clip(ys/1620.0,0,1)
    _top=np.array(GRAD_COLOR_TOP,dtype=np.float32); _bot=np.array(GRAD_COLOR,dtype=np.float32)
    _col=(_top[None,:]*(1-_tt[:,None])+_bot[None,:]*_tt[:,None]).astype(np.uint8)
    arr[:,:,0]=_col[:,0][:,None]; arr[:,:,1]=_col[:,1][:,None]; arr[:,:,2]=_col[:,2][:,None]
    arr[:,:,3]=np.repeat((alpha*255).astype(np.uint8)[:,None],W,axis=1)
    return Image.fromarray(arr,"RGBA")
GRADIENT=gradient_layer()
def _panel_bg():
    yy=np.arange(H,dtype=np.float32)
    tt=yy/(H-1)
    top=np.array((108,17,156),dtype=np.float32); bot=np.array((33,15,49),dtype=np.float32)
    col=(top[None,:]*(1-tt[:,None])+bot[None,:]*tt[:,None]).astype(np.uint8)
    arr=np.repeat(col[:,None,:],W,axis=1)
    return Image.fromarray(arr,"RGB").convert("RGBA")
PANEL_BG_IMG=_panel_bg()
LOGO_IMG=Image.open(LOGO).convert("RGBA")
def _logo_layer(plate):
    x,y,w,h,r=plate
    layer=Image.new("RGBA",(W,H),(0,0,0,0))
    sh=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(sh)
    d.rounded_rectangle([x,y+5,x+w-1,y+h-1],radius=r,fill=(70,45,95,70))
    sh=sh.filter(ImageFilter.GaussianBlur(6))
    layer.alpha_composite(sh)
    d=ImageDraw.Draw(layer)
    d.rounded_rectangle([x,y,x+w-1,y+h-1],radius=r,fill=(243,239,244,255),outline=(198,188,208,255),width=2)
    lw,lh=LOGO_IMG.size
    layer.alpha_composite(LOGO_IMG,(x+(w-lw)//2,y+(h-lh)//2))
    return layer
LOGO_LAYERS={}
def draw_logo(frame, plate):
    x,y,w,h,r=plate
    lw,lh=LOGO_IMG.size
    frame.alpha_composite(LOGO_IMG,(x+(w-lw)//2,y+(h-lh)//2))
def card_layer():
    x,y,w,h,r=CARD
    img=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(img)
    d.rounded_rectangle([x,y+7,x+w-1,y+h-1],radius=r,fill=(90,75,120,55))
    img=img.filter(ImageFilter.GaussianBlur(10))
    d=ImageDraw.Draw(img)
    d.rounded_rectangle([x,y,x+w-1,y+h-1],radius=r,fill=(255,255,255,255))
    return img
CARD_LAYER=card_layer()
def _panel_band_layer():
    x0,y0,x1,y1=56,1348,1024,1510
    yy=np.arange(y0,y1+1,dtype=np.float32)
    tt=(yy-y0)/max(1.0,(y1-y0))
    ctop=np.array((120,25,165),dtype=np.float32); cbot=np.array(GRAD_COLOR,dtype=np.float32)
    col=ctop[None,:]*(1-tt[:,None])+cbot[None,:]*tt[:,None]
    prof=np.clip((yy-y0)/46.0,0,1)*np.clip((y1-yy)/46.0,0,1)*0.96
    xx=np.arange(x0,x1+1,dtype=np.float32)
    hx=np.sqrt(np.clip((xx-x0)/40.0,0,1)*np.clip((x1-xx)/40.0,0,1))
    sub=np.zeros((len(yy),len(xx),4),dtype=np.uint8)
    sub[:,:,0]=col[:,0][:,None].astype(np.uint8); sub[:,:,1]=col[:,1][:,None].astype(np.uint8); sub[:,:,2]=col[:,2][:,None].astype(np.uint8)
    sub[:,:,3]=(prof[:,None]*hx[None,:]*255).astype(np.uint8)
    layer=Image.new("RGBA",(W,H),(0,0,0,0))
    layer.paste(Image.fromarray(sub,"RGBA"),(x0,y0))
    return layer
PANEL_BAND=_panel_band_layer()
def panel_band_alpha(t):
    a=0.0
    for (_on,_en,_sty,_tx) in CHUNKS:
        if _sty not in ("gold","coral"): continue
        if not ((_on<10.69) or (19.28<=_on<37.47) or (39.25<=_on<43.31)): continue
        if _on-0.05<=t<_en: a=max(a,min(1.0,(t-(_on-0.05))/0.18))
        elif _en<=t<_en+0.18: a=max(a,1-(t-_en)/0.18)
    return a
ICON_CACHE={}
def icon_img(name,size=170):
    key=(name,size)
    if key not in ICON_CACHE:
        im=Image.open(os.path.join(ICONS,name)).convert("RGBA")
        # trim transparent padding so icon CONTENT fills `size` (clear visibility)
        bb=im.getchannel("A").getbbox()
        if bb:
            x0=max(0,bb[0]-6); y0=max(0,bb[1]-6); x1=min(im.width,bb[2]+6); y1=min(im.height,bb[3]+6)
            im=im.crop((x0,y0,x1,y1))
        im.thumbnail((size,size),Image.LANCZOS)
        ICON_CACHE[key]=im
    return ICON_CACHE[key]
def draw_icon(frame,t):
    for name,tin,tout,cx,cy,sz in ICON_SEGS:
        # V7.7 smoother: entrance [tin, tin+0.30] ease_out only (no overshoot pop),
        # tiny 8px settle; exit fade [tout-0.25, tout]
        if t<tin or t>=tout: continue
        p=(t-tin)/0.30
        alpha=1.0; scale=1.0; xoff=0.0
        if p<1:
            e=ease_out(p); alpha=ease_out(min(1.0,p*1.6)); scale=0.92+0.08*e; xoff=(1-e)*8
        if t>=tout-0.25:
            q=(t-(tout-0.25))/0.25; q=clamp01(q); alpha*=1-q; scale*=1-0.04*q
        if name=="auto-off-switch.png" and 36.75<=t<=36.95:
            pr=math.sin(math.pi*(t-36.75)/0.20); scale*=1-0.06*pr
        if alpha<=0.003: continue
        base=icon_img(name,sz)
        nw=max(1,int(round(base.width*scale))); nh=max(1,int(round(base.height*scale)))
        im=base.resize((nw,nh),Image.LANCZOS) if scale!=1.0 else base
        if alpha<0.999:
            r,g,b,a=im.split(); a=a.point(lambda v:int(v*alpha)); im=Image.merge("RGBA",(r,g,b,a))
        frame.alpha_composite(im,(int(cx-nw/2+xoff),int(cy-nh/2)))
def draw_panel_text(frame,t):
    for _i,ch in enumerate(CHUNKS):
        if ch[2] in ("gold","plum","coral") and ((1.65<=ch[0]<10.69) or (19.28<=ch[0]<37.47) or (39.25<=ch[0]<43.31)):
            if ch[0]<t<ch[1]+0.22: draw_chunk(frame,ch,t,"panel",_i)
def draw_full_text(frame,t):
    for _i,ch in enumerate(CHUNKS):
        if ch[0]<47.93:
            if ch[0]<t<ch[1]+0.18:
                if ch[2]=="title":
                    # PRESTIGE + ELECTRIC GLASS KETTLE (complete title, PRESTIGE anchor kept)
                    fake=(ch[0],ch[1],"title","PRESTIGE")
                    draw_chunk(frame,fake,t,"full",_i)
                    if t>=ch[0]:
                        gold=dict(STYLE_DEF["title"]); gold.update(path=FONT_B,size=36,color=GOLD,tracking=0.12,bottom=1520,shadow=(30,18,45),salpha=0.55)
                        lay,ink,base_y=word_layer("ELECTRIC GLASS KETTLE",gold)
                        p=ease_out((t-ch[0])/0.30)
                        fade=clamp01((ch[1]-t)/0.15) if t<ch[1] else 0.0
                        if p>0 and fade>0:
                            paste_baseline(frame,lay,ink,base_y,540,gold["bottom"]-int(0.16*gold["size"]),alpha_mul=p*fade,dy=(1-p)*7,scale=1.02-0.02*p)
                else:
                    draw_chunk(frame,ch,t,"full",_i)
# ---------- button / cursor / ripple ----------
BUTTON_TEXT_CACHE={}
def button_text_layer():
    if "x" not in BUTTON_TEXT_CACHE:
        st=dict(path=FONT_B,size=42,color=(255,255,255),shadow=(30,10,45),salpha=0.6,soff=(2,3),sblur=3,bottom=0,tracking=0.0)
        lay,ink,_by=word_layer("অর্ডার করুন",st)
        BUTTON_TEXT_CACHE["x"]=(lay,ink)
    return BUTTON_TEXT_CACHE["x"]
CART_IMG=None
def cart_img():
    global CART_IMG
    if CART_IMG is None:
        CART_IMG=Image.open(os.path.join(ICONS,"10-cart.png")).convert("RGBA").resize((72,72),Image.LANCZOS)
    return CART_IMG
CURSOR_IMG=Image.open(os.path.join(ICONS,"13-mouse-cursor.png")).convert("RGBA").resize((96,96),Image.LANCZOS)
CURSOR_TIP=(160/512*96,70/512*96)
def draw_button(frame,rect,scale=1.0):
    x,y,w,h,r=rect
    cx,cy=x+w/2,y+h/2
    def tx(v): return cx+(v-cx)*scale
    def ty(v): return cy+(v-cy)*scale
    layer=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(layer)
    sh=Image.new("RGBA",(W,H),(0,0,0,0)); ds=ImageDraw.Draw(sh)
    ds.rounded_rectangle([tx(x),ty(y)+6,tx(x+w-1),ty(y+h-1)],radius=max(2,int(r*scale)),fill=(45,15,70,90))
    sh=sh.filter(ImageFilter.GaussianBlur(8)); layer.alpha_composite(sh)
    d=ImageDraw.Draw(layer)
    d.rounded_rectangle([tx(x),ty(y),tx(x+w-1),ty(y+h-1)],radius=max(2,int(r*scale)),fill=END_BUTTON_FILL+(255,),outline=(232,185,212,255),width=max(1,int(3*scale)))
    frame.alpha_composite(layer)
    lay,ink=button_text_layer(); text_w=ink[2]-ink[0]+1; text_h=ink[3]-ink[1]+1
    group_w=64+26+text_w; gx=cx-group_w/2
    cart=crop_resize(cart_img(),int(72*scale))
    frame.alpha_composite(cart,(int(tx(gx)),int(ty(cy)-cart.height//2)))
    if scale!=1.0:
        paste_centered_bottom(frame,lay,ink,tx(gx+64+26+text_w/2),ty(cy)+text_h//2,scale=scale)
    else:
        paste_centered_bottom(frame,lay,ink,gx+64+26+text_w/2,cy+text_h//2)
def crop_resize(im,size):
    return im.resize((size,size),Image.LANCZOS)
def button_scale_at(t):
    if t<CLICK_T or t>=CLICK_T+0.30: return 1.0
    if t<CLICK_T+0.10:  # 3 frames compress
        return 1.0-0.06*((t-CLICK_T)/0.10)
    if t<CLICK_T+0.20:
        return 0.94+0.09*((t-(CLICK_T+0.10))/0.10)
    return 1.03-0.03*((t-(CLICK_T+0.20))/0.10)
PRESS_POINT=(650,1405)
def draw_cursor_ripple(frame,t):
    if t<CURSOR_IN_T or t>CLICK_T+0.45: return
    # position: ease-out from right edge to press point (tip), arrive exactly at CLICK_T
    p=clamp01((t-CURSOR_IN_T)/(CLICK_T-CURSOR_IN_T))
    e=1-(1-p)**3
    start_tip=(W+140,PRESS_POINT[1]+10)
    tipx=start_tip[0]+(PRESS_POINT[0]-start_tip[0])*e
    tipy=start_tip[1]+(PRESS_POINT[1]-start_tip[1])*e
    alpha=1.0
    if t>CLICK_T+0.13:
        alpha=max(0.0,1-(t-(CLICK_T+0.13))/0.30)
        tipx+= (t-(CLICK_T+0.13))*120  # drift right while fading
    if alpha>0.003:
        im=CURSOR_IMG
        if alpha<0.999:
            r,g,b,a=im.split(); a=a.point(lambda v:int(v*alpha)); im=Image.merge("RGBA",(r,g,b,a))
        frame.alpha_composite(im,(int(tipx-CURSOR_TIP[0]),int(tipy-CURSOR_TIP[1])))
    # ripple
    if CLICK_T<=t<=CLICK_T+0.30:
        q=(t-CLICK_T)/0.30
        rad=6+30*q; a=int(255*(1-q))
        ov=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(ov)
        d.ellipse([PRESS_POINT[0]-rad,PRESS_POINT[1]-rad,PRESS_POINT[0]+rad,PRESS_POINT[1]+rad],outline=(255,213,107,a),width=3)
        frame.alpha_composite(ov)
# ---------- end card ----------
def endcard_image():
    arr=np.zeros((H,W,3),dtype=np.float32)
    yy,xx=np.mgrid[0:H,0:W]
    dx=(xx-540)/540.0; dy=(yy-760)/760.0; dist=np.sqrt(dx*dx+dy*dy)
    tt=np.clip(dist/1.45,0,1)**0.85
    inn=np.array(END_BG_INNER,dtype=np.float32); out=np.array(END_BG_OUTER,dtype=np.float32)
    bg=(inn[None,None,:]*(1-tt[:,:,None])+out[None,None,:]*tt[:,:,None]).astype(np.uint8)
    img=Image.fromarray(bg,"RGB").convert("RGBA")
    x,y,w,h,r=END_PLATE
    sh=Image.new("RGBA",(W,H),(0,0,0,0)); ds=ImageDraw.Draw(sh)
    ds.rounded_rectangle([x,y+7,x+w-1,y+h-1],radius=r,fill=(20,5,35,110))
    sh=sh.filter(ImageFilter.GaussianBlur(10)); img.alpha_composite(sh)
    d=ImageDraw.Draw(img)
    d.rounded_rectangle([x,y,x+w-1,y+h-1],radius=r,fill=(255,255,255,191))
    logo=LOGO_IMG.resize((372,105),Image.LANCZOS)
    img.alpha_composite(logo,(x+(w-372)//2,y+(h-105)//2))
    def place(text,st,ink_bottom):
        lay,ink,_by=word_layer(text,st)
        paste_centered_bottom(img,lay,ink,540,ink_bottom)
    place("PRESTIGE",dict(path=FONT_B,size=64,color=(255,255,255),shadow=(25,10,40),salpha=0.5,soff=(2,3),sblur=4,bottom=0,tracking=0.10),638)
    place("ELECTRIC GLASS KETTLE",dict(path=FONT_B,size=37,color=GOLD,shadow=(25,10,40),salpha=0.5,soff=(2,3),sblur=3,bottom=0,tracking=0.12),699)
    place("ক্যাশ অন ডেলিভারি | সারা বাংলাদেশে ডেলিভারি",dict(path=FONT_R,size=32,color=(255,255,255),shadow=(25,10,40),salpha=0.5,soff=(2,3),sblur=3,bottom=0,tracking=0.0),787)
    # button (static, no cursor)
    bx,by,bw,bh,br=END_BUTTON
    sh=Image.new("RGBA",(W,H),(0,0,0,0)); ds=ImageDraw.Draw(sh)
    ds.rounded_rectangle([bx,by+6,bx+bw-1,by+bh-1],radius=br,fill=(45,15,70,80))
    sh=sh.filter(ImageFilter.GaussianBlur(8)); img.alpha_composite(sh)
    d=ImageDraw.Draw(img)
    d.rounded_rectangle([bx,by,bx+bw-1,by+bh-1],radius=br,fill=END_BUTTON_FILL+(255,),outline=(232,185,212,255),width=3)
    lay,ink=button_text_layer(); text_w=ink[2]-ink[0]+1; text_h=ink[3]-ink[1]+1
    group_w=64+26+text_w; gx=540-group_w/2; cy=by+bh/2
    img.alpha_composite(cart_img(),(int(gx),int(cy-32)))
    paste_centered_bottom(img,lay,ink,gx+64+26+text_w/2,cy+text_h//2)
    # storefront icon centered (measured content 76x74 at 502,1102)
    store=Image.open(os.path.join(ICONS,"12-storefront.png")).convert("RGBA").resize((92,92),Image.LANCZOS)
    img.alpha_composite(store,(540-46,1092))
    place("অথবা সরাসরি চলে আসুন আমাদের শপে",dict(path=FONT_R,size=37,color=(255,255,255),shadow=(25,10,40),salpha=0.5,soff=(2,3),sblur=3,bottom=0,tracking=0.0),1242)
    place("premiumshop.com.bd",dict(path=FONT_B,size=44,color=GOLD,shadow=(25,10,40),salpha=0.5,soff=(2,3),sblur=3,bottom=0,tracking=0.10),1316)
    return img
ENDCARD=endcard_image()
# ---------- compose ----------
def inset_video(orig_img):
    # orig 1080x1620 -> resize 980x1470 -> crop top 980x1080
    resized=orig_img.resize((980,1470),Image.BILINEAR)
    return resized.crop((0,0,980,1080))
def compose_panel(orig_img,t):
    frame=PANEL_BG_IMG.copy()
    vid=inset_video(orig_img)
    # rounded corners: paste via mask
    frame.paste(vid,(INSET[0],INSET[1]),INSET_MASK)
    draw_logo(frame,LOGO_PANEL_PLATE)
    draw_icon(frame,t)
    draw_panel_text(frame,t)
    return frame
def compose_full(orig_img,t):
    frame=orig_img.convert("RGBA")
    frame.alpha_composite(GRADIENT)
    draw_logo(frame,LOGO_FULL_PLATE)
    draw_icon(frame,t)
    draw_full_text(frame,t)
    if t>=ORDER_T:
        # button entrance fade 0.25s
        p=ease_out((t-ORDER_T)/0.25)
        if p<1:
            # render button on temp then fade
            tmp=Image.new("RGBA",(W,H),(0,0,0,0))
            draw_button(tmp,FULL_BUTTON,scale=button_scale_at(t))
            r,g,b,a=tmp.split(); a=a.point(lambda v:int(v*p)); tmp=Image.merge("RGBA",(r,g,b,a))
            frame.alpha_composite(tmp)
        else:
            draw_button(frame,FULL_BUTTON,scale=button_scale_at(t))
        draw_cursor_ripple(frame,t)
    return frame
def compose(t,orig_img):
    m=mode_at(t)
    if T_FULL2<=t<T_FULL2+XFADE_FULL2:
        q=(t-T_FULL2)/XFADE_FULL2
        a=compose_panel(orig_img,t); b=compose_full(orig_img,t)
        return Image.blend(a,b,q)
    if t>=T_END:
        if t<T_END+XFADE_END:
            q=(t-T_END)/XFADE_END
            b=compose_full(orig_img,t)
            return Image.blend(b,ENDCARD,q)
        return ENDCARD.copy()
    return compose_full(orig_img,t)  # V7.5: no panel frame anywhere
# ---------- stills test ----------
def render_stills(times):
    os.makedirs(os.path.join(ROOT,"work/stills_v7ll"),exist_ok=True)
    for tt in times:
        # accurate frame via output seek
        p=f"work/stills_v7ll/orig_{tt}.png"
        subprocess.run([FFMPEG,"-hide_banner","-loglevel","error","-y","-i",ORIG,"-ss",str(tt),"-frames:v","1",p],check=True)
        orig=Image.open(p).convert("RGB")
        fr=compose(tt,orig).convert("RGB")
        out=f"work/stills_v7ll/still_{tt}.jpg"; fr.save(out,quality=90)
        print("still",out)
# ---------- full render ----------
def render_video():
    os.makedirs(os.path.join(ROOT,"exports"),exist_ok=True)
    tmp=os.path.join(ROOT,"exports/_tmp_v7ll.mp4")
    if os.path.exists(tmp): os.remove(tmp)
    if os.path.exists(OUT): os.remove(OUT)
    dec=subprocess.Popen([FFMPEG,"-v","error","-i",ORIG,"-f","rawvideo","-pix_fmt","rgb24","pipe:1"],stdout=subprocess.PIPE)
    enc=subprocess.Popen([FFMPEG,"-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","pipe:0","-i",ORIG,"-map","0:v","-map","1:a","-c:v","libx264","-crf","17","-preset","medium","-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart",tmp],stdin=subprocess.PIPE,stderr=subprocess.DEVNULL)
    frame_size=W*H*3; i=0
    try:
        while True:
            data=dec.stdout.read(frame_size)
            if len(data)<frame_size: break
            orig=Image.frombytes("RGB",(W,H),data)
            t=i/FPS
            fr=compose(t,orig)
            enc.stdin.write(fr.convert("RGB").tobytes())
            i+=1
            if i%150==0: print(f"frame {i} t={t:.2f}",flush=True)
    finally:
        try: dec.stdout.close()
        except Exception: pass
        dec.wait()
        try: enc.stdin.close()
        except Exception: pass
        enc.wait()
    print("frames rendered:",i,"enc rc:",enc.returncode)
    if enc.returncode!=0 or not os.path.exists(tmp): raise SystemExit("encoder failed")
    os.replace(tmp,OUT)
    print("wrote",OUT,os.path.getsize(OUT))
# ---------- CSV ----------
ROWS=[
 # order,srt_start,srt_end,phrase,asset,ver_start,ver_end,visual_in,visual_out,notes
 (1,0,6.2,"এই শীতে","01-snowflake.png",1.65,2.07,1.65,2.31,"V7.5 full-bleed grading throughout (panel frame removed per user); icons on grading at product-safe anchors, never over kettle/box. First speech onset measured 1.65s (source silent 0-1.65s); text+icon reveal at onset. V7.1 fixes: shared-baseline straight lines; purple brand band behind panel light captions; stronger full-mode purple gradient; faster reveal; keyword icon windows; peak-refined word onsets. V7.2: shade kept full at bottom; white captions removed (gold on shade); title lowered into shade so product stays clear"),
 (2,0,6.2,"বাবা-মা","02-family.png",2.31,2.85,2.31,3.90,"Chunk text আপনার বাবা-মা from বাবা onset; আপনার spoken 2.07-2.31; family icon in at বাবা"),
 (3,0,6.2,"ছোট শিশু","02-family.png",3.11,3.85,2.85,3.90,"Chunk কিংবা ছোট শিশুর জন্য from কিংবা (dip resume 2.85); ছোট onset ~3.11 inside chunk"),
 (4,0,6.2,"হঠাৎ যদি","",3.90,4.42,3.90,4.42,"Family icon cleared at হঠাৎ onset"),
 (5,0,6.2,"গরম পানির দরকার পড়ে","hot-water-clear.png",4.42,5.33,4.42,5.33,"NEW clear-water icon replaces brown tea; in at গরম onset"),
 (6,6.2,10.2,"তাহলে কি","",5.65,7.33,5.65,7.39,"Question buildup part 1; no icon"),
 (7,6.2,10.2,"চুলায়","03-stove.png",7.39,7.64,7.39,9.05,"Stove icon only during চুলায়/পানি গরম keyword window (onset dip resume 7.39, out 9.05)"),
 (8,6.2,10.2,"পানি গরম","",7.90,9.62,7.90,9.88,""),
 (9,6.2,10.2,"করবেন?","",9.88,10.49,9.88,10.69,"Coral word only at its spoken onset (dip resume 9.88); not at 6.2"),
 (10,10.2,17.6,"এখন এত ঝামেলা","",10.69,11.95,10.69,12.11,"Sentence onset at dip resume 10.69; hero phrase before কেন নিবেন; gold on full shade (no white text). V7.3: full panel shade, gold captions everywhere on shade"),
 (11,10.2,17.6,"কেন নিবেন?","",12.11,12.55,12.11,12.72,"Gold hook at dip resume 12.11"),
 (12,10.2,17.6,"কারণ আপনাদের সব ঝামেলা সহজ করতে","",12.72,15.08,12.72,15.37,"Gold on full shade; words revealed in spoken order"),
 (13,10.2,17.6,"প্রিমিয়াম শপ নিয়ে এলো","premium-shop.png",15.37,16.39,15.37,16.67,"Brand name only at spoken name (dip resume 15.37); logo plate already in V6 position"),
 (14,10.2,17.6,"প্রিমিয়াম প্রেস্টিজ ইলেকট্রিক গ্লাস কেটলি","",16.67,17.05,16.67,17.33,"Complete PRESTIGE / ELECTRIC GLASS KETTLE title in existing title slot at product-name onset; lowered into shade, kettle stays clear"),
 (15,17.6,25.0,"স্মার্ট শেপের ইলেকট্রিক কেটলি","",17.33,19.28,17.33,19.28,"Sentence onset at burst 17.32 (peak 17.36); gold on full shade"),
 (16,17.6,25.0,"গ্লাস বডি","glass-body-detail.png",19.28,21.90,19.28,22.76,"NEW glass-body icon replaces magnifier; icon left on grading, clear of held kettle/box; chunk incl. হওয়ায়"),
 (17,17.6,25.0,"বাইরে থেকেই আপনি দেখতে পারবেন","glass-body-detail.png",22.76,24.31,22.76,24.48,""),
 (18,17.6,25.0,"ভেতরে পানি ফুটছে কিনা","glass-body-detail.png",24.48,25.99,24.48,25.99,"Glass icon stays (illustrative); no fake boiling footage"),
 (19,25.0,31.2,"মাত্র দুই থেকে তিন মিনিটে","06-stopwatch.png",26.30,27.64,26.30,27.90,"Stopwatch only during time-phrase keyword window (dip resume 26.30, out 27.90); spoken claim verbatim, no badge added"),
 (20,25.0,31.2,"পানি দিয়ে","",27.71,28.55,27.71,28.62,""),
 (21,25.0,31.2,"সুইচ অন","07-power-switch.png",28.62,30.37,28.62,30.49,"Power-switch icon only at সুইচ অন; chunk সুইচ অন করলেই পেয়ে যাবেন"),
 (22,25.0,31.2,"ফুটন্ত গরম পানি","hot-water-clear.png",30.49,31.34,30.49,31.55,"Warm-water graphic only at final phrase"),
 (23,31.2,37.8,"সেই সাথে আপনার পানি গরম দিয়ে","",31.55,33.50,31.55,33.60,""),
 (24,31.2,37.8,"দাঁড়িয়ে থাকার ঝামেলা এড়াতে","06-stopwatch.png",33.60,35.40,33.60,36.40,"Stopwatch for waiting phrase (same V6 slot); chunk held until অটো onset (এতে রয়েছে 35.4-36.4)"),
 (25,31.2,37.8,"অটো অফ-অন সুইচ","auto-off-switch.png",36.40,37.22,36.40,37.47,"NEW switch icon replaces shield; single restrained press at 36.75; shield removed"),
 (26,37.8,43.2,"আর এখন শুধু আপনার সময় নয়","",37.47,39.21,37.47,39.25,"Onset 37.47 (dip resume); pink arc at ~37.8-39s is baked into original footage (also in V6), preserved; gold on grading"),
 (27,37.8,43.2,"ইনভার্টার থাকায়","09-energy-saving.png",39.21,40.44,39.25,40.67,"Inverter onset; energy icon centre over dress on grading-side, clear of box (left) and kettle (right); chunk incl. আপনার"),
 (28,37.8,43.2,"বিদ্যুৎ খরচও সাশ্রয় হবে","energy-saving-power.png",40.67,43.12,40.67,43.12,"NEW energy icon at savings phrase (dip resume 40.67); no percentage added"),
 (29,43.2,50.916,"তাই আর দেরি না করে","",43.31,44.00,43.31,44.36,"Actual spoken wording (not paraphrase); gold on full shade"),
 (30,43.2,50.916,"অর্ডার নাও বাটনে","10-cart.png",44.36,45.33,44.36,47.93,"Existing V6 button reveals at অর্ডার onset (dip resume 44.36)"),
 (31,43.2,50.916,"ক্লিক করে","13-mouse-cursor.png",45.72,46.18,45.72,46.20,"Cursor enters from right edge from 45.20, ONE press exactly at ক্লিক onset 45.72 (dip resume); button 0.94 for 3 frames + one ripple; no repeat"),
 (32,43.2,50.916,"অর্ডারটি কনফার্ম করুন","",46.20,47.90,44.36,47.93,"Button remains; no new text"),
 (33,43.2,50.916,"অথবা সরাসরি","",47.93,48.40,47.93,48.23,"End-card crossfade 0.30s at অথবা onset; V6 end-card composition unchanged"),
 (34,43.2,50.916,"চলে আসুন আমাদের শপে","12-storefront.png",49.11,50.89,47.93,50.89,"Storefront+shop line are part of locked V6 end card shown from 47.93; website readable to last frame"),
]
def write_csv():
    with open(CSV_OUT,"w",newline="",encoding="utf-8") as f:
        w=csv.writer(f)
        w.writerow(["order","srt_sentence_start_s","srt_sentence_end_s","spoken_phrase","asset","verified_word_start_s","verified_word_end_s","visual_in_s","visual_out_s","notes"])
        for r in ROWS:
            off=int(round((r[7]-r[5])*1000))
            note=(r[9]+f" | offset visual_in-verified_start {off}ms").strip(" |")
            w.writerow([r[0],f"{r[1]:.3f}",f"{r[2]:.3f}",r[3],r[4],f"{r[5]:.2f}",f"{r[6]:.2f}",f"{r[7]:.2f}",f"{r[8]:.2f}",note])
    print("wrote",CSV_OUT)
if __name__=="__main__":
    if os.environ.get("STILLS"):
        times=[float(x) for x in os.environ["STILLS"].split(",")]
        render_stills(times)
    else:
        write_csv()
        render_video()
