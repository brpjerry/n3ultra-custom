#include "syscalls.h"
extern const char busybox_start[],busybox_end[],helper_start[],helper_end[],script_start[],script_end[],constants_start[],constants_end[];
static int put(const char*path,const char*a,const char*b){L fd=sc(56,-100,(L)path,1|64|512|131072|524288,0700,0,0);if(fd<0)return 1;L r=exact(fd,(void*)a,b-a,1);if(!r)r=sc(52,fd,0700,0,0,0,0);sc(57,fd,0,0,0,0,0);return r!=0;}
L entry(L*stack){
 if(stack[0]!=4||sc(174,0,0,0,0,0,0))return 2;
 char**args=(char**)(stack+1);U pipe=decimal(args[2]);if(pipe<3||pipe>1023)return 2;
 L fs[32];if(sc(43,(L)"/tmp",(L)fs,0,0,0,0)||fs[0]!=0x01021994)return 3;
 if(put("/tmp/busybox",busybox_start,busybox_end)||put("/tmp/n3-io",helper_start,helper_end)||put("/tmp/n3-install.sh",script_start,script_end)||put("/tmp/n3-constants",constants_start,constants_end))return 4;
 char*argv[]={"/tmp/busybox","ash","/tmp/n3-install.sh",args[2],args[3],0};
 sc(221,(L)argv[0],(L)argv,(L)(args+5),0,0,0);return 5;
}
__attribute__((naked,noreturn)) void _start(void){__asm__ volatile("mov x0, sp\nbl entry\nmov x8, #93\nsvc #0\nb .");}
