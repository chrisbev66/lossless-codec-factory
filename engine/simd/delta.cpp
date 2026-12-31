#include <cstddef>
#include <cstdint>
#include <cstring>
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
#include <immintrin.h>
#define ST_X86 1
#endif
using byte=uint8_t;
static void scalar(const byte* src,byte* dst,size_t n,bool reverse){
 byte prior=0;
 for(size_t i=0;i<n;++i){byte v=src[i];dst[i]=reverse?byte(prior+v):byte(v-prior);prior=reverse?dst[i]:v;}
}
#if ST_X86
__attribute__((target("avx2"))) static void enc_avx2(const byte* s,byte* d,size_t n){
 if(!n)return;d[0]=s[0];size_t i=1;
 for(;n-i>=32;i+=32){
 auto a=_mm256_loadu_si256((const __m256i*)(s+i));
 auto b=_mm256_loadu_si256((const __m256i*)(s+i-1));
 _mm256_storeu_si256((__m256i*)(d+i),_mm256_sub_epi8(a,b));}
 for(;i<n;++i)d[i]=byte(s[i]-s[i-1]);
}
__attribute__((target("sse2"))) static void dec_sse2(const byte* s,byte* d,size_t n){
 size_t i=0;byte carry=0;
 for(;n-i>=16;i+=16){
 auto x=_mm_loadu_si128((const __m128i*)(s+i));
 x=_mm_add_epi8(x,_mm_slli_si128(x,1));
 x=_mm_add_epi8(x,_mm_slli_si128(x,2));
 x=_mm_add_epi8(x,_mm_slli_si128(x,4));
 x=_mm_add_epi8(x,_mm_slli_si128(x,8));
 x=_mm_add_epi8(x,_mm_set1_epi8(carry));
 _mm_storeu_si128((__m128i*)(d+i),x);
 carry=d[i+15];}
 for(;i<n;++i){carry=byte(carry+s[i]);d[i]=carry;}
}
#endif
extern "C" int st_delta_mode(){
#if ST_X86
 return __builtin_cpu_supports("avx2")?2:1;
#else
 return 0;
#endif
}
extern "C" void st_delta(const byte* s,byte* d,size_t n,int rev,int vector){
#if ST_X86
 if(vector){if(rev){dec_sse2(s,d,n);return;}if(st_delta_mode()==2){enc_avx2(s,d,n);return;}}
#endif
 scalar(s,d,n,rev);
}
