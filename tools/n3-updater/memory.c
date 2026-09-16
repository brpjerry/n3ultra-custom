/* Freestanding compiler-generated aggregate copies. */
void *memcpy(void*d,const void*s,unsigned long n){unsigned char*a=d;const unsigned char*b=s;for(unsigned long i=0;i<n;++i)a[i]=b[i];return d;}
void *memset(void*d,int v,unsigned long n){unsigned char*a=d;for(unsigned long i=0;i<n;++i)a[i]=v;return d;}
