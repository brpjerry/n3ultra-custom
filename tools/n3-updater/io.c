/* Recovery block I/O: fixed destinations, exact lengths, bounded buffers, fsync.
 * HOST_TEST produces a separate binary restricted to /tmp test files. */
#include "syscalls.h"
static unsigned char buffer[1048576],compare[1048576];
static unsigned int u32(const unsigned char*p){return (unsigned int)p[0]|(unsigned int)p[1]<<8|(unsigned int)p[2]<<16|(unsigned int)p[3]<<24;}
static unsigned int u16(const unsigned char*p){return p[0]|(unsigned int)p[1]<<8;}
static L target(const char*path,U bytes,int writing){
#ifdef HOST_TEST
 if(!prefix(path,"/tmp/n3-updater-test-"))return -1;
#else
 if(!eq(path,"/dev/block/bootdevice/by-name/system")&&!eq(path,"/dev/block/bootdevice/by-name/boot")&&!eq(path,"/dev/block/bootdevice/by-name/userdata"))return -1;
#endif
 L fd=sc(56,-100,(L)path,writing?(2|4096):0,0,0,0);if(fd<0)return -1;
 U size=0;
#ifdef HOST_TEST
 L r=sc(62,fd,0,2,0,0,0);if(r>0)size=r;sc(62,fd,0,0,0,0,0);
#else
 if(sc(29,fd,0x80081272,(L)&size,0,0,0))size=0;
 int ro=1;if(writing&&(sc(29,fd,0x125e,(L)&ro,0,0,0)||ro))size=0;
#endif
 if(size!=bytes){sc(57,fd,0,0,0,0,0);return -1;}return fd;
}
static int transfer(L fd,U bytes,int mode,int fill){
 while(bytes){U n=bytes>sizeof(buffer)?sizeof(buffer):bytes;
  if(fill){for(U i=0;i<n;++i)buffer[i]=0;}else if(exact(0,buffer,n,0))return 10;
  if(mode==1&&exact(fd,buffer,n,1))return 11;
  if(mode==2){if(exact(fd,compare,n,0))return 12;for(U i=0;i<n;++i)if(buffer[i]!=compare[i])return 13;}
  bytes-=n;
 }return 0;
}
static int sparse(L fd,U bytes,int mode){
 unsigned char h[28],c[12],zero[4];if(exact(0,h,28,0))return 20;
 U block=u32(h+12),count=u32(h+20),total=u32(h+16),position=0;
 if(u32(h)!=0xed26ff3a||u16(h+4)!=1||u16(h+6)||u16(h+8)!=28||u16(h+10)!=12||block!=512||total*block!=bytes||count==0||count>1000000||u32(h+24))return 21;
 for(U i=0;i<count;++i){
  if(exact(0,c,12,0))return 22;U type=u16(c),length=u32(c+8),n=(U)u32(c+4)*block;
  if(u16(c+2)||!n||n>bytes-position)return 23;
  int r=0;
  if(type==0xcac1){if(n>0xffffffffUL-12||length!=n+12)return 24;r=transfer(fd,n,mode,0);}
  else if(type==0xcac2){if(length!=16||exact(0,zero,4,0)||u32(zero))return 25;r=transfer(fd,n,mode,1);}
  else if(type==0xcac3){if(length!=12)return 26;if(mode&&sc(62,fd,n,1,0,0,0)!=(L)(position+n))return 27;}
  else return 28;
  if(r)return r;position+=n;
 }
 return position==bytes?0:29;
}
/* Android uncrypt block map: validate the entire bounded map before reading.
 * The source is fixed userdata, opened read-only. Never trust its path field
 * to select a different device. Only ZIP bytes, excluding padding, are emitted. */
static char maptext[65537];
static U ranges[4096][2];
static int number(char**cursor,U*out){
 char*p=*cursor;while(*p==' '||*p=='\n'||*p=='\r'||*p=='\t')++p;
 if(*p<'0'||*p>'9')return 1;
 U n=0;while(*p>='0'&&*p<='9'){if(n>12000000000UL)return 1;n=n*10+*p++-'0';}
 if(*p&&*p!=' '&&*p!='\n'&&*p!='\r'&&*p!='\t')return 1;
 *cursor=p;*out=n;return 0;
}
static int readmap(const char*path,U bytes){
#ifndef HOST_TEST
 if(!eq(path,"/dev/block/bootdevice/by-name/userdata"))return 40;
#endif
 U used=0;for(;;){L n=sc(63,0,(L)maptext+used,sizeof(maptext)-1-used,0,0,0);if(n==-4)continue;if(n<0)return 41;if(!n)break;used+=n;if(used==sizeof(maptext)-1)return 41;}
 for(U i=0;i<used;++i)if(!maptext[i])return 42;
 maptext[used]=0;char*p=maptext;while(*p&&*p!='\n')++p;if(!*p)return 42;*p++=0;
 if(!eq(maptext,path))return 42;
 U zip,block,count,total=0;if(number(&p,&zip)||number(&p,&block)||number(&p,&count))return 43;
 if(!zip||zip>2100000000UL||block!=4096||!count||count>4096)return 43;
 for(U i=0;i<count;++i){
  U start,end;if(number(&p,&start)||number(&p,&end)||start>=end||end>bytes/block)return 44;
  for(U j=0;j<i;++j)if(start<ranges[j][1]&&end>ranges[j][0])return 44;
  ranges[i][0]=start;ranges[i][1]=end;total+=end-start;
 }
 while(*p==' '||*p=='\n'||*p=='\r'||*p=='\t')++p;
 if(*p||total!=(zip+block-1)/block)return 45;
 L fd=target(path,bytes,0);if(fd<0)return 46;
 U left=zip;int result=0;
 for(U i=0;i<count&&!result;++i){
  if(sc(62,fd,ranges[i][0]*block,0,0,0,0)!=(L)(ranges[i][0]*block)){result=47;break;}
  U amount=(ranges[i][1]-ranges[i][0])*block;if(amount>left)amount=left;
  while(amount){U n=amount>sizeof(buffer)?sizeof(buffer):amount;
   if(exact(fd,buffer,n,0)||exact(1,buffer,n,1)){result=48;break;}amount-=n;left-=n;
  }
 }
 sc(57,fd,0,0,0,0,0);return result;
}
static L run(int argc,char**argv){
 if(argc==3&&eq(argv[1],"sync")){L fd=sc(56,-100,(L)argv[2],0,0,0,0);if(fd<0)return 30;L r=sc(82,fd,0,0,0,0,0);sc(57,fd,0,0,0,0,0);return r?31:0;}
 if(argc!=4)return 2;U bytes=decimal(argv[3]);if(!bytes||bytes>12000000000UL)return 3;
 if(eq(argv[1],"read-map"))return readmap(argv[2],bytes);
 int mode=eq(argv[1],"write")||eq(argv[1],"write-sparse")?1:eq(argv[1],"check-sparse")?2:0;
 int sp=eq(argv[1],"write-sparse")||eq(argv[1],"check-sparse")||eq(argv[1],"validate-sparse");
 if(!mode&&!sp&&!eq(argv[1],"size"))return 4;
 L fd=-1;if(mode||eq(argv[1],"size")){fd=target(argv[2],bytes,mode==1);if(fd<0)return 5;}
 if(eq(argv[1],"size")){printnum(bytes);sc(57,fd,0,0,0,0,0);return 0;}
 int r=sp?sparse(fd,bytes,mode):transfer(fd,bytes,mode,0);
 unsigned char last;if(!r&&sc(63,0,(L)&last,1,0,0,0)!=0)r=6;
 if(!r&&mode==1&&sc(82,fd,0,0,0,0,0))r=7;
 if(fd>=0)sc(57,fd,0,0,0,0,0);return r;
}
#ifdef HOST_TEST
int main(int argc,char**argv){return run(argc,argv);}
#else
L entry(L*stack){return run(stack[0],(char**)(stack+1));}
__attribute__((naked,noreturn)) void _start(void){__asm__ volatile("mov x0, sp\nbl entry\nmov x8, #93\nsvc #0\nb .");}
#endif
