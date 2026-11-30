from datetime import date

def to_jalali(g):
 gy,gm,gd=g.year,g.month,g.day
 t=[0,31,59,90,120,151,181,212,243,273,304,334]
 gy2=gy+1 if gm>2 else gy
 days=355666+365*gy+(gy2+3)//4-(gy2+99)//100+(gy2+399)//400+gd+t[gm-1]
 jy=-1595+33*(days//12053);days%=12053
 jy+=4*(days//1461);days%=1461
 if days>365:
  jy+=(days-1)//365;days=(days-1)%365
 if days<186:return jy,1+days//31,1+days%31
 return jy,7+(days-186)//30,1+(days-186)%30

def to_gregorian(jy,jm,jd):
 jy+=1595
 days=-355668+365*jy+(jy//33)*8+((jy%33)+3)//4+jd+((jm-1)*31 if jm<7 else (jm-7)*30+186)
 gy=400*(days//146097);days%=146097
 if days>36524:
  days-=1;gy+=100*(days//36524);days%=36524
  if days>=365:days+=1
 gy+=4*(days//1461);days%=1461
 if days>365:
  gy+=(days-1)//365;days=(days-1)%365
 gd=days+1
 leap=(gy%4==0 and gy%100!=0) or gy%400==0
 sal=[0,31,29 if leap else 28,31,30,31,30,31,31,30,31,30,31]
 gm=1
 while gd>sal[gm]:
  gd-=sal[gm];gm+=1
 return date(gy,gm,gd)

def month_length(jy,jm):
 ny,nm=(jy+1,1) if jm==12 else (jy,jm+1)
 return (to_gregorian(ny,nm,1)-to_gregorian(jy,jm,1)).days

def persian_weekday(d):
 """شنبه=0 ... جمعه=6"""
 return (d.weekday()+2)%7
