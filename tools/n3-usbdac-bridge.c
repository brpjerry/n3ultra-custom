/* Experimental Cayin USB PCM -> Android 11 public AAudio bridge.
 * The receiver ABI is traced from stock usbaudio: ioctl(0) data readiness,
 * ioctl(1) {format, rate|restart, valid_bits}; read() yields stereo S32_LE.
 * Capture mode verifies that last assumption before enabling playback.
 * No firmware writes, mixer changes, or USB mode changes occur in this tool.
 */
typedef unsigned long size_t;
typedef long i64;
typedef struct AAudioStreamBuilder Builder;
typedef struct AAudioStream Stream;
extern int open(const char *,int,...), close(int), ioctl(int,unsigned long,...);
extern long read(int,void *,size_t), write(int,const void *,size_t);
extern int printf(const char *,...), snprintf(char *,size_t,const char *,...), usleep(unsigned), atoi(const char *);
extern int fflush(void *), __system_property_set(const char *,const char *);
extern void *memset(void *,int,size_t);
extern int clock_gettime(int,void *);
extern void (*signal(int,void (*)(int)))(int);
extern void __libc_init(void *,void *,int (*)(int,char **,char **),void *);
extern int AAudio_createStreamBuilder(Builder **);
extern void AAudioStreamBuilder_setChannelCount(Builder *,int);
extern void AAudioStreamBuilder_setSampleRate(Builder *,int);
extern void AAudioStreamBuilder_setFormat(Builder *,int);
extern void AAudioStreamBuilder_setSharingMode(Builder *,int);
extern void AAudioStreamBuilder_setPerformanceMode(Builder *,int);
extern void AAudioStreamBuilder_setUsage(Builder *,int);
extern void AAudioStreamBuilder_setContentType(Builder *,int);
extern int AAudioStreamBuilder_openStream(Builder *,Stream **);
extern int AAudioStreamBuilder_delete(Builder *);
extern int AAudioStream_requestStart(Stream *), AAudioStream_requestStop(Stream *);
extern int AAudioStream_close(Stream *), AAudioStream_getSampleRate(Stream *);
extern int AAudioStream_getChannelCount(Stream *), AAudioStream_getFormat(Stream *);
extern int AAudioStream_write(Stream *,const void *,int,i64);
extern int AAudioStream_getXRunCount(Stream *);
enum { DISCONNECTED=-899 }; /* AAUDIO_ERROR_DISCONNECTED */
/* Android can still be switching outputs during the first attempts. After this
 * many reopens without a stream that took STABLE_MS of audio, the output is
 * really gone. */
enum { REOPEN_LIMIT=10, REOPEN_DELAY_US=200000, STABLE_MS=2000 };
static volatile int running=1;
static int service_mode=0;
static void status(const char *value){if(service_mode)__system_property_set("sys.audio.hw.usb_dac_status",value);fflush(0);}
static void stop(int sig){(void)sig;running=0;}
static i64 now(void){i64 t[2];clock_gettime(1,t);return t[0]*1000+t[1]/1000000;}
static void release(Stream **stream){if(*stream){printf("AAUDIO_XRUNS=%d\n",AAudioStream_getXRunCount(*stream));AAudioStream_requestStop(*stream);AAudioStream_close(*stream);*stream=0;}}
static int start(Stream **stream,int rate){
    Builder *b=0;int r=AAudio_createStreamBuilder(&b);if(r)return r;
    AAudioStreamBuilder_setChannelCount(b,2);
    AAudioStreamBuilder_setSampleRate(b,rate);
    AAudioStreamBuilder_setFormat(b,2); /* AAUDIO_FORMAT_PCM_FLOAT */
    AAudioStreamBuilder_setSharingMode(b,1);
    AAudioStreamBuilder_setPerformanceMode(b,10);
    AAudioStreamBuilder_setUsage(b,1);
    AAudioStreamBuilder_setContentType(b,2);
    r=AAudioStreamBuilder_openStream(b,stream);AAudioStreamBuilder_delete(b);
    if(r)return r;
    printf("AAUDIO_OPEN rate=%d channels=%d format=%d\n",AAudioStream_getSampleRate(*stream),AAudioStream_getChannelCount(*stream),AAudioStream_getFormat(*stream));
    if(AAudioStream_getChannelCount(*stream)!=2||AAudioStream_getFormat(*stream)!=2){release(stream);return -1;}
    return 0;
}
/* Open a stream, fill it with the first frames and start it. Returns the frames
 * it took, or a negative AAudio error. */
static int begin(Stream **stream,int rate,const float *pcm,int count){
    int r=start(stream,rate);if(r){printf("AAUDIO_OPEN_FAILED=%d\n",r);return r<0?r:-1;}
    int done=AAudioStream_write(*stream,pcm,count,0);
    if(done<0){printf("AAUDIO_PREFILL_FAILED=%d\n",done);return done;}
    r=AAudioStream_requestStart(*stream);
    if(r){printf("AAUDIO_START_FAILED=%d\n",r);return r<0?r:-1;}
    status("playing");return done;
}
int main(int argc,char **argv,char **env){
    (void)env;int capture=argc>1&&argv[1][0]=='c';
    service_mode=argc>1&&argv[1][0]=='s';
    int seconds=argc>2?atoi(argv[2]):20;if(seconds<0||seconds>120||(!service_mode&&seconds==0))return 2;
    signal(15,stop);signal(2,stop);
    int fd=open("/dev/uac_sa",0);if(fd<0){printf("OPEN_FAILED\n");status("error");return 1;}
    int out=-1;if(capture){out=open("/data/local/tmp/n3-usbdac-capture.raw",1|64|512,0600);if(out<0){close(fd);return 1;}}
    Stream *stream=0;int samples[2048];float pcm[2048];int rate=0,bits=0,format=0,error=0;
    long total=0,frames=0,packets=0,empty=0,stream_start=0; i64 deadline=now()+seconds*1000,last_data=now();int reopens=0;
    printf("N3_USB_BRIDGE_BEGIN capture=%d seconds=%d\n",capture,seconds);status("waiting");
    while(running&&(seconds==0||now()<deadline)){
        int state=0,p[16]={0};
        if(ioctl(fd,0,&state)){printf("STATE_IOCTL_FAILED\n");error=1;break;}
        /* State is data readiness, not the host's stream lifetime. Retain the
         * output across ordinary gaps between USB packets. */
        if(state<=0){if(stream&&now()-last_data>750){release(&stream);status("waiting");}usleep(1000);continue;}
        if(ioctl(fd,1,p)){printf("PARAMS_IOCTL_FAILED\n");error=1;break;}
        int current_rate=p[1]&0x7fffffff;
        if(p[0]!=format||current_rate!=rate||p[2]!=bits){
            release(&stream);format=p[0];rate=current_rate;bits=p[2];
            printf("USB_PARAMS format=%d rate=%d bits=%d\n",format,rate,bits);
            if(service_mode){char value[32];snprintf(value,sizeof(value),"%d/%d",rate,bits);__system_property_set("sys.audio.hw.usb_dac_input",value);}fflush(0);
        }
        long n=read(fd,samples,sizeof(samples));
        if(n<=0){empty++;usleep(1000);continue;}
        if(format!=1||rate<8000||rate>384000||(bits!=16&&bits!=24&&bits!=32)){
            release(&stream);status("unsupported");continue;
        }
        if(n%8){printf("UNALIGNED_READ bytes=%ld\n",n);error=1;break;}
        total+=n;packets++;last_data=now();
        if(capture){if(write(out,samples,n)!=n){error=1;break;}continue;}
        /* DoP is DSD carried in PCM words, not audible PCM. Never render it. */
        int dop=n>=64;
        for(int i=0;dop&&i<16;i+=2){
            unsigned marker=(unsigned)samples[i]>>24;
            if((marker!=5&&marker!=250)||((unsigned)samples[i+1]>>24)!=marker) dop=0;
            if(i&&marker==((unsigned)samples[i-2]>>24))dop=0;
        }
        if(dop){release(&stream);status("unsupported");continue;}
        for(long i=0;i<n/4;i++)pcm[i]=(float)samples[i]*(1.0f/2147483648.0f);
        int done=0,count=(int)n/8;if(!stream)reopens=0;
        while(running&&done<count){
            int r,opening=!stream;
            if(opening){stream_start=frames;r=begin(&stream,rate,pcm+done*2,count-done);}
            else{
                r=AAudioStream_write(stream,pcm+done*2,count-done,100000000);
                if(r<0)printf("AAUDIO_WRITE_FAILED=%d\n",r);
            }
            if(r<0){
                /* Android disconnects the stream when the output changes, such as
                 * plugging in headphones. A new stream plays on the new output,
                 * but opening it can fail in other ways until Android is ready. */
                if((r!=DISCONNECTED&&!(opening&&reopens))||reopens==REOPEN_LIMIT){error=1;break;}
                release(&stream);if(reopens++)usleep(REOPEN_DELAY_US);
                if(seconds&&now()>=deadline)break;
                printf("AAUDIO_REOPEN attempt=%d reason=%d\n",reopens,r);fflush(0);continue;
            }
            if(r==0){if(seconds&&now()>=deadline){running=0;break;}continue;}
            done+=r;frames+=r;if((frames-stream_start)*1000>=(long)rate*STABLE_MS)reopens=0;
        }
        if(error)break;
    }
    release(&stream);close(fd);if(out>=0)close(out);
    printf("N3_USB_BRIDGE_END bytes=%ld frames=%ld packets=%ld empty=%ld error=%d\n",total,frames,packets,empty,error);
    status(error?"error":"off");return error;
}
#ifndef HOST_TEST
typedef void (*Init)(void);
static Init empty[]={ (Init)-1,0 };
static void *structors[]={empty,empty,empty};
__attribute__((noreturn)) void entry(void *args){__libc_init(args,0,main,structors);for(;;){}}
__attribute__((naked,noreturn)) void _start(void){__asm__ volatile("mov x0, sp\nbl entry\nb .");}
#endif
