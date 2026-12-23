/* Host stand-in for what tools/n3-usbdac-bridge.c talks to: the USB receiver,
 * Android properties, the clock and AAudio. Time only passes when the bridge
 * sleeps or a started stream takes audio, so tests do not depend on the host.
 *
 * STAND_IN_PACKETS  USB packets of 256 frames the computer sends before the
 *                   controller stops the bridge.
 * STAND_IN_FAIL     Space-separated kind:first:last:error, e.g. write:9:9:-899.
 *                   Calls of each kind (open, prefill, start, write) count from 1.
 *                   write:9:9:1 takes no audio until its timeout, and usb:9:9:1
 *                   is a moment without a packet from the computer.
 * Events go to stderr, one per line; the bridge's own log stays on stdout. */
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#define PACKET 256
#define RATE 48000
typedef struct AAudioStream {int id,started,failed,prefilled;} Stream;
static long long nanoseconds,sent,played;
static int packets,streams;
static void event(const char *name,long long value){fprintf(stderr,"%s %lld\n",name,value);}
static int failures(const char *kind){
    static struct {char kind[8];int count;} calls[8];int n=0,i=0;
    while(calls[i].count&&strcmp(calls[i].kind,kind))i++;
    strcpy(calls[i].kind,kind);n=++calls[i].count;
    for(const char *p=getenv("STAND_IN_FAIL");p&&*p;p=strchr(p,' ')?strchr(p,' ')+1:0){
        char name[8];int first,last,error;
        if(sscanf(p,"%7[a-z]:%d:%d:%d",name,&first,&last,&error)!=4)abort();
        if(!strcmp(name,kind)&&n>=first&&n<=last)return error;
    }
    return 0;
}
int usb_open(const char *path,int flags,...){(void)flags;if(strcmp(path,"/dev/uac_sa"))abort();packets=atoi(getenv("STAND_IN_PACKETS"));return 1000;}
int usb_close(int fd){return fd==1000?0:-1;}
int usb_ioctl(int fd,unsigned long request,int *out){
    if(fd!=1000)abort();
    if(request==1){out[0]=1;out[1]=RATE;out[2]=32;return 0;}
    if(!packets)raise(SIGTERM);
    out[0]=packets>0&&!failures("usb");return 0;
}
/* Every sample holds the number of its frame, so a lost or repeated one shows. */
long usb_read(int fd,void *data,unsigned long size){
    int *samples=data;if(fd!=1000||size<PACKET*8)abort();
    for(int i=0;i<PACKET;i++){samples[i*2]=samples[i*2+1]=(int)(sent++)<<8;}
    packets--;return PACKET*8;
}
int host_usleep(unsigned microseconds){nanoseconds+=microseconds*1000LL;return 0;}
int host_clock(int clock,void *out){(void)clock;struct timespec *t=out;t->tv_sec=nanoseconds/1000000000;t->tv_nsec=nanoseconds%1000000000;return 0;}
int __system_property_set(const char *name,const char *value){
    if(!strcmp(name,"sys.audio.hw.usb_dac_status")){fprintf(stderr,"status %s\n",value);event("time",nanoseconds/1000000);}
    return 0;
}
int AAudio_createStreamBuilder(void **builder){*builder=malloc(1);return 0;}
int AAudioStreamBuilder_delete(void *builder){free(builder);return 0;}
void AAudioStreamBuilder_setChannelCount(void *b,int v){(void)b;if(v!=2)abort();}
void AAudioStreamBuilder_setSampleRate(void *b,int v){(void)b;if(v!=RATE)abort();}
void AAudioStreamBuilder_setFormat(void *b,int v){(void)b;if(v!=2)abort();}
void AAudioStreamBuilder_setSharingMode(void *b,int v){(void)b;(void)v;}
void AAudioStreamBuilder_setPerformanceMode(void *b,int v){(void)b;(void)v;}
void AAudioStreamBuilder_setUsage(void *b,int v){(void)b;(void)v;}
void AAudioStreamBuilder_setContentType(void *b,int v){(void)b;(void)v;}
int AAudioStreamBuilder_openStream(void *b,Stream **out){
    (void)b;int error=failures("open");if(error){event("open-failed",error);return error;}
    *out=calloc(1,sizeof(Stream));(*out)->id=++streams;event("open",streams);return 0;
}
int AAudioStream_requestStart(Stream *s){int error=failures("start");if(error){s->failed=error;return error;}s->started=1;played+=s->prefilled;s->prefilled=0;event("frames",played);return 0;}
int AAudioStream_requestStop(Stream *s){s->started=0;return 0;}
int AAudioStream_close(Stream *s){event("close",s->id);free(s);return 0;}
int AAudioStream_getSampleRate(Stream *s){(void)s;return RATE;}
int AAudioStream_getChannelCount(Stream *s){(void)s;return 2;}
int AAudioStream_getFormat(Stream *s){(void)s;return 2;}
int AAudioStream_getXRunCount(Stream *s){(void)s;return 0;}
/* A stream that failed once never works again, as on Android. Audio in a stream
 * that never started was not heard, so the next one has to get it again. */
int AAudioStream_write(Stream *s,const void *data,int count,long timeout){
    const float *pcm=data;int error=s->failed?s->failed:failures(s->started?"write":"prefill");
    if(error>0){nanoseconds+=timeout;return 0;}
    if(error){s->failed=error;return error;}
    if(!s->started&&timeout)abort();
    if(count>200)count=200; /* Partial writes are normal. */
    for(int i=0;i<count;i++){
        long long expected=played+s->prefilled+i;
        if(pcm[i*2]!=pcm[i*2+1]||pcm[i*2]!=(float)expected/8388608.0f){event("wrong-frame",expected);exit(99);}
    }
    if(!s->started){s->prefilled+=count;return count;}
    played+=count;nanoseconds+=count*1000000000LL/RATE;event("frames",played);return count;
}
