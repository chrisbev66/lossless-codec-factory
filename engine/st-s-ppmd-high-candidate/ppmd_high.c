/* Isolated research wrapper for upstream public-domain 7-Zip PPMd7/8.
   Original model implementation: Dmitry Shkarin and Igor Pavlov.
   No production ST-S code is changed. */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include "Ppmd7.h"
#include "Ppmd8.h"

typedef struct { IByteIn vt; const Byte *buf; size_t pos,size; int eof; } Reader;
typedef struct { IByteOut vt; FILE *fp; int error; } Writer;
static Byte readbyte(IByteInPtr p) { Reader *r=(Reader *)(void *)p; if(r->pos==r->size){r->eof=1;return 0;}return r->buf[r->pos++]; }
static void writebyte(IByteOutPtr p,Byte b){Writer*w=(Writer *)(void *)p;if(fputc(b,w->fp)==EOF)w->error=1;}
static void *allocf(ISzAllocPtr p,size_t n){(void)p;return malloc(n);}
static void freef(ISzAllocPtr p,void *q){(void)p;free(q);}
static ISzAlloc alloc={allocf,freef};
static void die(const char*s){fprintf(stderr,"%s\n",s);exit(1);}
static unsigned arg(const char *s, unsigned max){char*e;errno=0;unsigned long n=strtoul(s,&e,10);if(errno||!s[0]||*e||n>max)die("bad numeric argument");return(unsigned)n;}
int main(int argc,char**argv){
 if(argc!=8)die("usage: ppmd_raw enc|dec 7|8 order mem_log2 restore input output_or_n");
 int enc=!strcmp(argv[1],"enc");if(!enc&&strcmp(argv[1],"dec"))die("invalid mode");
 unsigned type=arg(argv[2],8),order=arg(argv[3],64),mem=arg(argv[4],30),restore=arg(argv[5],1);
 if((type!=7&&type!=8)||order<2||(type==8&&order>16)||mem<16)die("invalid parameters");
 FILE*f=fopen(argv[6],"rb");if(!f)die("input open");
 if(fseek(f,0,SEEK_END))die("seek");long l=ftell(f);if(l<0||l>50000000)die("input size");
 if(fseek(f,0,SEEK_SET))die("seek");size_t n=(size_t)l;Byte*b=malloc(n?n:1);if(!b||fread(b,1,n,f)!=n)die("input read");fclose(f);
 FILE*out=enc?fopen(argv[7],"wb"):stdout;if(!out)die("output open");
 unsigned raw=enc?0:arg(argv[7],50000000);Reader in={{readbyte},b,0,n,0};Writer wr={{writebyte},out,0};
 if(type==7){CPpmd7 p;Ppmd7_Construct(&p);if(!Ppmd7_Alloc(&p,1u<<mem,&alloc))die("allocation");Ppmd7_Init(&p,order);
  if(enc){p.rc.enc.Stream=&wr.vt;Ppmd7z_Init_RangeEnc(&p);Ppmd7z_EncodeSymbols(&p,b,b+n);Ppmd7z_Flush_RangeEnc(&p);}
  else{p.rc.dec.Stream=&in.vt;if(!Ppmd7z_RangeDec_Init(&p.rc.dec))die("range init");for(unsigned i=0;i<raw;i++){int c=Ppmd7z_DecodeSymbol(&p);if(c<0||c>255||in.eof)die("invalid compressed stream");if(fputc(c,out)==EOF)die("output error");}if(!Ppmd7z_RangeDec_IsFinishedOK(&p.rc.dec)||in.pos!=in.size)die("range/trailer mismatch");}
  Ppmd7_Free(&p,&alloc);
 } else {CPpmd8 p;Ppmd8_Construct(&p);if(!Ppmd8_Alloc(&p,1u<<mem,&alloc))die("allocation");Ppmd8_Init(&p,order,restore);
  if(enc){p.Stream.Out=&wr.vt;Ppmd8_Init_RangeEnc(&p);for(size_t i=0;i<n;i++)Ppmd8_EncodeSymbol(&p,b[i]);Ppmd8_EncodeSymbol(&p,-1);Ppmd8_Flush_RangeEnc(&p);}
  else{p.Stream.In=&in.vt;if(!Ppmd8_Init_RangeDec(&p))die("range init");for(unsigned i=0;i<raw;i++){int c=Ppmd8_DecodeSymbol(&p);if(c<0||c>255||in.eof)die("invalid compressed stream");if(fputc(c,out)==EOF)die("output error");}if(Ppmd8_DecodeSymbol(&p)!=-1||in.eof||!Ppmd8_RangeDec_IsFinishedOK(&p)||in.pos!=in.size)die("range/trailer mismatch");}
  Ppmd8_Free(&p,&alloc);
 }
 if(wr.error||fflush(out))die("write error");if(enc&&fclose(out))die("close error");free(b);return 0;
}
