/* Minimal syscalls used by the release storage guard. */
typedef long L;
static L sc(L n,L a,L b,L c,L d,L e,L f){
 register L x8 __asm__("x8")=n;register L x0 __asm__("x0")=a,x1 __asm__("x1")=b,x2 __asm__("x2")=c;
 register L x3 __asm__("x3")=d,x4 __asm__("x4")=e,x5 __asm__("x5")=f;
 __asm__ volatile("svc #0":"+r"(x0):"r"(x8),"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x5):"memory");return x0;
}
static L len(const char*s){L n=0;while(s[n])++n;return n;}
static void logmsg(const char*s){L fd=sc(56,-100,(L)"/dev/n3-guard.log",1089,0600,0,0);if(fd>=0){sc(64,fd,(L)s,len(s),0,0,0);sc(57,fd,0,0,0,0,0);}fd=sc(56,-100,(L)"/dev/kmsg",1,0,0,0);if(fd>=0){sc(64,fd,(L)s,len(s),0,0,0);sc(57,fd,0,0,0,0,0);}}
static L prop(const char*name,const char*value){
 struct{unsigned short family;char path[108];}addr={1,"/dev/socket/property_service"};
 unsigned char msg[256]={1,0,2,0};L at=4,n=len(name),v=len(value);
 msg[at]=n;at+=4;for(L i=0;i<n;++i)msg[at++]=name[i];msg[at]=v;at+=4;for(L i=0;i<v;++i)msg[at++]=value[i];
 L fd=sc(198,1,1,0,0,0,0);if(fd<0)return fd;L r=sc(203,fd,(L)&addr,sizeof(addr),0,0,0);
 if(r==0){L count=sc(64,fd,(L)msg,at,0,0,0);r=count==at?0:-1;}sc(57,fd,0,0,0,0,0);return r;
}
static L ro(const char*path){
 L fd=sc(56,-100,(L)path,0,0,0,0);if(fd<0){logmsg(path);logmsg(" OPEN_FAILED\n");return -1;}
 int one=1,value=0;L r=sc(29,fd,0x125d,(L)&one,0,0,0);
 if(r==0)r=sc(29,fd,0x125e,(L)&value,0,0,0);
 sc(57,fd,0,0,0,0,0);logmsg(path);logmsg(r==0&&value==1?" RO_VERIFIED\n":" RO_FAILED\n");return r==0&&value==1?0:-1;
}
static L mountit(const char*source,const char*target,const char*type,L flags,const char*options){
 L r=sc(40,(L)source,(L)target,(L)type,flags,(L)options,0);logmsg(target);logmsg(r==0?" MOUNT_OK\n":" MOUNT_FAILED\n");return r;
}
