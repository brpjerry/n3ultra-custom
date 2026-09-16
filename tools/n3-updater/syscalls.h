typedef long L;
typedef unsigned long U;
#ifdef HOST_TEST
#include <unistd.h>
#include <sys/syscall.h>
#include <errno.h>
static L sc(L n,L a,L b,L c,L d,L e,L f) {
 L id=-1;
 switch(n){case 56:id=SYS_openat;break;case 57:id=SYS_close;break;case 63:id=SYS_read;break;case 64:id=SYS_write;break;case 62:id=SYS_lseek;break;case 82:id=SYS_fsync;break;case 29:id=SYS_ioctl;break;default:return -38;}
 L r=syscall(id,a,b,c,d,e,f);return r<0?-errno:r;
}
#else
static L sc(L n,L a,L b,L c,L d,L e,L f) {
 register L x8 __asm__("x8")=n;register L x0 __asm__("x0")=a,x1 __asm__("x1")=b,x2 __asm__("x2")=c;
 register L x3 __asm__("x3")=d,x4 __asm__("x4")=e,x5 __asm__("x5")=f;
 __asm__ volatile("svc #0":"+r"(x0):"r"(x8),"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x5):"memory");return x0;
}
#endif
static L slen(const char*s){L n=0;while(s[n])++n;return n;}
static int eq(const char*a,const char*b){while(*a&&*a==*b){++a;++b;}return *a==*b;}
static int prefix(const char*a,const char*b){while(*b)if(*a++!=*b++)return 0;return 1;}
static L exact(L fd,void *buf,L bytes,int writing){L at=0;while(at<bytes){L r=sc(writing?64:63,fd,(L)buf+at,bytes-at,0,0,0);if(r==-4)continue;if(r<=0)return -1;at+=r;}return 0;}
static void say(L fd,const char*s){exact(fd,(void*)s,slen(s),1);}
static U decimal(const char*s){U n=0;if(!*s)return 0;while(*s){if(*s<'0'||*s>'9'||n>100000000000UL)return 0;n=n*10+*s++-'0';}return n;}
static void printnum(U n){char b[32];int at=31;b[at--]='\n';do{b[at--]='0'+n%10;n/=10;}while(n);exact(1,b+at+1,31-at,1);}
