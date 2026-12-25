"""Generate original PixelArchive hardware sprites. Pillow is only needed to regenerate.
No external assets, logos, fonts, or downloads; the ready-to-use PNGs ship in static/pixel.
"""
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / 'static' / 'pixel'
OUT.mkdir(exist_ok=True)
W,H=56,36
O='#222936'; BLACK='#30353e'; D='#464b58'; GREY='#9298a6'; MID='#b1b8c2'; WHITE='#deded3'; LIGHT='#f5f2e7'
BLUE='#4f94d0'; RED='#df5e67'; GREEN='#6cad83'; PURPLE='#8a73c4'
im = draw = None

def start():
    global im, draw
    im=Image.new('RGBA',(W,H),(0,0,0,0));draw=ImageDraw.Draw(im)
def rect(x,y,w,h,c): draw.rectangle((x,y,x+w-1,y+h-1),fill=c)
def poly(p,c,outline=None): draw.polygon(p,fill=c,outline=outline)
def line(p,c,w=1): draw.line(p,fill=c,width=w)
def oval(x,y,w,h,c,outline=None): draw.ellipse((x,y,x+w-1,y+h-1),fill=c,outline=outline)
def pixel(x,y,c): draw.point((x,y),fill=c)
def shadow(x=7,y=29,w=43): 
    rect(x+2,y,w-4,2,(19,26,38,64)); rect(x,y+1,w,1,(19,26,38,38))
def box(x,y,w,h,top,front,side,depth=7,skew=7):
    """Three-quarter-view low-poly console shell. Coordinates are native pixels."""
    a=(x,y);b=(x+skew,y-depth);c=(x+w+skew,y-depth);d=(x+w,y)
    poly([a,b,c,d],top,O)
    poly([a,d,(x+w,y+h),(x,y+h)],front,O)
    poly([d,c,(x+w+skew,y-depth+h),(x+w,y+h)],side,O)
    line([(x+1,y+1),(x+w-1,y+1)],top)
    return (x,y,w,h)
def cross(x,y,col=O):
    rect(x+1,y,2,4,col);rect(x,y+1,4,2,col)
def facebuttons(x,y,col=RED):
    for dx,dy in [(2,0),(0,2),(4,2),(2,4)]:rect(x+dx,y+dy,2,2,col)
def ports(x,y,n=4,step=7):
    for i in range(n): rect(x+i*step,y,4,3,O);rect(x+i*step+1,y+1,2,1,GREY)
def screen(x,y,w,h,frame=O,glass='#53768b'):
    rect(x,y,w,h,frame);rect(x+2,y+2,w-4,h-4,glass)
    line([(x+2,y+h-3),(x+w-3,y+2)],'#7196a5')
    rect(x+2,y+2,w-4,1,'#9cc0cb')
def save(n):
    im.save(OUT/(n+'.png'),optimize=True)

# Nintendo desktops: independent, recognizable case colors, ports and cartridge bays.
start();shadow();box(7,15,35,12,'#dadacf','#b5b6b2','#848b91',7,7)
rect(8,19,33,6,'#565963');rect(9,21,32,4,'#aaaeb1')
poly([(10,15),(16,10),(33,10),(29,15)],'#7b8086',O)
rect(14,23,4,2,O);rect(21,23,4,2,O);rect(33,22,4,2,'#30343d')
rect(10,18,3,1,RED);rect(34,17,5,1,'#eee8d5');save('nes')
start();shadow();box(7,16,36,11,'#e1e2db','#b6bac1','#8f959f',8,6)
poly([(14,15),(20,9),(31,9),(38,15)],'#969ca6',O);rect(19,11,13,2,O)
rect(12,18,7,3,'#828996');rect(32,18,6,3,'#828996');rect(23,22,8,2,'#535866')
ports(12,23,2,25);rect(34,18,3,1,RED);save('snes')
start();shadow();poly([(5,21),(9,14),(16,10),(39,10),(47,15),(51,21),(48,27),(8,27)],BLACK,O)
poly([(6,21),(11,15),(18,12),(38,12),(45,15),(49,21),(45,23),(10,23)],'#5d6370',O)
oval(16,12,24,8,'#2c303a',O);rect(20,14,16,2,'#98a0a9');rect(11,24,33,3,'#444a56')
ports(13,23,4,9);rect(27,20,2,1,GREEN);save('n64')
start();shadow();box(9,14,32,13,'#c7c9c4','#a6a8a7','#797f88',7,7);rect(12,19,27,6,'#6e7478')
rect(14,21,5,3,O);rect(32,21,5,3,O);poly([(16,13),(22,8),(33,8),(39,13)],'#6a7078',O);rect(24,9,10,2,O)
rect(12,17,5,2,RED);rect(33,17,5,2,'#9c4549');save('super-famicom')
# Switch family: separate silhouettes, with visible rails, black second-gen controllers.
def switch(n,left,right,oled=False,lite=False,second=False):
    start();shadow(4,29,48)
    poly([(5,8),(9,5),(47,5),(51,8),(51,26),(47,29),(9,29),(5,26)],O)
    rect(7,8,42,19,'#101722')
    if oled: screen(14,7,28,21,O,'#5e8a9b')
    elif second: screen(13,7,30,21,O,'#547d92')
    else: screen(14,8,28,19,O,'#6b8c9b')
    poly([(5,8),(8,6),(13,6),(13,28),(8,28),(5,25)],left,O)
    poly([(43,6),(48,6),(51,9),(51,25),(48,28),(43,28)],right,O)
    rect(8,9,3,3,O);cross(7,19);rect(46,20,3,3,O)
    facebuttons(44,10,'#d7e3e5' if lite else O)
    if second:rect(13,8,1,18,'#78bbdd');rect(42,8,1,18,'#ed8271');rect(46,20,2,1,'#ed8271')
    elif lite:rect(8,19,3,2,'#edf4ed')
    else:rect(9,7,2,1,'#dbe5e7');rect(45,7,3,1,'#dbe5e7')
    save(n)
switch('switch','#46a9d8','#e45f69')
switch('switch-2','#343a44','#333843',second=True)
switch('switch-lite','#55bac0','#55bac0',lite=True)
switch('switch-oled','#f0f0e9','#f0f0e9',oled=True)

# Handhelds, native front views.
def vertical(n,case,shade,display,button,old=False):
    start();shadow(17,32,23)
    poly([(17,3),(37,3),(40,6),(40,29),(36,33),(17,33),(15,30),(15,5)],case,O)
    rect(18,5,19,1,shade);screen(18,7,19,13,O,display)
    rect(17,21,21,1,shade);cross(19,23);oval(31,23,4,4,button);oval(35,21,3,3,button)
    line([(25,29),(28,28)],O);line([(29,30),(32,29)],O)
    for k in range(3): line([(35+k,28),(35+k,31)],shade)
    if old:rect(19,9,1,2,'#b85d6b')
    save(n)
vertical('game-boy','#bcb7aa','#9a9a91','#899b55','#8c3264',True)
vertical('game-boy-color','#7853af','#a98bda','#9fbfa0','#353047')
def landscape(n,case,glass,frame='#252c38',bevel='#aeb5c5'):
    start();shadow(5,29,46)
    poly([(5,11),(10,7),(46,7),(51,11),(51,25),(46,30),(10,30),(5,25)],case,O)
    rect(11,8,34,1,bevel);screen(14,9,28,18,frame,glass)
    cross(8,16);oval(44,15,4,4,O);oval(47,20,3,3,O)
    rect(14,27,6,1,bevel);rect(36,27,6,1,bevel);save(n)
landscape('game-boy-advance','#7866b0','#9cb0a0',bevel='#a997d9')
landscape('game-gear','#353a46','#7eaa98',bevel='#636c7a')
landscape('psp','#343a48','#688caa',bevel='#b9c6d0')
landscape('ps-vita','#232f3b','#6d97ba',bevel='#6ea3ac')
def ds(n,case,edge,glass):
    start();shadow(9,32,38)
    poly([(10,3),(46,3),(48,5),(48,17),(45,19),(11,19),(8,17),(8,5)],case,O)
    screen(14,5,28,12,O,glass);rect(11,19,34,2,edge)
    poly([(9,20),(47,20),(51,30),(48,33),(8,33),(5,30)],case,O)
    screen(17,21,22,11,O,glass);cross(11,25);facebuttons(40,24,O)
    rect(27,18,3,1,BLACK);save(n)
ds('nintendo-ds','#c1c6cb','#6e7c89','#86a6ae')
ds('nintendo-3ds','#338c91','#1c545c','#7eaebd')

start();shadow(11,31,37);box(12,13,28,18,'#8e78cf','#6150a0','#443979',7,6)
oval(19,8,19,8,'#4e4386',O);oval(24,10,10,4,'#9185c9')
rect(13,19,26,8,'#383d52');ports(14,21,4,7);rect(17,28,18,1,'#8587a8')
rect(42,18,4,7,'#2d2948');save('gamecube')
start();shadow(9,31,38)
poly([(10,29),(15,4),(22,4),(17,29)],'#f1f0e9',O);poly([(17,29),(22,4),(33,4),(36,29)],'#c7cbd0',O)
rect(23,8,2,16,O);rect(26,7,5,1,GREY);pixel(30,26,BLUE)
poly([(9,29),(38,29),(44,32),(13,32)],'#909ca7',O)
poly([(42,5),(46,5),(46,28),(43,28),(41,26),(41,7)],'#e4e6df',O);rect(42,8,3,2,D);rect(42,13,3,4,'#a4a8af');save('wii')
start();shadow();box(7,19,29,8,'#4e5561','#383c45','#292f39',5,5)
rect(9,22,21,1,O);pixel(32,24,BLUE)
poly([(23,5),(47,5),(51,9),(51,20),(47,23),(23,23),(19,20),(19,9)],BLACK,O)
screen(26,7,18,14,O,'#6d909e');cross(20,12);rect(46,12,3,3,O);save('wii-u')

# Sega / disc and cartridge consoles.
start();shadow();box(6,15,37,12,'#414858','#292f39','#242b35',7,7)
poly([(10,15),(18,9),(42,9),(36,15)],'#6e7680',O);rect(15,13,13,2,O)
rect(9,18,33,2,RED);rect(12,22,6,2,O);rect(31,22,6,2,'#657182');save('master-system')
start();shadow();box(6,16,37,11,'#555b65','#282e37','#3a414b',7,7)
oval(16,9,24,12,'#868c92',O);oval(19,10,18,8,'#333944',O);rect(22,12,12,2,O)
rect(13,20,6,3,O);rect(34,18,4,2,'#ae4757');ports(21,23,2,9);save('mega-drive')
start();shadow();box(7,17,36,11,'#545b66','#353a44','#252a36',8,7)
oval(15,9,28,10,'#727883',O);oval(20,11,18,6,'#3f4650',O);rect(11,21,4,3,O);rect(38,21,3,3,GREY);ports(20,24,2,10);save('saturn')
start();shadow();box(9,16,32,11,'#e9e9df','#c4c7c8','#a2aab2',8,7)
oval(16,9,23,11,'#c0c3c4',O);oval(20,11,15,7,'#e4e6dd');oval(26,13,3,3,'#849dc0')
ports(13,23,4,7);rect(12,18,3,2,'#e7e8dd');rect(37,18,2,2,RED);save('dreamcast')
# PlayStation.
start();shadow();box(7,16,36,11,'#d3d5d2','#a5abb4','#89929e',7,8)
oval(15,8,24,12,'#a7acb4',O);oval(18,10,18,8,'#d8dad6');rect(10,18,5,3,'#8a949e');rect(36,18,5,3,'#8a949e')
ports(15,23,2,16);pixel(25,15,BLUE);save('playstation')
start();shadow();box(7,17,38,10,'#313b49','#252b35','#1f2530',7,6)
for y in (18,21,24):rect(8,y,36,1,'#6a7482')
rect(8,19,19,2,'#151c25');rect(31,20,11,2,O);ports(32,24,2,6);rect(15,13,13,2,'#4e79cb');save('playstation-2')
start();shadow();poly([(7,25),(9,16),(15,10),(42,10),(49,16),(50,25),(47,28),(9,28)],O)
poly([(9,17),(16,11),(42,11),(47,16),(45,21),(10,21)],'#5e6572',O);rect(12,13,28,1,'#929aa6')
rect(8,23,39,4,'#454955');rect(12,23,20,2,O);rect(35,24,4,1,BLUE);save('playstation-3')
start();shadow();poly([(5,16),(15,10),(51,10),(43,16),(41,27),(5,27)],'#353f4b',O)
poly([(5,18),(43,18),(42,22),(5,22)],'#1d2835');rect(8,19,24,1,'#7f92b0');rect(10,23,27,1,O);rect(34,24,6,1,BLUE)
line([(30,11),(21,16)],'#5d6877');save('playstation-4')
start();shadow(13,32,31)
poly([(13,31),(15,11),(12,4),(21,8),(22,31)],'#eff1ec',O)
poly([(21,8),(30,8),(34,31),(22,31)],'#303846',O)
poly([(30,8),(43,3),(40,12),(43,31),(34,31)],'#dcdfdc',O)
line([(22,9),(24,30)],'#6589d0');line([(34,10),(35,30)],'#668cd4')
rect(36,21,2,8,O);rect(23,30,10,2,D);save('playstation-5')
# Xbox.
start();shadow();box(7,16,36,12,'#424e50','#282f36','#303940',7,8)
poly([(16,9),(21,9),(28,14),(36,9),(42,9),(34,16),(39,20),(32,20),(27,17),(21,20),(14,20),(23,15)],'#565f61',O)
oval(26,12,6,5,'#81b467',O);ports(10,23,4,8);save('xbox')
start();shadow();poly([(7,17),(14,11),(42,11),(48,17),(45,28),(10,28)],'#dce0db',O)
poly([(7,17),(14,11),(42,11),(48,17),(44,21),(12,21)],'#c7cfce',O)
rect(13,22,17,2,'#7b888d');oval(37,21,6,6,'#a8b8b2',O);oval(39,23,2,2,GREEN);rect(13,27,27,1,'#b4babb');save('xbox-360')
start();shadow();box(6,16,38,12,'#5b6268','#303842','#222b34',7,7)
for x in range(26,46,3):line([(x,10),(x-6,15)],'#353b46')
rect(8,19,22,2,O);rect(8,23,34,1,'#505d6b');rect(37,24,3,2,'#c1d9cb');save('xbox-one')
start();shadow(13,32,30)
poly([(15,8),(23,3),(41,3),(41,29),(34,33),(15,33)],'#353d48',O)
poly([(15,8),(23,3),(41,3),(34,8)],'#535d66',O)
poly([(34,8),(41,3),(41,29),(34,33)],'#242f3c',O)
for y in range(4,7): 
 for x in range(25,39,3):pixel(x-(y-4),y,'#8bad79')
rect(17,12,2,14,O);rect(30,11,2,2,LIGHT);rect(30,28,2,1,GREY);save('xbox-series')
# Other retro systems.
start();shadow();box(7,16,36,11,'#4a4b4d','#916646','#6b4c3b',7,8)
for x in range(10,42,3):line([(x,16),(x+6,10)],'#77756f')
rect(18,13,14,3,O);rect(8,20,34,2,'#bd8e57');rect(8,23,34,3,'#8d5c3f')
for x in (11,16,33,38):rect(x,17,2,3,MID)
save('atari-2600')
start();shadow();box(6,17,37,10,'#4d515b','#292f36','#353c47',7,7)
poly([(11,16),(16,10),(43,10),(38,16)],'#373e48',O);rect(18,12,16,2,'#b8a886')
rect(21,16,11,2,'#383b3c');rect(11,22,8,3,O);rect(35,22,5,3,'#b0a599');save('neo-geo')
start();shadow();box(9,16,34,10,'#dedfd8','#bfc4c6','#a2a9b1',7,6)
rect(15,12,18,3,'#727b86');rect(16,13,15,1,O);rect(12,21,3,2,RED);rect(33,20,5,3,O);save('pc-engine')
def keyboard(n,top,front,side,keys):
    start();shadow();box(4,19,41,9,top,front,side,10,7)
    poly([(8,18),(13,11),(45,11),(40,18)],keys,O)
    for y in range(12,18,2):
        for x in range(13,43,3):rect(x-(y-12)//2,y,2,1,top)
    rect(17,17,18,1,front);rect(8,21,32,1,side);rect(39,22,3,2,GREEN);save(n)
keyboard('commodore-64','#b9ac8a','#9a896b','#786b59','#514638')
keyboard('amiga','#e5ddc8','#bfb8a3','#95917e','#848276')
start();shadow(8,30,40);poly([(11,9),(45,9),(51,19),(49,28),(44,30),(37,23),(19,23),(12,30),(7,28),(5,19)],'#687b8f',O)
rect(12,10,32,2,'#9faebb');cross(13,17);facebuttons(37,15,'#afc9e7');rect(24,18,2,1,O);rect(29,18,2,1,O);save('unknown')
