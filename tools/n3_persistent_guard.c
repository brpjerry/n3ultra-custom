/* Persistent release boot: protect firmware; mount only the pinned new data FS. */
#include "n3_guard_syscalls.h"
__attribute__((used)) static L entry(void){
 logmsg("N3_PERSISTENT_GUARD_BEGIN\n");
 for(int i=1;i<=48;++i){
  if(i==26||i==27||i==48)continue;
#ifdef N3_RELEASE
  /* Android's recovery service must write its boot-control message in misc. */
  if(i==28)continue;
#endif
  char path[32]="/dev/block/mmcblk0p";L at=19;
  if(i>=10)path[at++]='0'+i/10;path[at++]='0'+i%10;path[at]=0;if(ro(path))return 10;
 }
 /* Do not clear unknown write protection or format anything at boot. */
 L fd=sc(56,-100,(L)"/dev/block/mmcblk0p48",0,0,0,0);if(fd<0)return 40;
 unsigned char super[1024];
 if(sc(67,fd,(L)super,1024,1024,0,0)!=1024)return 41;
 if(super[56]!=0x53||super[57]!=0xef)return 42;
#ifdef N3_RELEASE
 /* Release layout is created explicitly by recovery, never by normal boot. */
 const char *label="n3-android11";
 for(int i=0;i<12;++i)if(super[120+i]!=label[i])return 43;
#else
 const unsigned char uuid[16]={0x73,0x20,0x87,0x21,0x37,0xcb,0x4e,0x35,0x87,0xda,0xa0,0x11,0xda,0x7a,0x00,0x01};
 for(int i=0;i<16;++i)if(super[104+i]!=uuid[i])return 43;
#endif
 int value=1;if(sc(29,fd,0x125e,(L)&value,0,0,0)||value)return 44;
 sc(57,fd,0,0,0,0,0);
 if(mountit("/n3/fstab.qcom","/vendor/etc/fstab.qcom",0,4096,0))return 12;
 if(mountit(0,"/vendor/etc/fstab.qcom",0,4096|32|1,0))return 13;
 if(mountit("/n3/empty","/system/system_ext/apex/com.android.adbd/bin/adbd",0,4096,0))return 18;
 if(mountit("/dev/block/mmcblk0p48","/data","ext4",2|4|1024,"errors=remount-ro"))return 45;
#ifdef N3_RELEASE
 fd=sc(56,-100,(L)"/data/.n3-install/layout",131072,0,0,0);
 char marker[20];const char *expected="N3ANDROID11:1\n";
 if(fd<0)return 48;
 L count=sc(63,fd,(L)marker,sizeof(marker),0,0,0);sc(57,fd,0,0,0,0,0);
 if(count!=len(expected))return 49;
 for(L i=0;i<count;++i)if(marker[i]!=expected[i])return 49;
#endif
 if(mountit("/dev/block/mmcblk0p26","/cache","ext4",2|4|1024,0))return 46;
 if(mountit("/dev/block/mmcblk0p27","/persist","ext4",2|4|1024,0))return 47;
 logmsg("N3_PERSISTENT_STORAGE_READY\n");
 if(prop("sys.n3.ready","1"))return 17;
 return 0;
}
__attribute__((naked,noreturn)) void _start(void){__asm__ volatile("bl entry\nmov x8, #93\nsvc #0\nb .");}
