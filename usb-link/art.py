from PIL import Image,ImageDraw
import math
S=4
def begin(w,h,color=None):
 global im,d
 im=Image.new('RGBA',(w*S,h*S),color)
 d=ImageDraw.Draw(im)
def rect(box,r,c,outline=None,width=1):
 d.rounded_rectangle(tuple(int(x*S) for x in box),r*S,c,outline,width*S)
def line(pts,c,w=2):
 d.line([(round(x*S),round(y*S)) for x,y in pts],c,round(w*S),joint='curve')
def circle(x,y,r,c,fill=None,w=2):
 d.ellipse([(x-r)*S,(y-r)*S,(x+r)*S,(y+r)*S],fill,c,int(w*S))
def save(n):
 im.resize((im.width*2//S,im.height*2//S),Image.Resampling.LANCZOS).save(n+'.png')
def logo(x,y,k):
 rect([x,y,x+40*k,y+40*k],11*k,'#132D42')
 for j,col in [(0,'#5DE5CD'),(1,'#93AAF9')]:
  a=x+(9+j*8)*k;b=y+(26+j*5)*k
  line([(a,b),(a+6*k,b-6*k),(a+6*k,b-12*k),(a+12*k,b-18*k)],col,3*k)
  for u,v in [(a,b),(a+12*k,b-18*k)]:circle(u,v,2.3*k,col,col,1)
begin(120,120);logo(0,0,3)
im.save('link.ico',sizes=[(16,16),(32,32),(48,48),(64,64),(96,96),(128,128),(256,256)])
bg='#F2F5F8';navy='#122C40';edge='#DFE6EC'
begin(700,682,bg)
logo(30,20,1)
rect([28,82,672,262],19,navy)
for i in range(25):
 pts=[]
 for x in range(320,670):
  y=149+(i-12)*2+math.sin((x-340)/58+i*.072)*29+math.sin(x/21+i*.15)*5
  pts.append((x,y))
 c=(20,67+i*4,86+i*3)
 line(pts,c,.68)
for x in range(315,499):
 t=(x-315)/185
 for xx in range(x*S,(x+1)*S):
  for yy in range(96*S,199*S):
   a=im.getpixel((xx,yy))
   im.putpixel((xx,yy),tuple(round(b+(v-b)*t) for v,b in zip(a,(18,44,64,255))))
line([(52,204),(648,204)],'#315064',1)
line([(341,218),(341,247)],'#315064',1)
rect([28,460,672,620],17,'white',edge)
line([(52,539),(647,539)],edge,1)
for y in (500,580):
 rect([49,y-19,87,y+19],11,'#EDF4F6')
ink='#30637A'
line([(58,497),(62,493),(74,493),(78,497)],ink,1.8)
line([(73,491),(74,493),(72,496)],ink,2)
line([(78,503),(74,507),(62,507),(58,503)],ink,1.8)
line([(63,504),(62,507),(64,510)],ink,2)
line([(56,580),(62,580),(66,572),(70,588),(74,580),(80,580)],ink,2)
save('base')
for i in range(3):
 for state in ('off','on','hover'):
  begin(208,112,bg)
  active=state=='on'
  col='#087765' if active else '#36536A'
  rect([1,1,206,110],14,('#E5F8F2' if active else 'white'),('#0C937C' if active or state=='hover' else edge),2 if active else 1)
  circle(180,25,8,'#10836D' if active else '#B8C7D1',w=1.5)
  if active:circle(180,25,4,col,col)
  if i==0:
   line([(18,31),(35,14),(35,25)],col,2.2);line([(24,14),(35,14)],col,2.2)
  elif i==1:
   line([(27,11),(30,20),(39,23),(30,26),(27,35),(24,26),(15,23),(24,20),(27,11)],col,2)
  else:
   circle(27,23,11,col,w=2)
   d.ellipse([22*S,12*S,32*S,34*S],outline=col,width=6)
   line([(16,23),(38,23)],col,1.6)
  save(str(i)+state)
for state in ('idle','busy','light'):
 begin(126,38,'white')
 rect([0,0,125,37],10,{'idle':'#15384D','busy':'#E8EFF4','light':'#E5F6EF'}[state])
 save(state)
