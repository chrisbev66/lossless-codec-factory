#include <zstd.h>
#include <cstdint>
#include <cstring>
#include <vector>
#include <algorithm>
// Same byte grammar as Python pack2: mode3, four clamped counts per byte, exact residual for every clamped3.
extern "C" size_t cryo_encode(const uint8_t* a,size_t n,uint8_t* out,size_t cap,int level){
 size_t b=(n+3)/4;std::vector<uint8_t> raw(1+b);raw[0]=3;raw.reserve(1+b+n/8);
 for(size_t i=0;i<n;i++){uint8_t v=a[i];raw[1+i/4]|=uint8_t(std::min<unsigned>(v,3)<<(2*(i%4)));if(v>=3)raw.push_back(v-3);}
 auto z=ZSTD_compress(out,cap,raw.data(),raw.size(),level);return ZSTD_isError(z)?0:z;
}
extern "C" int cryo_decode(const uint8_t* in,size_t z,uint8_t* out,size_t n){
 size_t b=(n+3)/4;std::vector<uint8_t> raw(1+b+n);auto s=ZSTD_decompress(raw.data(),raw.size(),in,z);
 if(ZSTD_isError(s)||s<1+b||raw[0]!=3)return 0;size_t r=1+b;
 for(size_t i=0;i<n;i++){uint8_t v=(raw[1+i/4]>>(2*(i%4)))&3;if(v==3){if(r>=s||raw[r]>252)return 0;v+=raw[r++];}out[i]=v;}
 return r==s;
}

