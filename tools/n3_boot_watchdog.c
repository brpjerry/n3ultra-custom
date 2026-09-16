/* Boot completion deadline. Started by init with CAP_SYS_BOOT. */
typedef long L;
static L sc(L n,L a,L b,L c,L d,L e,L f) {
    register L x8 __asm__("x8")=n;
    register L x0 __asm__("x0")=a,x1 __asm__("x1")=b,x2 __asm__("x2")=c;
    register L x3 __asm__("x3")=d,x4 __asm__("x4")=e,x5 __asm__("x5")=f;
    __asm__ volatile("svc #0":"+r"(x0):"r"(x8),"r"(x1),"r"(x2),"r"(x3),"r"(x4),"r"(x5):"memory");
    return x0;
}
static void logmsg(const char *s) {
    L n=0;while(s[n])++n;
    sc(64,1,(L)s,n,0,0,0);
    L fd=sc(56,-100,(L)"/dev/kmsg",1,0,0,0);
    if(fd>=0){sc(64,fd,(L)s,n,0,0,0);sc(57,fd,0,0,0,0,0);}
}
static void lognum(L n) {
    char b[48];L at=0;
    if(n<0){b[at++]='-';n=-n;}
    char rev[24];L len=0;
    do{rev[len++]='0'+n%10;n/=10;}while(n);
    while(len)b[at++]=rev[--len];b[at++]='\n';b[at]=0;logmsg(b);
}
/* Ask PID 1 to reboot using Android's v2 property protocol. A direct
 * reboot syscall from this device's recovery service did not reset hardware.
 * Android 8.1's legacy handler passes value as name; do not use protocol v1.
 */
static L request_reboot(void) {
    struct {unsigned short family; char path[108];} addr={1,"/dev/socket/property_service"};
    struct {unsigned command,nlen;char name[12];unsigned vlen;char value[17];}
        msg={0x20001,12,{0},17,{0}};
#ifdef N3_RELEASE
    const char *name="sys.powerctl",*value="reboot,recovery";
    msg.vlen=15;
#else
    const char *name="sys.powerctl",*value="reboot,bootloader";
#endif
    for(L i=0;i<12;++i)msg.name[i]=name[i];
    for(L i=0;i<msg.vlen;++i)msg.value[i]=value[i];
    L fd=sc(198,1,1,0,0,0,0);
    if(fd<0)return fd;
    L r=sc(203,fd,(L)&addr,sizeof(addr),0,0,0);
    if(r==0)r=sc(64,fd,(L)&msg,24+msg.vlen,0,0,0);
    sc(57,fd,0,0,0,0,0);
    return r;
}
__attribute__((used)) static L entry(L *stack) {
    L seconds=120;
    if(stack[0]>1){const char *s=(const char*)stack[2];seconds=0;while(*s>='0'&&*s<='9')seconds=seconds*10+*s++-'0';if(*s||seconds<30||seconds>1800)return 2;}
    logmsg("N3_WATCHDOG_ARMED_SECONDS=");lognum(seconds);
    struct {L sec,nsec;} delay={1,0};
    for(L i=0;i<seconds;++i)sc(101,(L)&delay,0,0,0,0,0);
    /* An explicit marker permits a host to finish a successful test. */
    L fd=sc(56,-100,(L)"/dev/n3-watchdog-disarmed",0,0,0,0);
    if(fd>=0){sc(57,fd,0,0,0,0,0);logmsg("N3_WATCHDOG_DISARMED\n");return 0;}
#ifdef N3_RELEASE
    logmsg("N3_WATCHDOG_REBOOT_RECOVERY\n");
#else
    logmsg("N3_WATCHDOG_REBOOT_BOOTLOADER\n");
#endif
    L result=request_reboot();
    logmsg("N3_WATCHDOG_REQUEST_RESULT=");lognum(result);
    return result>=39 ? 0 : 1;
}
__attribute__((naked,noreturn)) void _start(void) {
    __asm__ volatile("mov x0, sp\nbl entry\nmov x8, #93\nsvc #0\nb .");
}
